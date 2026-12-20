from typing import Any

from core.games import GameConfig
from core.services.stats import get_stats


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


def item_overview_context(game: GameConfig) -> dict[str, Any]:
    """
    Generates the context for item views
    """
    return {}
