import logging
from datetime import datetime, timedelta, timezone
from typing import Any, override

import requests

from core.exceptions import (
    ItemCatalogError,
    ItemCatalogItemDoesNotExistError,
)
from core.importer import (
    AbstractPullRecord,
    AbstractPullWriter,
    Cache,
    Stream,
)
from hoyo.importer import HoyoParser

from .choices import GachaTypes, ItemTypes
from .constants import ELEMENT_NAMES, WEAPON_NAMES
from .models import Item, Wish

PAGE_SIZE = 20
UIGF_API = "https://api.uigf.org/translate/"
# lang: lang
# type: "normal" (name -> item_id)
# game: "genshin"
# item_name: item_name

GAME_DATA_URL = "https://gi.yatta.moe/api/v2/en/{item_type}/{item_id}"
IMAGE_URL = "https://gi.yatta.moe/assets/UI/{icon}.png"  # icon is defined in GAME_DATA_URL response
HOYO_API = "https://public-operation-hk4e-sg.hoyoverse.com/gacha_info/api/getGachaLog"
CHARACTER_ID_MIN = 10000000
GUIDE_URL = "https://www.prydwen.gg/genshin-impact/characters/{char_slug}"

TIME_OFFSETS = {
    "os_usa": -5,
    "os_euro": 1,
    "os_asia": 8,
    "os_cht": 8,
}
# logger
item_logger = logging.getLogger(f"{__name__}.items")
wish_logger = logging.getLogger(f"{__name__}.wishes")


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
        weapon: str | None = None,
        element: str | None = None,
    ):
        self.name = name
        self.item_id = item_id
        self.img_link = img_link
        self.item_type = (
            ItemTypes.CHARACTER if int(item_id) >= CHARACTER_ID_MIN else ItemTypes.WEAPON
        )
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
        region(str): region, required for time offset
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
        region: str,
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
        self.region = region

    @property
    def aware_time(self):
        if not self.time:
            return None
        t = datetime.strptime(self.time, "%Y-%m-%d %H:%M:%S")
        tz = timezone(timedelta(hours=TIME_OFFSETS[self.region]))
        return t.replace(tzinfo=tz)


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
        item_logger.debug('Fetched item ID from UIGF translation for name "%s" (%s)', name, lang)
    except requests.HTTPError as http:
        msg = f'No item found for "{name}"'
        item_logger.error(msg)
        raise ItemCatalogItemDoesNotExistError(msg) from http
    except requests.RequestException as e:
        raise ItemCatalogError("Could not get item id from uigf API") from e

    try:
        j = response.json()
        item_id = str(j["item_id"])
        item_logger.debug('Found item id "%s" for "%s"', item_id, name)
        return item_id
    except KeyError as k:
        item_logger.error('Item ID for "%s" was not returned', name)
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
            'Fetched item info for item id "%s" with item type "%s" (%s)', item_id, item_type, url
        )
    except requests.RequestException as e:
        item_logger.error('Could not fetch infos for item id "%s"', item_id)
        raise ItemCatalogError(f'Could not fetch info for item id "{item_id}"') from e

    try:
        data = response.json()["data"]
    except KeyError as k:
        msg = f'Could not read item info for "{item_id}"'
        item_logger.error(msg)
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


class GenshinApiParser(HoyoParser[WishRecord]):
    """
    Genshin API parser

    Params:
        authkey(str)
        lang(str): language used
    """

    page_size = PAGE_SIZE
    logger = wish_logger
    game_biz = "hk4e_global"

    @override
    def streams(self) -> list[Stream]:
        return [
            GachaTypes.BEGINNER,
            GachaTypes.CHARACTER_EVENT,
            GachaTypes.CHRONICLED,
            GachaTypes.STANDARD,
            GachaTypes.WEAPON_EVENT,
        ]  # removed one character event type because they share the same pity & api response

    @override
    def get_base_url(self, stream: Stream) -> str:
        return HOYO_API

    @override
    def parse_page(self, data: dict[str, Any], stream: Stream) -> list[WishRecord]:
        region = data["region"]
        entries = data["list"]

        return [
            WishRecord(
                id=e["id"],
                uid=e["uid"],
                time=e["time"],
                name=e["name"],
                item_type=e["item_type"],
                rank_type=e["rank_type"],
                gacha_type=e["gacha_type"],
                lang=e["lang"].split("-")[0],
                region=region,
            )
            for e in entries
        ]


class WishRecordWriter(AbstractPullWriter[WishRecord, Wish]):
    """
    Writes WishRecord to db and add required stuff (items, gacha_types, elements, weapontypes)
    """

    model = Wish
    logger = wish_logger

    def __init__(self):
        self.names: Cache[str, str] = Cache({i.name: i.item_id for i in Item.objects.all()})
        self.items = Cache(Item.objects.in_bulk())

    @override
    def build_instance(self, record: WishRecord) -> Wish:
        return Wish(
            gacha_type=record.gacha_type,
            item=self._get_item(record),
            id=record.id,
            uid=record.uid,
            time=record.aware_time,
        )

    def _get_item(self, record: WishRecord) -> Item:
        """
        Returns existing item or new created

        Args:
            record(WishRecord): record containing item name and language

        Returns:
            item(Item): new created or existing item
        """
        item_id, _ = self.names.get_or_create(
            record.name, lambda: get_item_id(record.name, record.lang)
        )
        item, created = self.items.get_or_create(
            item_id,
            lambda: Item.objects.create_from_catalog(
                entry=get_item_info(item_id), name=record.name, rarity=record.rank_type
            ),
        )
        if created:
            self.logger.info('Created item "%s" with item id "%s"', record.name, item_id)
        return item

    @override
    def unknown_key(self, record: WishRecord) -> str:
        return record.name

    @override
    def new_item_count(self) -> int:
        return self.items.created
