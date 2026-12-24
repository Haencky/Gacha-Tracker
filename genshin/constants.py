from core.games import GachaTypeInfo, PullItem, ImgInfo

from .choices import GachaTypes, ItemTypes

STANDARD_ITEMS = frozenset(
    [
        "10000079",  # Dehya
        "10000016",  # Diluc
        "10000003",  # Jean
        "10000042",  # Keqing
        "10000041",  # Mona
        "10000035",  # Qiqi
        "10000069",  # Tighnari
        "10000109",  # Yumemizuki Mizuki
        "15502",  # Amos' Bow
        "11501",  # Aquila Favonia
        "14502",  # Lost Prayer to the Sacred Winds
        "13505",  # Primordial Jade Winged-Spear
        "14501",  # Skyward Atlas
        "11502",  # Skyward Blade
        "15501",  # Skyward Harp
        "12501",  # Skyward Pride
        "13502",  # Skyward Spine
        "12502",  # Wolf's Gravestone
    ]
)

WEAPON_NAMES = {
    "WEAPON_SWORD_ONE_HAND": "Sword",
    "WEAPON_CLAYMORE": "Claymore",
    "WEAPON_POLE": "Polearm",
    "WEAPON_BOW": "Bow",
    "WEAPON_CATALYST": "Catalyst",
}  # yatta to prydwen

ELEMENT_NAMES = {
    "Wind": "Anemo",
    "Electric": "Electro",
    "Rock": "Geo",
    "Grass": "Dendro",
    "Water": "Hydro",
    "Fire": "Pyro",
    "Ice": "Cryo",
}

# gacha types stored as another type, they share pity and guarantee
# 400: second character event banner, running at the same time as 301
GACHA_TYPE_ALIASES: dict[str, str] = {"400": GachaTypes.CHARACTER_EVENT}

# item type in {"weapons", "characters"}
# name = weapon_id or character_name
# img type (only available for characters) in {"_card", "_icon"} with leading "_"

ACQUAINT_FATE = PullItem("Acquaint Fate", icon="genshin/Item_Acquaint_Fate.webp")
INTERTWINED_FATE = PullItem("Intertwined Fate", "genshin/Item_Intertwined_Fate.webp")

GACHA_TYPES: dict[str, GachaTypeInfo] = {
    GachaTypes.BEGINNER: GachaTypeInfo(80, ItemTypes.CHARACTER, ACQUAINT_FATE, False),
    GachaTypes.CHARACTER_EVENT: GachaTypeInfo(90, ItemTypes.CHARACTER, INTERTWINED_FATE, True),
    GachaTypes.STANDARD: GachaTypeInfo(90, ItemTypes.CHARACTER, ACQUAINT_FATE, False),
    GachaTypes.WEAPON_EVENT: GachaTypeInfo(80, ItemTypes.WEAPON, INTERTWINED_FATE, True),
    GachaTypes.CHRONICLED: GachaTypeInfo(90, ItemTypes.CHARACTER, INTERTWINED_FATE, True),
}

IMAGES = ImgInfo(
    base_url="https://cdn.prydwen.gg/images/genshin-impact/",
    item_img_paths={
        (ItemTypes.CHARACTER, "icon"): "characters/{slug}_icon.webp",
        (ItemTypes.CHARACTER, "portrait"): "characters/{slug}_card.webp",
        (ItemTypes.WEAPON, "icon"): "weapons/{item_id}.webp",
        (ItemTypes.WEAPON, "portrait"): "weapons/{item_id}.webp",
    },
    attribute_img_paths={
        "element": "icons/element_{slug}.webp",
        "weapon_type": "icons/weapon_{slug}.webp",
    }
)