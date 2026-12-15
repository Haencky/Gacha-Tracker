from collections.abc import Collection
from typing import TYPE_CHECKING, cast

from django.apps import AppConfig, apps
from django.db.models import TextChoices
from django.templatetags.static import static

from core.exceptions import NoSuchGameError

if TYPE_CHECKING:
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

    def summary(self) -> int:
        return self.pull_model._default_manager.count()
