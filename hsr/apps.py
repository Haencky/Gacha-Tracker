from typing import Any, override

from django.contrib import messages
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from core.games import GameConfig
from core.importer import ImportJob, ImportMessage
from hoyo.forms import ImportUrlForm
from hsr.choices import GachaTypes
from hsr.constants import GACHA_TYPES

IMPORT_COMMAND = (
    "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol "
    "-bor [Net.SecurityProtocolType]::Tls12; Invoke-Expression (New-Object Net.WebClient)"
    '.DownloadString("https://gist.githubusercontent.com/Star-Rail-Station/'
    '2512df54c4f35d399cc9abbde665e8f0/raw/get_warp_link_os.ps1?cachebust=srs")'
)


class HsrConfig(GameConfig):
    default = True
    name = "hsr"
    game_key = "hkrpg"
    verbose_name = "Honkai: Star Rail"
    slug = "hsr"
    pull_model_name = "Warp"
    gacha_types = GachaTypes
    gacha_types_info = GACHA_TYPES
    currency_per_pull = 160
    price_per_pull = 2.64
    currency_icon = "hsr/jade.png"
    currency_name = _("Jade")
    pull_icon = "hsr/102.png"
    api_form_class = ImportUrlForm
    import_command = IMPORT_COMMAND
    item_filter_fields = ["path"]
    import_template = "hsr/import.html"

    @override
    def import_context(self):
        from hsr.forms import ImportFileForm
        return {"file_form": ImportFileForm()}

    def api_imports(self, data: dict[str, Any]) -> list[ImportJob]:
        from .importer import HsrWarpParser, PetParser, PetWriter, WarpWriter, cached_catalog

        authkey, lang = data["url"]
        return [
            ImportJob(HsrWarpParser(authkey=authkey, lang=lang), WarpWriter(cached_catalog())),
            ImportJob(PetParser(authkey=authkey, lang=lang), PetWriter()),
        ]

    def after_import(self) -> list[ImportMessage]:
        from .importer import cached_catalog
        from .services import assign_featured_items, download_missing_images

        msgs: list[ImportMessage] = []
        # featured items first, the pity calculation needs them to decide the 50/50
        assignment = assign_featured_items()
        if assignment.success:
            msgs.append(
                ImportMessage(
                    messages.SUCCESS,
                    ngettext(
                        "Successfully assigned %(items)d item",
                        "Successfully assigned %(items)d items",
                        assignment.success,
                    )
                    % {"items": assignment.success},
                )
            )
        if assignment.fail:
            msgs.append(
                ImportMessage(
                    messages.WARNING,
                    ngettext(
                        "Failed to assign %(items)d item",
                        "Failed to assign %(items)d items",
                        assignment.fail,
                    )
                    % {"items": assignment.fail},
                )
            )

        msgs += super().after_import()

        download = download_missing_images(catalog=cached_catalog())
        failed = (
            download.dtype.fail
            + download.path.fail
            + download.item_portraits.fail
            + download.item_icons.fail
        )
        if failed:
            msgs.append(
                ImportMessage(
                    messages.WARNING,
                    ngettext(
                        "Failed to download %(count)d image. See logs for details.",
                        "Failed to download %(count)d images. See logs for details.",
                        failed,
                    )
                    % {"count": failed},
                )
            )
        return msgs
