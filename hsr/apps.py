from django.utils.translation import gettext_lazy as _

from core.games import GameConfig
from hsr.choices import GachaTypes
from hsr.constants import FEATURED_TYPES, HARD_PITYS, ITEM_TYPES


class HsrConfig(GameConfig):
    default = True
    name = "hsr"
    game_key = "hkrpg"
    verbose_name = "Honkai: Star Rail"
    slug = "hsr"
    pull_model_name = "Warp"
    gacha_types = GachaTypes
    hard_pitys = HARD_PITYS
    featured_types = FEATURED_TYPES
    currency_per_pull = 160
    price_per_pull = 2.64
    currency_icon = "hsr/jade.png"
    currency_name = _("Jade")
    pull_icon = "hsr/102.png"
    item_types = ITEM_TYPES
