import logging

from core.games import get_game
from core.services.images import ServiceCount

from .constants import CELESTIAL_INVITES
from .models import Banner, Warp

assign_items_logger = logging.getLogger(f"{__name__}.assign_items")


def assign_featured_items() -> ServiceCount:
    """
    Tries to assign the featured time limited 5 star item to all banners

    Returns:
        result(ServiceCount): counts of successes and failures
    """
    missing = Banner.objects.filter(
        featured_item__isnull=True, gacha_type__in=get_game("hsr").featured_types
    )
    failed = 0
    for b in missing:
        warps = b.pulls
        featured: Warp | None = (
            warps.filter(item__rarity=5).exclude(item__item_id__in=CELESTIAL_INVITES).first()
        )
        if featured:
            b.featured_item = featured.item
            b.save()
            assign_items_logger.info(
                "Assigned item %s (%s) to banner %s",
                featured.item.name,
                featured.item.item_id,
                b.gacha_id,
            )
        else:
            failed += 1
            assign_items_logger.debug("Failed to assign an item to banner %s", b.gacha_id)
    s = len(missing) - failed
    if s:
        assign_items_logger.info("Assigned %s items to banner", s)
    return ServiceCount(success=s, fail=failed)
