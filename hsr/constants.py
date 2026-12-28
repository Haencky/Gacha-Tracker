from core.games import GachaTypeInfo, PullItem, ImgInfo

from .choices import GachaTypes, ItemTypes

CELESTIAL_INVITES = [
    "1003",  # Himeko
    "1004",  # Welt
    "1101",  # Bronya
    "1102",  # Seele
    "1104",  # Gepard
    "1006",  # Silverwolf
    "1107",  # Clara
    "1205",  # Blade
    "1208",  # Fu Xuan
    "1209",  # Yanqing
    "1211",  # Bailu
    "1221",  # Yunli
    "1302",  # Argenti
    "23000",  # Night on the Milky Way
    "23002",  # Something Irreplaceable
    "23003",  # But the Battle Isn't Over
    "23004",  # In the Name of the World
    "23005",  # Moment of Victory
    "23012",  # Sleep Like the Dead
    "23013",  # Time Waits for No One
]

SPECIAL_PASS = PullItem("Star Rail Special Pass", "hsr/102.png")
STANDARD_PASS = PullItem("Star Rail Pass", "hsr/Item_Star_Rail_Pass.webp")

GACHA_TYPES: dict[str, GachaTypeInfo] = {
    GachaTypes.STELLAR: GachaTypeInfo(90, ItemTypes.CHARACTER, STANDARD_PASS, False),
    GachaTypes.DEPARTURE: GachaTypeInfo(80, ItemTypes.CHARACTER, STANDARD_PASS, False),
    GachaTypes.CHARACTER_EVENT: GachaTypeInfo(90, ItemTypes.CHARACTER, SPECIAL_PASS, True),
    GachaTypes.LIGHT_CONE_EVENT: GachaTypeInfo(80, ItemTypes.LIGHT_CONE, SPECIAL_PASS, True),
    GachaTypes.CHARACTER_COLLABORATION: GachaTypeInfo(90, ItemTypes.CHARACTER, SPECIAL_PASS, True),
    GachaTypes.LIGHT_CONE_COLLABORATION: GachaTypeInfo(
        80, ItemTypes.LIGHT_CONE, SPECIAL_PASS, True
    ),
}

IMAGES = ImgInfo(
    base_url="https://raw.githubusercontent.com/fribbels/hsr-optimizer/refs/heads/main/public/assets/",
    item_img_paths={
        (ItemTypes.CHARACTER, "icon"): "icon/avatar/{item_id}.webp",
        (ItemTypes.CHARACTER, "portrait"): "image/character_preview/{item_id}.webp",
        (ItemTypes.LIGHT_CONE, "portrait"): "image/light_cone_portrait/{item_id}.webp",
        (ItemTypes.LIGHT_CONE, "icon"): "icon/light_cone/{item_id}.webp",
    },
    attribute_img_paths={
        "path": "icon/path/{name}.webp",
        "damage_type": "icon/element/{name}.webp",
    },
)
