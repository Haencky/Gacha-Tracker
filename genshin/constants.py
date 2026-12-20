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

HARD_PITYS: dict[str, int] = {
    GachaTypes.BEGINNER: 80,
    GachaTypes.CHARACTER_EVENT: 90,
    GachaTypes.STANDARD: 90,
    GachaTypes.WEAPON_EVENT: 80,
    GachaTypes.CHRONICLED: 90,
}

FEATURED_TYPES = [GachaTypes.CHARACTER_EVENT, GachaTypes.WEAPON_EVENT]

# gacha types stored as another type, they share pity and guarantee
# 400: second character event banner, running at the same time as 301
GACHA_TYPE_ALIASES: dict[str, str] = {"400": GachaTypes.CHARACTER_EVENT}

ITEM_TYPES: dict[str, str] = {
    GachaTypes.CHARACTER_EVENT: ItemTypes.CHARACTER,
    GachaTypes.BEGINNER: ItemTypes.CHARACTER,
    GachaTypes.STANDARD: ItemTypes.CHARACTER,
    GachaTypes.WEAPON_EVENT: ItemTypes.WEAPON,
    GachaTypes.CHRONICLED: ItemTypes.CHARACTER,
}

IMAGE_URL = "https://cdn.prydwen.gg/images/genshin-impact/{item_type}/{name}{img_type}.webp"
# item type in {"weapons", "characters"}
# name = weapon_id or character_name
# img type (only available for characters) in {"_card", "_icon"} with leading "_"
