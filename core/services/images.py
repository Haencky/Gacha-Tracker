from django.core.files.base import ContentFile
from pathlib import PurePosixPath
import requests
import logging
from django.db.models.fields.files import ImageFieldFile
from django.db.models import Q
from core.games import GameConfig
from dataclasses import dataclass


@dataclass
class ServiceCount:
    """
    Result class for counting service fails and successes

    Attributes:
        success(int): amount of successful
        fail(int): amount of failed
    """

    success: int = 0
    fail: int = 0

    def __add__(self, other):
        return ServiceCount(success=self.success + other.success, fail=self.fail + other.fail)


def _missing(field: str) -> Q:
    return Q(**{f"{field}__isnull": True}) | Q(**{field: ""})


class ImageDownloader:
    """
    Image downloader class

    Attributes:
        game(GameConfig): game config
    """

    def __init__(
        self,
        game: GameConfig,
    ):
        self.game = game
        self.info = game.img_info
        self.logger = logging.getLogger(f"{game.slug}.images")

    def download(self) -> ServiceCount:
        if self.info is None:
            return ServiceCount()
        return self.download_attributes() + self.download_items()

    def download_attributes(self) -> ServiceCount:
        """
        Download attribute icons
        Returns:
            result (ServiceCount): info about success and failures
        """
        result = ServiceCount()
        if self.info is None:
            return result
        for field in self.info.attribute_img_paths:
            model = self.game.item_model._meta.get_field(field).related_model
            for attr in model._default_manager.filter(_missing("icon")):
                result += self._fetch(self.info.attribute_url(field, attr.name), attr.icon)
        return result

    def download_items(self) -> ServiceCount:
        """
        Download item icons and splash arts
        Returns:
            result (ServiceCount): info about success and failures
        """
        result = ServiceCount()
        if self.info is None:
            return result
        for item_type, kind in self.info.item_img_paths:
            items = self.game.item_model._default_manager.filter(
                _missing(kind), item_type=item_type
            )
            for item in items:
                url = self.info.item_url(item_type, kind, **self.game.image_context(item))
                result += self._fetch(url, getattr(item, kind))
        return result

    def _fetch(self, url:str, target: ImageFieldFile) -> ServiceCount:
        try:
            response = requests.get(url, timeout=5)
            response.raise_for_status()
        except requests.RequestException as e:
            self.logger.warning("Failed to fetch image %s (%s", url, e)
            return ServiceCount(fail=1)
        target.save(PurePosixPath(url).name, ContentFile(response.content), save=True)
        return ServiceCount(success=1)