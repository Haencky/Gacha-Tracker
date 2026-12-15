from typing import Any

from core.games import GameConfig
from core.services.stats import get_stats


def index_context(game: GameConfig) -> list[dict[str, Any]]:
    """
    Returns the index page context
    """
    types = []
    for t in game.gacha_types:
        stat = get_stats(
            game.pull_model.objects.filter(gacha_type=t).select_related("item").order_by("id"),
            t in game.featured_types,
        )
        types.append(
            {
                "label": t.label,
                "max_pity": game.hard_pitys[t],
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
                "item_type": game.item_types[t],
                "image_url": stat.last_win.portrait_url
                if stat.last_win
                else game.item_model.placeholder_url_for(game.item_types[t]),
            }
        )

    return types
