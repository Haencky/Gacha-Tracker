from django.utils.text import slugify
from typing import Any

from django.utils.translation import gettext_lazy as _

from core.games import GameConfig
from core.importer import ImportJob
from genshin.choices import GachaTypes
from genshin.constants import GACHA_TYPES, IMAGES
from hoyo.forms import ImportUrlForm


class GenshinConfig(GameConfig):
    default = True
    name = "genshin"
    game_key = "hk4e"
    verbose_name = "Genshin Impact"
    slug = "genshin"
    pull_model_name = "Wish"
    gacha_types = GachaTypes
    gacha_types_info = GACHA_TYPES
    currency_per_pull = 160
    price_per_pull = 2.64
    currency_icon = "genshin/Item_Primogem.webp"
    currency_name = _("Primogem")
    pull_icon = "genshin/Item_Intertwined_Fate.webp"
    api_form_class = ImportUrlForm
    import_command = (
        "irm https://raw.githubusercontent.com/Haencky/Gacha-Tracker/main/scripts/genshin.ps1 | iex"
    )
    img_info = IMAGES
    item_filter_fields = ["weapon_type"]

    def image_context(self, item):
        return {"item_id": item.item_id, "slug": slugify(item.eng_name)}

    def api_imports(self, data: dict[str, Any]) -> list[ImportJob]:
        from .importer import GenshinApiParser, WishRecordWriter

        authkey, lang = data["url"]
        return [ImportJob(GenshinApiParser(authkey=authkey, lang=lang), WishRecordWriter())]
