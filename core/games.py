from django.utils.text import slugify
from django.contrib import messages
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from django import forms
from django.apps import AppConfig, apps
from django.core.exceptions import ImproperlyConfigured
from django.db.models import TextChoices, QuerySet
from django.templatetags.static import static
from django.utils.translation import ngettext

from core.exceptions import NoSuchGameError
from core.importer import ImportMessage

if TYPE_CHECKING:
    from core.importer import ImportJob
    from core.models import AbstractItem, AbstractPull
    from core.models import AbstractBanner


def all_games():
    """
    Return all games identified by their game key (normally the UIGF Key)
    """
    return [c for c in apps.get_app_configs() if isinstance(c, GameConfig)]


def by_uigf_key(key: str):
    """
    Return specific game identified by given key

    Args:
        key(str): str to identify the game
    """
    return next((c for c in all_games() if c.game_key == key), None)


def by_slug(slug: str) -> GameConfig | None:
    return next((c for c in all_games() if c.slug == slug), None)


def get_game(slug: str) -> GameConfig:
    game = by_slug(slug)
    if game is None:
        raise NoSuchGameError(msg=f"Could not find a game for {slug}", slug=slug)
    return game


def game_summary():
    return [c.summary() for c in all_games()]


def hidden_game_keys() -> set[str]:
    """Return the game_keys of all games hidden in the settings."""
    from .models import GameSettings

    return set(GameSettings.objects.filter(visible=False).values_list("game_key", flat=True))


def visible_games():
    """Return all games that are not hidden in the settings."""
    hidden = hidden_game_keys()
    return [g for g in all_games() if g.game_key not in hidden]


@dataclass(frozen=True)
class PullItem:
    name: str
    icon: str

    @property
    def icon_url(self) -> str:
        return static(self.icon)


@dataclass(frozen=True)
class GachaTypeInfo:
    """
    Everything a game knows about one of its gacha types

    Attributes:
        hard_pity(int): pulls until a 5 star is guaranteed
        item_type(str): item type pulled on this gacha type (used for placeholders)
        pull_item(PullItem): ticket spent for one pull
        featured(bool): the gacha type has a 50/50
    """

    hard_pity: int
    item_type: str
    pull_item: PullItem
    featured: bool = False


@dataclass
class ImgInfo:
    """
    Information about image sources

    Attributes:
        base_url(str): base url for images
        item_img_paths(dict[tuple[str, str], str]): dict mapping item_types and kind to url
        attribute_img_paths(dict[str, str]): dict mapping attributes to url
    """

    base_url: str
    item_img_paths: dict[tuple[str, str], str]
    attribute_img_paths: dict[str, str]

    def item_url(self, item_type: str, kind: str, **context) -> str:
        return self.base_url + self.item_img_paths[(item_type, kind)].format(**context)

    def attribute_url(self, field: str, name: str) -> str:
        return self.base_url + self.attribute_img_paths[field].format(name=name, slug=slugify(name))


class GameConfig(AppConfig):
    game_key: str
    verbose_name: str
    slug: str
    pull_model_name: str
    gacha_types: type[TextChoices]
    # one entry per gacha type, keys are the values of gacha_types
    gacha_types_info: dict[str, GachaTypeInfo]
    currency_per_pull: int
    price_per_pull: float
    currency_icon: str
    currency_name: str
    # default pull icon, for pages that show pulls of several gacha types
    pull_icon: str
    img_info: ImgInfo | None = None
    # form for the api import, cleaned_data is passed to api_imports. None: no api import
    api_form_class: type[forms.Form] | None = None
    # shell command copying the import url, shown on the import page
    import_command: str = ""
    item_filter_fields: list[str] = []
    import_template: str = "core/import.html"
    banner_model_name: str | None = None
    item_add_url: str | None = None

    @property
    def banner_model(self) -> type[AbstractBanner] | None:
        if self.banner_model_name is None:
            return None
        return cast("type[AbstractBanner]", self.get_model(self.banner_model_name))

    @property
    def pull_model_name_plural(self) -> str | None:
        return self.pull_model._meta.verbose_name_plural

    @property
    def url_name(self) -> str:
        return f"{self.slug}:index"

    def image_context(self, item: AbstractItem) -> dict[str, str]:
        return {"item_id": item.item_id}

    @property
    def item_detail_url(self) -> str:
        return f"{self.slug}:item-detail"

    @property
    def pull_model(self) -> type[AbstractPull]:
        return cast("type[AbstractPull]", self.get_model(self.pull_model_name))

    @property
    def pull_icon_url(self) -> str:
        return static(self.pull_icon)

    @property
    def item_model(self) -> type[AbstractItem]:
        return cast("type[AbstractItem]", self.pull_model._meta.get_field("item").related_model)

    @property
    def base_template(self) -> str:
        return f"{self.slug}/base.html"

    @property
    def currency_icon_url(self) -> str:
        return static(self.currency_icon)

    @property
    def hard_pitys(self) -> dict[str, int]:
        return {t: info.hard_pity for t, info in self.gacha_types_info.items()}

    @property
    def item_types(self) -> dict[str, str]:
        return {t: info.item_type for t, info in self.gacha_types_info.items()}

    @property
    def featured_types(self) -> set[str]:
        return {t for t, info in self.gacha_types_info.items() if info.featured}

    @property
    def api_import_url_name(self) -> str:
        return f"{self.slug}:import-api"

    @property
    def banner_overview_url(self):
        return f"{self.slug}:banner-overview"

    @property
    def banner_detail_url(self):
        return f"{self.slug}:banner-detail"

    @property
    def banner_edit_url(self) -> str:
        return f"{self.slug}:banner-edit"

    def featured_candidates(self, gacha_type: str) -> QuerySet:
        return self.item_model.objects.filter(
            rarity=max(self.item_model.RARITIES), item_type=self.item_types[gacha_type]
        ).order_by("name")

    def import_context(self) -> dict[str, Any]:
        return {}

    def ready(self) -> None:
        super().ready()
        expected = set(self.gacha_types.values)
        configured = set(self.gacha_types_info)
        if expected != configured:
            raise ImproperlyConfigured(
                f"{self.name}: gacha_types_info does not match gacha_types "
                f"(missing: {sorted(expected - configured)}, "
                f"unknown: {sorted(configured - expected)})"
            )

    def api_imports(self, data: dict[str, Any]) -> list[ImportJob]:
        """
        Builds the import jobs for an api import

        Args:
            data(dict): cleaned_data of api_form_class

        Returns:
            jobs(list[ImportJob]): jobs to be run, each one is handled on its own
        """
        raise NotImplementedError

    def after_import(self) -> list[ImportMessage]:
        """
        Runs after an import wrote anything (assign items, recalculate pity, download images...)
        Overrides should call super() to keep the pity up to date

        Returns:
            messages(list[ImportMessage]): messages for the user
        """
        from core.models import AbstractPityPull
        from core.services.images import ImageDownloader
        from core.services.pity import recalculate_pity

        if issubclass(self.pull_model, AbstractPityPull):
            recalculate_pity(self)

        msgs: list[ImportMessage] = []
        download = ImageDownloader(self).download()
        if download.fail:
            msgs.append(
                ImportMessage(
                    messages.WARNING,
                    ngettext(
                        "Failed to download %(count)d image. See logs for details.",
                        "Failed to download %(count)d images. See logs for details.",
                        download.fail,
                    )
                    % {"count": download.fail},
                )
            )

        return msgs

    def summary(self) -> int:
        return self.pull_model._default_manager.count()
