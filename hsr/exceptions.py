from django.utils.translation import gettext

from core.exceptions import ItemCatalogError, PullImportError
from hoyo.exceptions import ApiError


class ItemCatalogUnknownTypeError(ItemCatalogError):
    """
    Error if "characters" and "lightcones" got renamed
    """


class FileError(PullImportError):
    """
    Error for unreadable files
    """

    def __init__(self, message: str, type: str = "legacy"):
        self.type = type
        super().__init__(message)

    @property
    def user_message(self) -> str:
        return gettext("File could not be read")


class LegacyFileError(FileError):
    """
    Error if the legacy database file can not be read
    """

    def __init__(self, message, type="legacy"):
        super().__init__(message, "legacy")


class UIDError(PullImportError):
    """
    Error if uid cant be pased
    """

    def __init__(self, message):
        super().__init__(message)

    @property
    def user_message(self) -> str:
        return gettext("Unable to fetch UID")


class LanguageError(ApiError):
    def __init__(self, message):
        self.retcode = -108
        super().__init__(message)
