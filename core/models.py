from abc import abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django.db.models.manager import RelatedManager
from pathlib import Path

from django.db import models
from django.templatetags.static import static
from django.utils.deconstruct import deconstructible
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from .choices import FiftyFifty


# Create your models here.
@deconstructible
class UploadTo:
    """
    Upload to callable that stores files grouped by game and model

    Args:
        field(str): name of the model field used as filename (e.g. 'name')
        subfolder(str): subfolder (e.g. 'portrait' or 'icon')
    """

    def __init__(self, field: str, subfolder: str = ""):
        self.field = field
        self.subfolder = subfolder

    def __call__(self, instance, filename):
        path = [instance._meta.app_label, instance._meta.model_name]
        if self.subfolder:
            path.append(self.subfolder)
        stem = slugify(str(getattr(instance, self.field)))
        suffix = Path(filename).suffix.lower()
        path.append(f"{stem}{suffix}")
        return "/".join(path)


class AbstractBanner[Pull: AbstractPull](models.Model):
    """
    Abstract base class for banners
    """

    pulls: RelatedManager[Pull]
    name = models.CharField(max_length=100, verbose_name=_("Name"), blank=True)
    gacha_type = models.CharField(max_length=50, verbose_name=_("Gacha Type"))
    gacha_id = models.CharField(max_length=50, verbose_name=_("Gacha ID"), primary_key=True)
    featured_item = models.ForeignKey(
        "Item",
        on_delete=models.PROTECT,
        verbose_name=_("Featured Item"),
        null=True,
        blank=True,
        related_name="featured_banners",
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.name} ({self.gacha_id})"


@dataclass(frozen=True)
class RarityInfo:
    label:str
    ring:str
    text: str

class AbstractItem(models.Model):
    """
    Abstract base class for items

    Attributes:
        item_id(str): item identifier
        name(str): item name
        eng_name(str): english item name
        rarity(int): rarity
        portrait(str|None): reference to portrait image
        icon(str|None): reference to icon image
        guide(str): url to prydwen (or other guide) link
    """

    PLACEHOLDER: dict[str, str]
    TYPE_ICONS: dict[str, str]
    RARITIES: dict[int, RarityInfo]  # rarity colors

    pulls: RelatedManager[AbstractPull]

    item_id = models.CharField(
        max_length=50, verbose_name=_("Item ID"), help_text=_("Unique ID"), primary_key=True
    )
    name = models.CharField(max_length=100, verbose_name=_("Name"), help_text=_("Name of item"))
    eng_name = models.CharField(
        max_length=100, verbose_name=_("English Name"), help_text=_("English Name of item")
    )
    rarity = models.IntegerField(verbose_name=_("Rarity"), help_text=_("Rarity of item"))
    portrait = models.ImageField(
        null=True,
        blank=True,
        upload_to=UploadTo("item_id", "portrait"),
        verbose_name=_("Item Portrait"),
        help_text=_("Image to be displayed"),
    )
    icon = models.ImageField(
        null=True,
        blank=True,
        upload_to=UploadTo("item_id", "icon"),
        verbose_name=_("Item Icon"),
        help_text=_("Small icon to be displayed"),
    )
    guide = models.URLField(blank=True, verbose_name=_("Guide"), help_text=_("Link to build guide"))

    item_type = models.CharField(max_length=50, verbose_name=_("Item Type"))

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.name} ({self.item_id})"

    @property
    @abstractmethod
    def corner_attribute(self) -> AbstractAttribute | None:
        """
        Attribute to be shown in the portrait corner (e.g. element), None if there is none
        """
        raise NotImplementedError

    @property
    def is_standard(self) -> bool:
        """
        Returns true if the item is part of the standard pool (loses a 50/50)
        """
        raise NotImplementedError

    @property
    def attributes(self) -> list[AbstractAttribute]:
        """
        Attributes shown as badges on detail pages, without None entries
        """
        raise NotImplementedError

    @property
    def overview_attributes(self) -> list[AbstractAttribute | None]:
        """
        List of attributes to be displayed on overview page
        Returns:
            attributes(list[type[AbstractAttribute]]): a list of attributes
        """
        raise NotImplementedError

    @property
    def portrait_url(self) -> str:
        if self.portrait:
            return self.portrait.url
        return self.placeholder_url_for(self.item_type)

    @classmethod
    def rarity_icon_url_for(cls, rarity: int) -> str:
        """
        Static rarity icon for any rarity, usable without any instance
        """
        return static(f"{cls._meta.app_label}/Rarity{rarity}.png")

    @property
    def rarity_icon_url(self) -> str:
        """
        Static rarity icon by convention <app_label>/Rarity<rarity>.png
        """
        return self.rarity_icon_url_for(self.rarity)

    @property
    def type_icon_url(self) -> str | None:
        return self.type_icon_url_for(self.item_type)

    @classmethod
    def type_icon_url_for(cls, item_type: str) -> str | None:
        return static(cls.TYPE_ICONS[item_type])

    @classmethod
    def placeholder_url_for(cls, item_type: str) -> str:
        """
        Returns the placeholder image for missing items, based on item type
        """
        return static(cls.PLACEHOLDER[item_type])

    @classmethod
    def attribute_field_names(cls) -> list[str]:
        """
        Returns a list of all abstract attribute names
        Returns:
            names(list): list of all abstract attribute names
        """
        fields = cls._meta.get_fields()
        return [
            field.name
            for field in fields
            if field.many_to_one and issubclass(field.related_model, AbstractAttribute)
        ]

    @property
    def rarity_ring(self) -> str:
        """
        Returns the rarity ring class based on rarity
        """
        return self.rarity_ring_for(self.rarity)

    @property
    def rarity_label(self) -> str:
        return self.rarity_label_for(self.rarity)

    @property
    def rarity_text(self) -> str:
        return self.rarity_text_for(self.rarity)

    @classmethod
    def rarity_ring_for(cls, rarity: int) -> str:
        rar = cls.RARITIES.get(rarity)
        if rar is not None:
            return rar.ring
        return "ring-base-300"

    @classmethod
    def rarity_label_for(cls, rarity: int) -> str:
        rar = cls.RARITIES.get(rarity)
        if rar is not None:
            return rar.label
        return ""

    @classmethod
    def rarity_text_for(cls, rarity: int) -> str:
        rar = cls.RARITIES.get(rarity)
        if rar is not None:
            return rar.text
        return "text-base-300"

class AbstractPull(models.Model):
    """
    Abstract base class for pulls

    Attributes:
        id(str): game specific pull id
        uid(str): user identifier
        gacha_type(str): banner pool (not banner)
        time(str): timestamp
    """

    id = models.CharField(max_length=100, verbose_name=_("Pull id"), primary_key=True)
    uid = models.CharField(
        max_length=50, verbose_name=_("UID"), help_text=_("User connected to this pull")
    )
    gacha_type = models.CharField(
        max_length=8,
        verbose_name=_("Gacha Type"),
        help_text=_("Identifier of the gacha pool, defined by the game"),
    )
    time = models.DateTimeField(
        verbose_name=_("Time"), help_text=_("Timestamp pull was made"), null=True, blank=True
    )

    item = models.ForeignKey(
        "Item",
        help_text=_("Item obtained in pull"),
        verbose_name=_("Item"),
        related_name="pulls",
        on_delete=models.PROTECT,
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.id} - {self.time}"

    @property
    def is_highest_rank(self):
        """
        Returns true if the pull contains the highest available rarity
        """
        return self.item.rarity == max(self.item.RARITIES)

    @property
    def is_lost(self):
        """
        Returns true if contains a standard item
        """
        raise NotImplementedError


class AbstractPityPull(AbstractPull):
    """
    Abstract pull using a pity and fifty fifty system
    """

    pity = models.IntegerField(
        verbose_name=_("Pity"), help_text=_("pull pity (1-xx)"), null=True, blank=True
    )

    fifty_fifty = models.CharField(
        blank=True,
        choices=FiftyFifty,
        default=FiftyFifty.NONE,
        max_length=10,
        verbose_name=_("Fifty Fifty"),
        help_text=_("Info about fifty fifty won or loss"),
    )

    featured_pity = models.IntegerField(
        verbose_name=_("Featured pity"),
        help_text=_("Pity required for featured item"),
        null=True,
        blank=True,
    )

    # relations required by loses_fifty_fifty, loaded with select_related while recalculating pity
    pity_related: tuple[str, ...] = ("item",)

    class Meta(AbstractPull.Meta):
        abstract = True

    @property
    def is_lost(self):
        return self.fifty_fifty == FiftyFifty.LOST

    @property
    def loses_fifty_fifty(self) -> bool:
        """
        Decides if this highest rank pull lost the 50/50, used to calculate fifty_fifty.
        Override if the game knows the featured item (e.g. by banner)
        """
        return self.item.is_standard


class AbstractAttribute(models.Model):
    """
    Abstract base class for game specific attributes

    Attributes:
        name(str): unique attribute name
        icon(str): attribute icon
    """

    name = models.CharField(
        max_length=50,
        verbose_name=_("Name"),
        help_text=_("Name of attribute"),
        unique=True,
    )
    icon = models.ImageField(
        verbose_name=_("Attribute icon"),
        help_text=_("Attribute icon"),
        null=True,
        blank=True,
        upload_to=UploadTo("name"),
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.name}"

    @property
    def icon_url(self) -> str | None:
        return self.icon.url if self.icon else None


class GameSettings(models.Model):
    game_key = models.CharField(max_length=20, unique=True, verbose_name=_("Game Key"))
    visible = models.BooleanField(
        default=True, verbose_name=_("Visible"), help_text=_("Defines visibility in nav bar")
    )

    def __str__(self):
        return self.game_key
