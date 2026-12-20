import logging
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Any, override

import requests
from django.contrib import messages
from django.core.cache import cache
from django.utils.text import slugify
from django.utils.translation import gettext

from core.exceptions import ItemCatalogError, ItemCatalogItemDoesNotExistError
from core.importer import (
    AbstractParser,
    AbstractPullRecord,
    AbstractPullWriter,
    Cache,
    Cursor,
    ImportMessage,
    ImportResult,
    Stream,
)
from hoyo.exceptions import GachaTypeError
from hoyo.importer import HoyoParser

from .choices import ChromaAppearance
from .exceptions import (
    ItemCatalogUnknownTypeError,
    LegacyFileError,
    UIDError,
)
from .models import (
    Banner,
    GachaTypes,
    Item,
    ItemTypes,
    Pet,
    PetPool,
    PetPull,
    PetType,
    PetVariant,
    Warp,
)
from .services import item_image_url

warp_logger = logging.getLogger(f"{__name__}.warps")
pet_logger = logging.getLogger(f"{__name__}.pets")
logger = logging.getLogger(__name__)

PET_PAGE_SIZE = 5
CATALOG_CACHE_KEY = "hsr_item_catalog"
FRIBBELS_ITEM_URL = "https://raw.githubusercontent.com/fribbels/hsr-optimizer/refs/heads/main/src/data/game_data.json"
PRYDWEN_GUIDE = "https://www.prydwen.gg/star-rail/characters/{slug}"
PRYDWEN_SPECIAL_NAMES = {
    "1213": "imbibitor-lunae",
    "1413": "march-7th-evernight",
    "1224": "march-7th-swordmaster",
    "1507": "blade-mortenax",  # idk
    "1506": "silver-wolf-lv-999",  # django slugify error
    "1225": "tingyun-fugue",
    "1112": "topaz",  # where is numby ? :(
    "1511": "aha",
    "8001": "trailblazer-destoruction",
    "8002": "trailblazer-destruction",
    "8003": "trailblazer-preservation",
    "8004": "trailblazer-preservation",
    "8005": "trailblazer-harmony",
    "8006": "trailblazer-harmony",
    "8007": "trailblazer-remembrance",
    "8008": "trailblazer-remembrance",
    "8009": "trailblazer-elation",
    "8010": "trailblazer-elation",
}
API_URL = "https://public-operation-hkrpg-sg.hoyoverse.com/common/hkrpg_gacha_record/api/getGachaLog?authkey_ver=1&sign_type=2&game_biz=hkrpg_global"

PET_API_URL = "https://public-operation-hkrpg-sg.hoyoverse.com/common/hkrpg_gacha_record/api/getBlindBoxLog?authkey_ver=1&sign_type=2&game_biz=hkrpg_global"
# authkey = {authkey}
# lang = {lang}

COLLAB_API_URL = "https://public-operation-hkrpg-sg.hoyoverse.com/common/hkrpg_gacha_record/api/getLdGachaLog?authkey_ver=1&sign_type=2&game_biz=hkrpg_global"
# authkey={authkey}
# lang={lang}
# gacha_type={gacha_type}
GACHA_TYPE_URLS = {
    GachaTypes.STELLAR: API_URL,
    GachaTypes.DEPARTURE: API_URL,
    GachaTypes.CHARACTER_EVENT: API_URL,
    GachaTypes.LIGHT_CONE_EVENT: API_URL,
    GachaTypes.CHARACTER_COLLABORATION: COLLAB_API_URL,
    GachaTypes.LIGHT_CONE_COLLABORATION: COLLAB_API_URL,
}

# legacy warps reference banners by their autoincrement id, gacha_id comes from the join
LEGACY_QUERY = """
    SELECT w.warp_id, w.uid, w.time,
           b.gacha_id, g.gacha_type,
           i.item_id, i.name, i.rarity
    FROM warptracker_warp w
    JOIN warptracker_banner b ON b.id = w.gacha_id_id
    JOIN warptracker_gachatype g ON g.id = b.gacha_type_id
    JOIN warptracker_item i ON i.item_id = w.item_id_id
    ORDER BY w.warp_id
"""
STANDARD_BANNER_ID = "1001"
PULL_ID_LENGTH = 19

# SUPPORT CLASSES #


class CatalogEntry:
    """
    Entry class for item catalog entries

    Attributes:
        eng_name(str): english item name
        item_id(str): item id
        damage_type(str): element of character
        path(str): name of path
        guide(str): url to prydwen guide
        rarity(str): rarity
    """

    def __init__(
        self,
        eng_name: str,
        item_id: str,
        item_type: str,
        rarity: str,
        path: str | None = None,
        damage_type: str | None = None,
        guide: str = "",
    ):
        self.eng_name = eng_name
        self.item_id = item_id
        self.damage_type = damage_type
        self.rarity = rarity
        self.path = path
        self.item_type = item_type
        self.guide = guide


class ItemCatalog:
    """
    Support class for holding all available items
    """

    def __init__(self, characters: dict, light_cones: dict, image_ids: dict):
        """
        Args:
            characters(dict): dictionary of fribbels characters
            light_cones(dict): dictionary of fribbels light cones
            image_ids(dict): dictionary of items with nova flare
        """
        self.characters = characters
        self.light_cones = light_cones
        self.image_ids = image_ids

    @classmethod
    def load(cls):
        try:
            response = requests.get(FRIBBELS_ITEM_URL, timeout=10)
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as e:
            raise ItemCatalogError("Could not get fribbels items") from e

        try:
            light_cones = data["lightCones"]
        except KeyError as e:
            raise ItemCatalogUnknownTypeError("lightcone is not a valid key in items") from e

        try:
            chars = data["characters"]
            image_ids = {key.removesuffix("b1"): key for key in chars if key.endswith("b1")}
            characters = {key: value for key, value in chars.items() if key.isdigit()}
        except KeyError as e:
            raise ItemCatalogUnknownTypeError("characters is not a valid key in items") from e
        logger.info(
            "Loaded catalog: %d characters, %d light cones", len(characters), len(light_cones)
        )
        return cls(light_cones=light_cones, characters=characters, image_ids=image_ids)

    def image_id(self, item_id: str) -> str:
        """
        Returns the correct image id
        """
        return self.image_ids.get(item_id, item_id)

    def get(self, item_id: str) -> CatalogEntry:
        """
        Returns a catalog entry object for specified id

        Args:
            item_id(str): item id to be returned

        Raises:
            ItemCatalogItemDoesNotExistError
        """
        if raw := self.characters.get(item_id):
            return CatalogEntry(
                item_id=raw["id"],
                eng_name=raw["name"],
                path=raw["path"],
                damage_type=raw["element"],
                item_type=ItemTypes.CHARACTER,
                guide=PRYDWEN_GUIDE.format(
                    slug=PRYDWEN_SPECIAL_NAMES.get(item_id, slugify(raw["name"]))
                ),
                rarity=raw["rarity"],
            )
        elif raw := self.light_cones.get(item_id):
            return CatalogEntry(
                item_id=raw["id"],
                eng_name=raw["name"],
                path=raw["path"],
                item_type=ItemTypes.LIGHT_CONE,
                rarity=raw["rarity"],
            )
        else:
            raise ItemCatalogItemDoesNotExistError(
                f"Item with item_id {item_id} does not exist in source"
            )

    def all(self) -> list[dict[str, Any]]:
        """
        Returns summaries of all existing items

        Returns:
            items(list): list of all items as dicts (name, item_id, item_type, rarity,
                image_url, unreleased)
        """
        ret = []
        ret.extend(
            [
                {
                    "name": c["name"],
                    "item_id": c["id"],
                    "item_type": ItemTypes.CHARACTER,
                    "rarity": c["rarity"],
                    "image_url": item_image_url(
                        self.image_ids.get(c["id"], c["id"]),
                        item_type=ItemTypes.CHARACTER,
                        kind="icon",
                    ),
                    "unreleased": c["unreleased"],
                }
                for _, c in self.characters.items()
            ]
        )
        ret.extend(
            [
                {
                    "name": lc["name"],
                    "item_id": lc["id"],
                    "item_type": ItemTypes.LIGHT_CONE,
                    "rarity": lc["rarity"],
                    "image_url": item_image_url(
                        lc["id"], item_type=ItemTypes.LIGHT_CONE, kind="icon"
                    ),
                    "unreleased": lc["unreleased"],
                }
                for _, lc in self.light_cones.items()
            ]
        )
        return ret


def cached_catalog() -> ItemCatalog:
    """
    Returns the item catalog, cached for an hour

    Raises:
        ItemCatalogError: if the catalog can not be loaded
    """
    catalog = cache.get_or_set(CATALOG_CACHE_KEY, ItemCatalog.load, 3600)
    return catalog if catalog is not None else ItemCatalog.load()


class WarpRecord(AbstractPullRecord):
    """
    Custom object for warp records

    Attributes:
        id(str): unique pull identifier
        uid(str): unique player identifer
        rarity(int): item rarity
        item_id(str): unique item identifier
        item_type(ItemType): either LC or character based on item_id
        item_name(str): item name
        gacha_type(str): gacha type (e.g 1 for "Stellar Warp")
        gacha_id(str): unique identifer for banner
        time(str): timestamp
        time_zone_offset(int): offset from UTC
    """

    def __init__(
        self,
        id: str,
        uid: str,
        rarity: int,
        item_id: str,
        item_name: str,
        gacha_type: str,
        gacha_id: str,
        time: str,
        time_zone_offset: int,
    ):
        self.id = id
        self.uid = uid
        self.rarity = rarity
        self.item_id = item_id
        self.item_type = ItemTypes.CHARACTER if int(self.item_id) < 20_000 else ItemTypes.LIGHT_CONE
        self.item_name = item_name
        self.gacha_type = gacha_type
        self.gacha_id = gacha_id
        self.time = time
        self.time_zone_offset = time_zone_offset

    def __eq__(self, other):
        if not isinstance(other, WarpRecord):
            return False
        return self.id == other.id

    def __repr__(self):
        return f"{self.id} - {self.time} - {self.item_id}"

    def __hash__(self):
        return int(self.id)

    @property
    def aware_time(self):
        if not self.time:  # legacy records may have no timestamp
            return None
        t = datetime.strptime(self.time, "%Y-%m-%d %H:%M:%S")
        tz = timezone(timedelta(hours=self.time_zone_offset))
        return t.replace(tzinfo=tz)


class PetRecord(AbstractPullRecord):
    """
    Custom object for pet entries

    Attributes:
        id(str): identifier for pet pull
        pool_id(str): pool identifier
        item_id(str): item id
        item_name(str): pet name
        pet_id(str): pet id (most likely identical to item_id)
        chroma_appearance_id(str): "shiny" value
        pet_type(str): series identifier (i guess), based on type name
        blind_box_sub_rarity(str): rarity (based on type and chroma experience)
        type_name(str): pet type name
        time(str): timestamp
        uid(str): account identifier
        time_zone_offset(int): offset to utc
    """

    def __init__(
        self,
        id: str,
        pool_id: str,
        item_id: str,
        item_name: str,
        pet_id: str,
        chroma_appearance_id: str,
        pet_type: str,
        blind_box_sub_rarity: str,
        type_name: str,
        time: str,
        uid: str,
        time_zone_offset: int,
    ):
        self.id = id
        self.pool_id = pool_id
        self.item_id = item_id
        self.item_name = item_name
        self.pet_id = pet_id
        self.chroma_appearance_id = chroma_appearance_id
        self.pet_type = pet_type
        self.blind_box_sub_rarity = blind_box_sub_rarity
        self.type_name = type_name
        self.time = time
        self.uid = uid
        self.time_zone_offset = time_zone_offset

    def __eq__(self, other):
        if not isinstance(other, PetRecord):
            return False
        return self.id == other.id

    def __repr__(self):
        return f"{self.id} - {self.item_name} - {self.time}"

    def __hash__(self):
        return int(self.id)

    @property
    def aware_time(self):
        if not self.time:
            return None
        t = datetime.strptime(self.time, "%Y-%m-%d %H:%M:%S")
        tz = timezone(timedelta(hours=self.time_zone_offset))
        return t.replace(tzinfo=tz)


# PARSER #
class HsrWarpParser(HoyoParser[WarpRecord]):
    cursor_param = "end_id"
    page_size = 9001
    logger = warp_logger
    game_biz = "hkrpg_global"

    @override
    def streams(self) -> list[str]:
        return list(GACHA_TYPE_URLS.keys())

    @override
    def get_base_url(self, stream: Stream) -> str:
        """
        returns base url based on stream

        Args:
            stream(Stream): gacha type

        Returns:
            url(str): base url
        """
        url = GACHA_TYPE_URLS.get(stream)
        if url is None:
            raise GachaTypeError(f"Unkown gacha type: {stream}")
        return url

    @override
    def parse_page(self, data: dict[str, Any], stream: Stream) -> list[WarpRecord]:
        time_offset = data["region_time_zone"]
        entries: Iterable[dict[str, str]] = data["list"]

        return [
            WarpRecord(
                r["id"],
                r["uid"],
                int(r["rank_type"]),
                r["item_id"],
                r["name"],
                r["gacha_type"],
                r["gacha_id"],
                r["time"],
                time_offset,
            )
            for r in entries
        ]

    @override
    def next_cursor(self, page: list[WarpRecord]) -> Cursor:
        if len(page) == 0:
            return None
        return page[-1].id


class LegacyParser(AbstractParser):
    """
    Parses old db.sqlite from HSR-Warptracker
    """

    def __init__(self, path: str):
        """
        Args:
            path(str): path to the db.sqlite file
        """
        self.path = path

    def fetch(self) -> list[WarpRecord]:
        """
        Reads all warps from the legacy database (read only)

        Returns:
            records(list[WarpRecord]): all warp records, sorted by id

        Raises:
            LegacyFileError
        """
        try:
            with closing(sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(LEGACY_QUERY).fetchall()
        except sqlite3.DatabaseError as e:
            raise LegacyFileError(f"Could not read legacy database: {e}") from e
        records = [self._to_record(row) for row in rows]
        warp_logger.info("Read %d warps from legacy file", len(records))
        return records

    @staticmethod
    def _to_record(row: sqlite3.Row) -> WarpRecord:
        """
        Converts a legacy row to a warp record

        Args:
            row(sqlite3.Row): row of LEGACY_QUERY
        """
        gacha_type = str(row["gacha_type"])
        gacha_id = str(row["gacha_id"])
        if gacha_type == GachaTypes.STELLAR and len(gacha_id) < len(STANDARD_BANNER_ID):
            gacha_id = STANDARD_BANNER_ID

        return WarpRecord(
            id=str(row["warp_id"]).zfill(PULL_ID_LENGTH),
            uid=str(row["uid"]),
            rarity=row["rarity"],
            item_id=str(row["item_id"]),
            item_name=row["name"],
            gacha_type=gacha_type,
            gacha_id=gacha_id,
            time=row["time"],
            time_zone_offset=0,
        )


class PetParser(HoyoParser[PetRecord]):
    page_size = 5
    logger = pet_logger
    cursor_param = "max_id"
    game_biz = "hkrpg_global"

    @override
    def fetch(self):
        self.uid = self._uid()
        return super().fetch()

    @override
    def streams(self) -> list[Stream]:
        # do nothing
        return [None]

    @override
    def get_base_url(self, stream: Stream):
        return PET_API_URL  # ignores the input, since only one stream is available

    @override
    def parse_page(self, data: dict[str, Any], stream: Stream) -> list[PetRecord]:
        time_offset = data["region_time_zone"]
        entries = data["list"]

        return [
            PetRecord(
                id=d["id"],
                pool_id=d["pool_id"],
                item_id=d["item_id"],
                item_name=d["item_name"],
                pet_id=d["pet_id"],
                chroma_appearance_id=str(d["chroma_appearance_id"]),
                pet_type=d["pet_type"],
                blind_box_sub_rarity=d["blind_box_sub_rarity"],
                type_name=d["type_name"],
                time=d["time"],
                uid=self.uid,
                time_zone_offset=time_offset,
            )
            for d in entries
        ]

    def _uid(self) -> str:
        """
        Fetches uid from stellar warp

        Returns:
            uid(str): user id
        """
        params = self.base_params()
        params["gacha_type"] = "1"
        params["size"] = "1"
        data = self.api_get(GACHA_TYPE_URLS[GachaTypes.STELLAR], params)
        try:
            return data["list"][0]["uid"]
        except KeyError, IndexError:
            raise UIDError("No uid provided") from None


# WRITER #
class WarpWriter(AbstractPullWriter[WarpRecord, Warp]):
    logger = warp_logger
    model = Warp

    def __init__(self, item_catalog: ItemCatalog):
        """
        Args:
            item_catalog(ItemCatalog): item catalog providing all existing items
        """
        self.items = Cache(Item.objects.in_bulk())
        self.banners = Cache(Banner.objects.in_bulk())
        self.catalog = item_catalog

    def _get_item(self, warp_record: WarpRecord) -> Item:
        """
        Returns an item from db or creates it

        Args:
            warp_record(WarpRecord): warprecord containing item information
        """
        item, created = self.items.get_or_create(
            warp_record.item_id,
            lambda: Item.objects.create_from_catalog(
                entry=self.catalog.get(warp_record.item_id), name=warp_record.item_name
            ),
        )
        if created:
            self.logger.info(
                "Created item %s with itemID %s", warp_record.item_name, warp_record.item_id
            )
        return item

    def _get_banner(self, gacha_id: str, gacha_type: str) -> Banner:
        banner, created = self.banners.get_or_create(
            gacha_id, lambda: Banner.objects.create(gacha_id=gacha_id, gacha_type=gacha_type)
        )
        if created:
            self.logger.info("Created banner with id %s for gacha type %s", gacha_id, gacha_type)
        return banner

    @override
    def build_instance(self, record: WarpRecord) -> Warp:
        item = self._get_item(record)
        return Warp(
            banner=self._get_banner(record.gacha_id, record.gacha_type),
            gacha_type=record.gacha_type,
            id=record.id,
            time=record.aware_time,
            uid=record.uid,
            item=item,
        )

    @override
    def unknown_key(self, record: WarpRecord) -> str:
        return record.item_id

    @override
    def new_item_count(self) -> int:
        return self.items.created


class PetWriter(AbstractPullWriter[PetRecord, PetPull]):
    """
    Writer for adding pet records to the DB
    """

    logger = pet_logger
    model = PetPull

    def __init__(self):
        self.pets = Cache(Pet.objects.in_bulk())
        self.variants = Cache(
            {(v.pet_id, v.chroma_appearance_id): v for v in PetVariant.objects.all()}
        )
        self.pet_pools = Cache(PetPool.objects.in_bulk())
        self.pet_types = Cache(PetType.objects.in_bulk())

    def _get_pet_type(self, type_id: str, type_name: str) -> PetType:
        """
        Returns a (new created) pet type

        Args:
            type_id(str): type identifier
            type_name(str): type name

        Returns:
            pet_type(PetType): existing or new created pet type
        """
        pet_type, created = self.pet_types.get_or_create(
            type_id, lambda: PetType.objects.create(type_id=type_id, type_name=type_name)
        )
        if created:
            self.logger.info("Created pet type %s with id %s", type_name, type_id)
        return pet_type

    def _get_pet(self, record: PetRecord) -> Pet:
        """
        Returns a (new created) pet

        Args:
            record(PetRecord): pet record containing the pulled pet

        Returns:
            pet(Pet): existing or new created pet
        """
        pet_type = self._get_pet_type(type_id=record.pet_type, type_name=record.type_name)
        pet_name = (
            record.item_name if record.chroma_appearance_id == ChromaAppearance.NORMAL else ""
        )
        pet, created = self.pets.get_or_create(
            record.pet_id,
            lambda: Pet.objects.create(
                name=pet_name,
                pet_id=record.pet_id,
                item_id=record.item_id,
                pet_type=pet_type,
            ),
        )
        if created:
            self.logger.info("Created pet with ID %s and name '%s'", record.pet_id, pet_name)
        if not pet.name and record.chroma_appearance_id == ChromaAppearance.NORMAL:
            pet.name = record.item_name
            pet.save(update_fields=["name"])
            self.logger.debug("Set pet name for %s to %s", record.pet_id, record.item_name)
        return pet

    def _get_variant(self, record: PetRecord) -> PetVariant:
        """
        Returns a (new created) pet variant

        Args:
            record(PetRecord): pet record containing the pulled pet variant

        Returns:
            variant(PetVariant): existing or new created pet variant
        """
        pet = self._get_pet(record)
        pet_variant, created = self.variants.get_or_create(
            (pet.pet_id, record.chroma_appearance_id),
            lambda: PetVariant.objects.create(
                name=record.item_name,
                pet=pet,
                chroma_appearance_id=record.chroma_appearance_id,
                blind_box_sub_rarity=record.blind_box_sub_rarity,
            ),
        )
        if created:
            self.logger.info(
                "Created pet variant %s with chroma appearance id %s for pet %s",
                record.item_name,
                record.chroma_appearance_id,
                record.pet_id,
            )

        return pet_variant

    def _get_pool(self, pool_id: str) -> PetPool:
        """
        Returns a (new created) pool object

        Args:
            pool_id(str): pool identifier

        Returns:
            pool(PetPool): pool object
        """
        pool, created = self.pet_pools.get_or_create(
            pool_id, lambda: PetPool.objects.create(pool_id=pool_id)
        )
        if created:
            self.logger.info("Created pet pool with pool ID %s", pool_id)
        return pool

    @override
    def build_instance(self, record: PetRecord) -> PetPull:
        pet_variant = self._get_variant(record)
        pool = self._get_pool(record.pool_id)
        return PetPull(
            id=record.id, time=record.aware_time, pool=pool, pet_variant=pet_variant, uid=record.uid
        )

    @override
    def new_item_count(self) -> int:
        return self.variants.created

    @override
    def result_messages(self, result: ImportResult) -> list[ImportMessage]:
        if not result.created:
            return []
        return [
            ImportMessage(
                messages.SUCCESS,
                gettext("Created pets: %(new_items)d") % {"new_items": result.new_items},
            ),
            ImportMessage(
                messages.SUCCESS,
                gettext("Imported pet pulls: %(created)d") % {"created": result.created},
            ),
        ]

    @override
    def unknown_key(self, record: PetRecord) -> str:
        return record.item_id
