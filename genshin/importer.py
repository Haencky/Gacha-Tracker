import logging
import time

import requests
from django.db import transaction

from core.exceptions import (
    ApiConnectionError,
    ApiError,
    AuthkeyError,
    AuthkeyTimeoutError,
    ItemCatalogError,
    ItemCatalogItemDoesNotExistError,
)
from core.importer import AbstractParser, AbstractPullRecord, AbstractPullWriter, ImportResult

from .choices import GachaTypes, ItemTypes
from .constants import ELEMENT_NAMES, WEAPON_NAMES
from .models import Element, Item, WeaponType, Wish

PAGE_SIZE = 20
UIGF_API = "https://api.uigf.org/translate/"
# lang: lang
# type: "normal" (name -> item_id)
# game: "genshin"
# item_name: item_name

GAME_DATA_URL = "https://gi.yatta.moe/api/v2/en/{item_type}/{item_id}"
IMAGE_URL = "https://gi.yatta.moe/assets/UI/{icon}.png"  # icon is defined in GAME_DATA_URL response
HOYO_API = "https://public-operation-hk4e-sg.hoyoverse.com/gacha_info/api/getGachaLog?authkey_ver=1&sign_type=2&lang={lang}&authkey={auth_key}&game_biz=hk4e_global&gacha_type={gacha_type}&size={size}&end_id={end_id}"
CHARACTER_ID_MIN = 10000000
GUIDE_URL = "https://www.prydwen.gg/genshin-impact/characters/{char_slug}"
# logger
item_logger = logging.getLogger(f"{__name__}.items")
wish_logger = logging.getLogger(f"{__name__}.wishes")
logger = logging.getLogger(f"{__name__}")


# Support Classes
class ItemRecord:
    """
    Support class for items

    Attributes:
        name(str): item name
        item_id(str): item id
        img_link(str): link to image
        item_type(str): item type (chosen from ItemTypes)
        weapon(str): weapon type
        element(str): element
    """

    def __init__(
        self,
        name: str,
        item_id: str,
        img_link: str,
        weapon: str = None,
        element: str = None,
    ):
        self.name = name
        self.item_id = item_id
        self.img_link = img_link
        self.item_type = ItemTypes.CHARACTER if item_id >= CHARACTER_ID_MIN else ItemTypes.WEAPON
        self.weapon = weapon
        self.element = element


class WishRecord(AbstractPullRecord):
    """
    Custom object for wish records

    Attributes:
        id(str): pull identifier
        uid(str): account identifier
        time(str): timestamp
        name(str): item name
        item_type(str): weapon type
        rank_type(str): rarity
        gacha_type(str): gacha type
        lang(str): language
    """

    def __init__(
        self,
        id: str,
        uid: str,
        time: str,
        name: str,
        item_type: str,
        rank_type: str,
        gacha_type: str,
        lang: str = "en",
    ):
        self.id = id
        self.uid = uid
        self.time = time
        self.name = name
        self.item_type = item_type
        self.rank_type = rank_type
        self.gacha_type = gacha_type
        self.lang = lang


def get_item_id(name: str, lang: str = "en") -> str:
    """
    Returns the ID of a given item name

    Args:
        name(str): item name
        lang(str): language

    Returns:
        id(str): item id
    """
    payload = {"type": "normal", "game": "genshin", "item_name": name, "lang": lang}

    try:
        response = requests.post(UIGF_API, json=payload, timeout=10)
        response.raise_for_status()
        item_logger.debug(f'Fetched item ID from UIGF translation for name "{name}" ({lang})')
    except requests.HTTPError as http:
        item_logger.error(msg := f'No item id found for: "{name}"')
        raise ItemCatalogItemDoesNotExistError(msg) from http
    except requests.RequestException as e:
        raise ItemCatalogError("Could not get item id from uigf API") from e

    try:
        j = response.json()
        item_id = j["item_id"]
        item_logger.debug(f'Found item id "{item_id}" for "{name}"')
        return item_id
    except KeyError as k:
        item_logger.error(f'Item ID for "{name}" was not returned')
        raise ItemCatalogError("uigf API did not display item id in expected way") from k


def get_item_info(item_id: str) -> ItemRecord:
    """
    Fetches game info of given item

    Args:
        item_id(str): item id

    Returns:
        record(ItemRecord): information about item
    """

    item_type = "avatar" if int(item_id) >= CHARACTER_ID_MIN else "weapon"
    url = GAME_DATA_URL.format(item_type=item_type, item_id=item_id)

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        item_logger.debug(
            f'Fetched item info for item id "{item_id}" with item type "{item_type}" ({url})'
        )

    except requests.HTTPError as http:
        item_logger.error(f'Could not fetch item info for "{item_id}"')
        raise ItemCatalogError(f'Could not fetch item info for "{item_id}"') from http
    except requests.RequestException:
        item_logger.error(f'Could not fetch infos for item id "{item_id}"')

    try:
        data = response.json()["data"]
    except KeyError as k:
        item_logger.error(msg := f'Could not read item info for "{item_id}"')
        raise ItemCatalogError(msg) from k

    if int(item_id) >= CHARACTER_ID_MIN:
        weapon_raw = data["weaponType"]
        weapon = WEAPON_NAMES.get(weapon_raw, None)
        element_raw = data["element"]
        element = ELEMENT_NAMES.get(element_raw, None)
    else:
        weapon = data["type"]
        element = None
    return ItemRecord(
        name=data["name"],
        item_id=data["id"],
        img_link=data["icon"],
        weapon=weapon,
        element=element,
    )


class GenshinApiParser(AbstractParser):
    """
    Genshin API parser

    Params:
        authkey(str)
        lang(str): language used
    """

    def __init__(self, authkey: str, lang: str):
        self.authkey = authkey
        self.lang = lang

    def fetch(self) -> list[WishRecord]:
        wishes = []
        fetching = [
            GachaTypes.BEGINNER,
            GachaTypes.CHARACTER_EVENT,
            GachaTypes.CHRONICLED,
            GachaTypes.STANDARD,
            GachaTypes.WEAPON_EVENT,
        ]  # removed one character event type because they share the same pity & api response
        for g in fetching:
            wishes.extend(self._fetch_gacha_type(g))

        wish_logger.debug(f"Fetched {len(wishes)} pulls")
        return wishes

    def _fetch_gacha_type(self, gacha_type: str) -> list[WishRecord]:
        """
        Fetches pull history for given gacha_type

        Args:
            gacha_type(str): given gacha type

        Returns:
            wishes(list[WishRecord]): a list of all wishes for this gacha type
        """
        wishes = []
        has_next = True
        end_id = 0
        while has_next:
            page = self._fetch_page(gacha_type, end_id)
            has_next = len(page) == PAGE_SIZE
            if page:
                end_id = page[-1].id
            wishes.extend(page)
            time.sleep(0.3)
        wish_logger.debug(f'Fetched {len(wishes)} for gacha type "{gacha_type}"')
        return wishes

    def _fetch_page(self, gacha_type: str, end_id: str) -> list[WishRecord]:
        """
        Fetches a single page from hoyos api

        Args:
            gacha_type(str): given gacha type
            end_id(str): last pull id

        Returns:
            page(list[WishRecord])
        """
        url = HOYO_API.format(
            auth_key=self.authkey,
            lang=self.lang,
            gacha_type=gacha_type,
            end_id=end_id,
            size=PAGE_SIZE,
        )
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            wish_logger.debug(f'Called hoyos api with url "{url}"')
        except requests.RequestException as e:
            raise ApiConnectionError("Could not fetch page from hoyos API") from e

        try:
            j = response.json()
            retcode = j["retcode"]
            message = j["message"]
            match retcode:
                case -101:
                    raise AuthkeyTimeoutError(message, retcode=retcode)
                case -100:
                    raise AuthkeyError(message, retcode)
                case 0:
                    pass
                case _:
                    raise ApiError(message, retcode)

            data = j["data"]
        except KeyError as k:
            raise ApiError("Unexpected response format") from k

        try:
            wishes = data["list"]
            wish_logger.debug(
                f'Fetched {len(wishes)} entries for gacha type "{gacha_type}" and end id "{end_id}"'
            )
            return [
                WishRecord(
                    id=w["id"],
                    uid=w["uid"],
                    time=w["time"],
                    name=w["name"],
                    item_type=w["item_type"],
                    rank_type=w["rank_type"],
                    gacha_type=w["gacha_type"],
                    lang=w["lang"].split("-")[0],
                )
                for w in wishes
            ]
        except KeyError as k:
            raise ApiError("API returned no data", retcode) from k


class WishRecordWriter(AbstractPullWriter):
    """
    Writes WishRecord to db and add required stuff (items, gacha_types, elements, weapontypes)
    """

    def __init__(self):
        self.wishes = Wish.objects.in_bulk()
        self.names: dict[str, str] = {}
        self.items = Item.objects.in_bulk()
        self.elements = Element.objects.in_bulk(field_name="name")
        self.weapons = WeaponType.objects.in_bulk(field_name="name")

    def _get_item(self, record: WishRecord) -> Item:
        """
        Returns existing item or new created

        Args:
            record(WishRecord): record containing item name and language

        Returns:
            item(Item): new created or existing item
        """
        item_id = self.names.get(record.name, None)
        if item_id is None:
            item_id = get_item_id(record.name, record.lang)
            self.names[record.name] = item_id
        item = self.items.get(item_id, None)
        if item is not None:
            return item
        else:
            item_data: ItemRecord = get_item_info(item_id)
            item = Item.objects.create_from_catalog(
                entry=item_data, name=record.name, rarity=record.rank_type
            )
            self.items[item_id] = item
            return item

    def write(self, records: list[WishRecord]) -> ImportResult:
        """
        Writes records and required stuff to the db

        Args:
            records(list[WishRecord]): list of wish records to be written to the db

        Returns:
            result(ImportResult): information about the import
        """
        incoming_ids = {x.id for x in records}
        existing_ids = set(Wish.objects.filter(id__in=incoming_ids).values_list("id", flat=True))
        new_records = (r for r in records if r.id not in existing_ids)

        wishes = []
        unknown_items: set[str] = set()
        c_old_items = len(self.items)

        with transaction.atomic():
            for record in new_records:
                try:
                    item = self._get_item(record)
                except ItemCatalogError:
                    unknown_items.add(record.name)
                    wish_logger.warning(f"Added {record.name} to unknown items")
                    continue
                wishes.append(
                    Wish(
                        id=record.id,
                        uid=record.uid,
                        gacha_type=record.gacha_type,
                        time=record.time,
                        item=item,
                    )
                )
            Wish.objects.bulk_create(wishes)
        wish_logger.info(
            "Import finished: %d created, %d skipped, %d new items",
            c := len(wishes),
            sk := len(existing_ids),
            ni := len(self.items) - c_old_items,
        )
        return ImportResult(created=c, skipped=sk, new_items=ni, unknown_items=unknown_items)
