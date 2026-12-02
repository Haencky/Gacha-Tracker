from core.exceptions import ApiConnectionError, ApiError, ItemCatalogError


class ItemCatalogUnknownTypeError(ItemCatalogError):
    """
    Error if "characters" and "lightcones" got renamed
    """


class ItemCatalogItemDoesNotExistError(ItemCatalogError):
    """
    Error if item_id does not exists in response json
    """


class FileError(Exception):
    """
    Error for unreadable files
    """

    def __init__(self, message: str, type: str = "legacy"):
        self.type = type
        super().__init__(message)


class LegacyFileError(FileError):
    """
    Error if the legacy database file can not be read
    """

    def __init__(self, message, type="legacy"):
        super().__init__(message, "legacy")


class UIDError(Exception):
    """
    Error if uid cant be pased
    """

    def __init__(self, message):
        super().__init__(message)


class LanguageError(ApiError):
    def __init__(self, message):
        self.retcode = -108
        super().__init__(message)


class RateLimitError(ApiConnectionError):
    """
    Error if API was visited to often
    """
