from django.utils.translation import gettext


class CursorError(Exception):
    """
    Cursor error during pagination
    """

    def __init__(self, msg: str):
        super().__init__(msg)


class ItemCatalogError(Exception):
    """
    Base class for item catalog errors
    """

    def __init__(self, message: str):
        super().__init__(message)


class ItemCatalogItemDoesNotExistError(ItemCatalogError):
    """
    Error if item_id does not exists in response json
    """


class NoSuchGameError(Exception):
    """
    Error if no game was registered for given slug
    """

    def __init__(self, msg: str, slug: str):
        super().__init__(msg)
        self.slug = slug


class PullImportError(Exception):
    """
    Base class for expected errors during an import (invalid authkey, unreadable file, ...)
    Subclasses define a message that can be shown to the user
    """

    @property
    def user_message(self) -> str:
        return gettext("Import failed")


class UnknownAttributeError(Exception):
    def __init__(self, msg):
        super().__init__(msg)
