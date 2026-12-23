from typing import TYPE_CHECKING, override

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import AbstractAttribute, AbstractItem, AbstractPityPull
from hoyo.constants import HOYO_RARITY_RINGS

from .choices import GachaTypes, ItemTypes
from .constants import STANDARD_ITEMS

if TYPE_CHECKING:
    from .importer import ItemRecord


# Create your models here.
class Element(AbstractAttribute):
    """
    Element of character
    """

    class Meta(AbstractAttribute.Meta):
        verbose_name = _("Element")
        verbose_name_plural = _("Elements")


class WeaponType(AbstractAttribute):
    """
    Weapon Type
    """

    class Meta(AbstractAttribute.Meta):
        verbose_name = _("Weapon Type")
        verbose_name_plural = _("Weapon Types")


class ItemManager(models.Manager):
    """
    Custom manager to add functions during import
    """

    def create_from_catalog(self, entry: ItemRecord, name: str, rarity: str) -> Item:
        """
        Creates an item from fetched item data and dependencies (element, weapon type)

        Args:
            entry(ItemRecord): item info from yattas API
            name(str): item name in game language

        Returns:
            item(Item): new created item
        """
        element = None
        if entry.element:
            element, _ = Element.objects.get_or_create(name=entry.element)
        weapon, _ = WeaponType.objects.get_or_create(name=entry.weapon)

        return self.create(
            name=name,
            eng_name=entry.name,
            element=element,
            weapon_type=weapon,
            item_id=entry.item_id,
            item_type=entry.item_type,
            rarity=int(rarity),
        )


class Item(AbstractItem):
    """
    General Item
    """

    PLACEHOLDER = {ItemTypes.CHARACTER: "genshin/barbara_card.webp", ItemTypes.WEAPON: "genshin/11301.webp"}
    TYPE_ICONS = {
        ItemTypes.CHARACTER: "genshin/Icon_Character.webp",
        ItemTypes.WEAPON: "genshin/Icon_Inventory_Weapons.webp",
    }
    RARITY_RINGS = HOYO_RARITY_RINGS

    objects = ItemManager()
    element = models.ForeignKey(
        Element,
        null=True,
        blank=True,
        verbose_name=_("Element"),
        help_text=_("Element (only used for characters)"),
        related_name="items",
        on_delete=models.PROTECT,
    )

    weapon_type = models.ForeignKey(
        WeaponType,
        verbose_name=_("Weapon Type"),
        help_text=_("Weapon Type of item"),
        related_name="items",
        on_delete=models.PROTECT,
    )

    item_type = models.CharField(
        max_length=10,
        choices=ItemTypes.choices,
        verbose_name=_("Item Type"),
        help_text=_("Type of item"),
    )

    class Meta:
        verbose_name = _("Item")
        verbose_name_plural = _("Items")
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(item_type=ItemTypes.WEAPON, element__isnull=True)
                    | models.Q(item_type=ItemTypes.CHARACTER, element__isnull=False)
                ),
                name="genshin_element_matches_item_type",
            )
        ]

    @property
    def is_standard(self):
        return self.item_id in STANDARD_ITEMS

    @override
    @property
    def attributes(self):
        attr: list[AbstractAttribute] = [self.weapon_type]
        if self.element:
            attr.append(self.element)
        return attr

    @override
    @property
    def overview_attributes(self):
        return [self.weapon_type]


    @override
    @property
    def overview_attributes(self) -> list:
        return [WeaponType]


class Wish(AbstractPityPull):
    """
    Genshin pull
    """

    gacha_type = models.CharField(
        max_length=30, verbose_name=_("Gacha Type"), choices=GachaTypes.choices
    )

    class Meta(AbstractPityPull.Meta):
        verbose_name = _("Wish")
        verbose_name_plural = _("Wishes")
        ordering = ["id"]
        indexes = [models.Index(fields=("gacha_type", "id"))]

    @property
    def is_highest_rank(self):
        return self.item.rarity == 5
