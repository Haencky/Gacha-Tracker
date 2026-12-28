from django.shortcuts import get_object_or_404
from typing import TYPE_CHECKING

from core.choices import FiftyFifty

if TYPE_CHECKING:
    from django.db.models import BaseManager

from django.db.models import Count, Sum, Avg, QuerySet, Q, Min, Max
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import FieldDoesNotExist
from django.http import QueryDict, Http404
from django.utils.translation import gettext_lazy as _
from django.db import models
from django.db.models import F

from core.exceptions import UnknownAttributeError
from core.games import GameConfig
from core.models import AbstractAttribute, AbstractPityPull
from core.services.stats import get_stats


@dataclass
class FilterOption:
    value: str
    label: str
    icon_url: str | None
    selected: bool = False


@dataclass
class FilterGroup:
    name: str
    label: str
    lookup: str
    options: list[FilterOption]


def index_context(game: GameConfig) -> list[dict[str, Any]]:
    """
    Returns the index page context
    """
    types = []
    for t in game.gacha_types:
        info = game.gacha_types_info[t]
        stat = get_stats(
            game.pull_model.objects.filter(gacha_type=t).select_related("item").order_by("id"),
            info.featured,
        )
        types.append(
            {
                "label": t.label,
                "max_pity": info.hard_pity,
                "count": stat.count,
                "guaranteed": stat.guaranteed,
                "last_win": stat.last_win,
                "current_pity": stat.current_pity,
                "success": stat.success_50_50,
                "attempts_50_50": stat.attempts_50_50,
                "winrate": round(float(stat.success_50_50) / float(stat.attempts_50_50), 2) * 100
                if stat.attempts_50_50
                else None,
                "expected_pity": round(stat.expected_pity, 2) if stat.expected_pity else None,
                "currency": stat.count * game.currency_per_pull,
                "euro": round(stat.count * game.price_per_pull, 2),
                "item_type": info.item_type,
                "pull_item": info.pull_item,
                "image_url": stat.last_win.portrait_url
                if stat.last_win
                else game.item_model.placeholder_url_for(info.item_type),
            }
        )

    return types


def _item_type_filter(game: GameConfig) -> list[FilterOption]:
    """
    Generates a list of filter options based on item types

    Returns:
        options(list[FilterOption]): a list of all item types as filter options
    """
    item_model = game.item_model
    game_item_types: models.TextChoices = item_model._meta.get_field("item_type").choices
    return [FilterOption(c[0], c[1], item_model.type_icon_url_for(c[0])) for c in game_item_types]  # ty: ignore[not-iterable]


def _item_rarity_filter(game: GameConfig) -> list[FilterOption]:
    """
    Generates a list of filter options based on rarities recorded in the db

    Returns:
        options(list[FilterOption]): a list of rarity filter options
    """
    item_model = game.item_model
    rarities = list(item_model.RARITIES.keys())
    return [
        FilterOption(str(r), "", item_model.rarity_icon_url_for(r))
        for r in rarities
    ]


def _item_attribute_filter(game: GameConfig, attribute: str) -> FilterGroup:
    """
    Generates a list of filter options based on defined item attributes

    Returns:
        group(FilterGroup): filter group based on defined item attribute
    """
    try:
        attr: AbstractAttribute | None = game.item_model._meta.get_field(attribute).related_model
    except FieldDoesNotExist as e:
        raise UnknownAttributeError(f"'{attribute}' does not exist for '{game.item_model}'") from e

    if attr is not None:
        objs = attr.objects.order_by("name")

        options = [FilterOption(str(o.pk), o.name, o.icon_url) for o in objs]
        return FilterGroup(attribute, attr._meta.verbose_name_plural, attribute, options)
    else:
        raise UnknownAttributeError(
            f"'{attribute}' does not exist for {game.item_model._meta.model_name}"
        )


def item_overview_context(
    game: GameConfig, params: QueryDict
) -> dict[str, list[FilterGroup] | BaseManager]:
    """
    Generates the context for item views
    """
    type_filter = FilterGroup("type", _("Types"), "item_type", _item_type_filter(game))
    rarity_filter = FilterGroup("rarity", _("Rarity"), "rarity", _item_rarity_filter(game))
    attribute_filter: list[FilterGroup] = []
    items = (
        game.item_model.objects.annotate(count=Count("pulls"))
        .order_by("-rarity", "-count", "name")
        .select_related(*game.item_model.attribute_field_names())
    )
    for attribute in game.item_filter_fields:
        try:
            attribute_filter.append(_item_attribute_filter(game, attribute))
        except UnknownAttributeError:
            continue

    groups = [type_filter, rarity_filter, *attribute_filter]
    for group in groups:
        choices = params.getlist(group.name)
        for option in group.options:
            option.selected = option.value in choices
        filtering = [o.value for o in group.options if o.selected]
        if filtering:
            items = items.filter(**{f"{group.lookup}__in": filtering})

    return {"filter_groups": groups, "items": items}


def item_detail_context(game: GameConfig, item_id: str) -> dict[str, Any]:
    """
    Generates the context for item details
    Args:
        game(GameConfig): game config
        item_id(str): item id

    Returns:
        context(dict[str, Any]): context for the item details
    """
    if issubclass(game.pull_model, AbstractPityPull):
        item = get_object_or_404(
            game.item_model.objects.annotate(pull_count=Count("pulls"))
            .annotate(
                featured_pulls_total=Sum("pulls__featured_pity"),
                featured_pull_avg=Avg("pulls__featured_pity"),
            )
            .select_related(*game.item_model.attribute_field_names()),
            item_id=item_id,
        )
    pulls = item.pulls.order_by("-id")

    return {"item": item, "pulls": pulls, "count": len(pulls)}


def search_item(game: GameConfig, params: QueryDict) -> QuerySet:
    query = params.get("q", "")
    if not query:
        return game.item_model.objects.none() # empty list if nothing was searched
    items = game.item_model.objects.filter(Q(name__icontains=query) | Q(eng_name__icontains=query))
    items = items.order_by("-rarity", "name")
    return items


def banner_overview_context(game: GameConfig, gacha_type: str) -> dict[str, Any]:
    pull_model = game.pull_model
    available = set(pull_model.objects.order_by().values_list("gacha_type", flat=True).distinct())
    tabs = [t for t in game.gacha_types if t in available and t in game.featured_types]
    if gacha_type not in game.featured_types:
        raise Http404
    banner_model = game.banner_model
    if banner_model is None:
        raise Http404

    banner = (
        banner_model.objects.select_related("featured_item")
        .filter(gacha_type=gacha_type)
        .annotate(
            pull_count=Count("pulls"),
            first_pull=Min("pulls__id"),
            featured_pulls=Count("pulls", filter=Q(pulls__item=F("featured_item"))),
            lost=Count("pulls", filter=Q(pulls__fifty_fifty=FiftyFifty.LOST)),
        )
        .order_by("-first_pull")
    )

    return {
        "tabs": tabs,
        "gacha_type": gacha_type,
        "banner": banner,
        "placeholder_url": game.item_model.placeholder_url_for(
            game.gacha_types_info[gacha_type].item_type
        ),
    }


def banner_detail_context(game: GameConfig, banner_id: str) -> dict[str, Any]:
    """
    Detail info about the banner
    Args:
        game: game config
        banner_id: banner identifier

    Returns:
        context(dict[str, Any]): context for the banner
    """
    banner_model = game.banner_model
    if banner_model is None:
        raise Http404
    banner = get_object_or_404(
        banner_model.objects.select_related("featured_item").annotate(
            pull_count=Count("pulls"),
            featured_pulls=Count("pulls", filter=Q(pulls__item=F("featured_item"))),
            lost=Count("pulls", filter=Q(pulls__fifty_fifty=FiftyFifty.LOST)),
            first_time=Min("pulls__time"),
            last_time=Max("pulls__time"),
        ),
        gacha_id=banner_id,
    )
    rarities = game.item_model.RARITIES
    info = game.gacha_types_info[banner.gacha_type]
    pulls = list(banner.pulls.select_related("item").order_by("-id"))

    counts = dict(banner.pulls.order_by().values_list("item__rarity").annotate(n=Count("pk")))
    total = sum(counts.values()) or 1
    distribution = []
    x = 0
    for rarity, rarity_info in sorted(rarities.items(), reverse=True):
        count = counts.get(rarity, 0)
        width = count / total * 100
        distribution.append({"info": rarity_info, "count": count, "x": x, "width": width})
        x += width

    items = (
        game.item_model.objects.filter(pulls__banner=banner, rarity__gt=min(rarities))
        .annotate(obtained=Count("pulls"))
        .order_by("-rarity", "-obtained", "name")
    )

    return {
        "banner": banner,
        "distribution": distribution,
        "placeholder_url": game.item_model.placeholder_url_for(info.item_type),
        "has_50_50": info.featured,
        "top_pities": [p.pity for p in reversed(pulls) if p.is_highest_rank],
        "items": items,
        "pulls": pulls,
    }
