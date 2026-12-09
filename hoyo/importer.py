import time
from abc import abstractmethod
from typing import Any
from urllib.parse import urlparse

import requests

from core.importer import AbstractPullRecord, Cursor, PaginationParser, Stream

from .exceptions import ApiConnectionError, AuthkeyError, AuthkeyTimeoutError, RateLimitError

MAX_ATTEMPTS = 3
REQUEST_DELAY = 0.3


class HoyoParser[R: AbstractPullRecord](PaginationParser[R]):
    """
    Parser for all hoyo games

    Params:
        authkey(str): authkey
        lang(str): language
    """

    cursor_param: str = "end_id"
    game_biz: str

    def __init__(self, authkey: str, lang: str) -> None:
        self.authkey = authkey
        self.lang = lang
        self.session = requests.Session()

    def base_params(self) -> dict[str, str]:
        return {
            "authkey": self.authkey,
            "lang": self.lang,
            "size": str(self.page_size),
            "authkey_ver": "1",
            "sign_type": "2",
            "game_biz": self.game_biz,
        }

    def fetch_page(self, stream: Stream, cursor: Cursor) -> list[R]:
        params = self.base_params()
        params[self.cursor_param] = cursor or "0"

        if stream is not None:
            params["gacha_type"] = stream

        data = self.api_get(self.get_base_url(stream), params)
        return self.parse_page(data, stream)

    @abstractmethod
    def get_base_url(self, stream: Stream) -> str:
        """
        Returns the base URL for given stream

        Args:
            stream(Stream): given stream

        Returns:
            url(str): url
        """

    @abstractmethod
    def parse_page(self, data: dict[str, Any], stream: Stream) -> list[R]:
        """
        Parses the given dictionary

        Args:
            data(dict[str, Any]): response returned from API

        Returns:
            records(list[R]): list of parsed records
        """

    def api_get(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        """
        Support function for calling hoyos API

        Args:
            url(str): url endpoint
            params(dict[str, str]): query parameters

        Returns:
            dict: data returned from the api
        """
        time.sleep(REQUEST_DELAY)
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = self.session.get(url, timeout=30, params=params)
                response.raise_for_status()
                j = response.json()
            except requests.RequestException as e:  # no http response
                raise ApiConnectionError("No HTTP response") from e
            try:
                retcode = j["retcode"]
            except KeyError as k:
                raise ApiConnectionError("No retcode provided") from k
            if retcode == 0:
                if j.get("data") is None:
                    raise ApiConnectionError("API returned no data")
                return j["data"]
            elif retcode == -110:  # visited to often
                endpoint = urlparse(url).path.rsplit("/", 1)[-1]
                self.logger.warning(
                    "Rate Limit error on %s (attempt %d/%d) waiting %d seconds",
                    endpoint,
                    attempt + 1,
                    MAX_ATTEMPTS,
                    2**attempt,
                )
                time.sleep(2**attempt)
                continue
            elif retcode == -101:  # http ok, authkey too old
                raise AuthkeyTimeoutError(j["message"], retcode=retcode)
            elif retcode == -100:  # invalid authkey
                raise AuthkeyError(j["message"], retcode=retcode)
            else:
                raise ApiConnectionError(j["message"], retcode=retcode)  # other error

        raise RateLimitError("Visited too frequently", retcode=-110)
