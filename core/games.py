from collections.abc import Collection
from typing import TYPE_CHECKING, Any, cast

from django import forms
from django.apps import AppConfig, apps
from django.db.models import TextChoices
from django.templatetags.static import static

from core.exceptions import NoSuchGameError

if TYPE_CHECKING:
    from core.importer import ImportJob, ImportMessage
    from core.models import AbstractItem, AbstractPull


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


class GameConfig(AppConfig):
    game_key: str
    verbose_name: str
    slug: str
    pull_model_name: str
    gacha_types: type[TextChoices]
    hard_pitys: dict[str, int]
    featured_types: Collection[str]
    currency_per_pull: int
    price_per_pull: float
    currency_icon: str
    currency_name: str
    pull_icon: str
    item_types: dict[str, str]
    # form for the api import, cleaned_data is passed to api_imports. None: no api import
    api_form_class: type[forms.Form] | None = None
    # shell command copying the import url, shown on the import page
    import_command: str = ""

    @property
    def url_name(self) -> str:
        return f"{self.slug}:index"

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
    def api_import_url_name(self) -> str:
        return f"{self.slug}:import-api"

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
        from core.services.pity import recalculate_pity

        if issubclass(self.pull_model, AbstractPityPull):
            recalculate_pity(self)
        return []

    def summary(self) -> int:
        return self.pull_model._default_manager.count()
