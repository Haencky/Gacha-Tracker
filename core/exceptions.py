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
