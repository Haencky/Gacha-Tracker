from core.games import GameConfig
from genshin.choices import GachaTypes
from genshin.constants import FEATURED_TYPES, HARD_PITYS, ITEM_TYPES


class GenshinConfig(GameConfig):
    default = True
    name = "genshin"
    game_key = "hk4e"
    verbose_name = "Genshin Impact"
    slug = "genshin"
    pull_model_name = "Wish"
    gacha_types = GachaTypes
    hard_pitys = HARD_PITYS
    featured_types = FEATURED_TYPES
    currency_per_pull = 160
    price_per_pull = 2.64
    currency_icon = "genshin/primogem.png"
    pull_icon = "genshin/wish.png"
    item_types = ITEM_TYPES
