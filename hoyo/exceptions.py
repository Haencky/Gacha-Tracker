from django.utils.translation import gettext

from core.exceptions import PullImportError


class ApiError(PullImportError):
    """
    Base Exception for Api Errors
    """

    def __init__(self, message: str, retcode: int | None = None):
        self.retcode = retcode
        super().__init__(message)

    @property
    def user_message(self) -> str:
        return gettext("Failed to connect to the API")


class AuthkeyError(ApiError):
    """
    Error for invalid authkeys
    """

    @property
    def user_message(self) -> str:
        return gettext("Invalid authkey")


class AuthkeyTimeoutError(ApiError):
    """
    Error for timeouted authkeys
    """

    @property
    def user_message(self) -> str:
        return gettext("Authkey is too old")


class ApiConnectionError(ApiError):
    """
    Error for API connection errors
    """


class GachaTypeError(Exception):
    """
    Error for invalid gacha types
    """

    def __init__(self, message: str):
        super().__init__(message)


class RateLimitError(ApiConnectionError):
    """
    Error if API was visited to often
    """

    @property
    def user_message(self) -> str:
        return gettext("Visited too frequently")
