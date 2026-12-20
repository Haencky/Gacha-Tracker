import logging
from typing import TYPE_CHECKING, cast

from django.db import transaction

from core.choices import FiftyFifty
from core.models import AbstractPityPull

if TYPE_CHECKING:
    from core.games import GameConfig

logger = logging.getLogger(__name__)


def recalculate_pity(game: GameConfig) -> None:
    """
    Recalculates pity, featured pity and 50/50 results of all pulls of a game

    Every gacha type has its own pity.
    Whether a pull lost its 50/50 is decided by the pull itself (loses_fifty_fifty)

    Args:
        game(GameConfig): game whose pulls get recalculated
    """
    model = cast("type[AbstractPityPull]", game.pull_model)
    updated = []
    for gacha_type in game.gacha_types.values:
        pity = 0
        featured_pity = 0
        guaranteed = False
        has_50_50 = gacha_type in game.featured_types
        pulls = (
            model._default_manager.filter(gacha_type=gacha_type)
            .select_related(*model.pity_related)
            .order_by("id")
        )
        for p in pulls:
            pity += 1
            featured_pity += 1
            p.pity = pity
            p.fifty_fifty = FiftyFifty.NONE
            p.featured_pity = None
            if p.is_highest_rank:
                if has_50_50:
                    lost = p.loses_fifty_fifty
                    if guaranteed:
                        p.fifty_fifty = FiftyFifty.GUARANTEED
                    else:
                        p.fifty_fifty = FiftyFifty.LOST if lost else FiftyFifty.WON
                    if guaranteed or not lost:
                        p.featured_pity = featured_pity
                        featured_pity = 0
                    guaranteed = lost
                else:
                    p.featured_pity = pity
                    featured_pity = 0
                pity = 0
            updated.append(p)

    with transaction.atomic():
        model._default_manager.bulk_update(
            updated, ["pity", "fifty_fifty", "featured_pity"], batch_size=500
        )
    logger.info("Recalculated pity for %s", game.slug)
