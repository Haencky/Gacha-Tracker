import logging
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from django.contrib import messages
from django.db import models, transaction
from django.utils.translation import gettext

from core.exceptions import CursorError, ItemCatalogError

type Stream = str | None  # src stream (like gacha type -> returns one dataset to be fetched)
type Cursor = str | None  # pointer to next element


class AbstractPullRecord(ABC):
    """
    Abstract base class for custom pull record classes

    Attributes:
        time(str): timestamp
        id(str): pull identifier
        uid(str): account identifier
        gacha_type(str): gacha type
    """

    time: str
    id: str
    uid: str
    gacha_type: str


class AbstractParser[R: AbstractPullRecord](ABC):
    """
    Abstract base class for custom parser classes
    """

    @abstractmethod
    def fetch(self) -> list[R]:
        """
        Abstract function for any type of import

        Returns:
            records(list[AbstractPullRecord])
        """


class PaginationParser[R: AbstractPullRecord](AbstractParser[R]):
    """
    Abstract api parser that uses pagination
    """

    page_size: int
    logger: logging.Logger

    def fetch(self) -> list[R]:
        records: list[R] = []
        for stream in self.streams():
            records.extend(self._fetch_stream(stream))
        return records

    def _fetch_stream(self, stream: Stream) -> list[R]:
        """
        Fetches a singe stream
        """
        records: list[R] = []
        cursor: Cursor = None
        while True:
            page = self.fetch_page(stream, cursor)
            records.extend(page)
            next_cursor = self.next_cursor(page)
            if next_cursor is None:
                self.logger.debug("Fetched %d records for stream %s", len(records), stream)
                return records
            elif next_cursor == cursor:
                raise CursorError("Cursor did not move. Running in a loop!")
            cursor = next_cursor

    @abstractmethod
    def streams(self) -> Iterable[Stream]:
        """
        Lists all available streams
        """

    @abstractmethod
    def fetch_page(self, stream: Stream, cursor: Cursor) -> list[R]:
        """
        Fetches a single page

        Args:
            stream(Stream): stream to be fetched
            cursor(Cursor): pointer to last id

        Returns:
            list(R): list of fetched records from page
        """

    def next_cursor(self, page: list[R]) -> Cursor:
        if len(page) < self.page_size:
            return None
        return page[-1].id


class AbstractPullWriter[R: AbstractPullRecord, M: models.Model](ABC):
    """
    Abstract base class for custom writer classes
    """

    model: type[M]
    logger: logging.Logger

    def write(self, records: list[R]) -> ImportResult:
        """
        Writes given pull records to database
        Calls support functions if needed

        Args:
            record(list): pulls to be written to the DB
        """
        incoming_ids = [x.id for x in records]
        existing_ids = set(
            self.model.objects.filter(id__in=incoming_ids).values_list("id", flat=True)
        )
        new_records = [r for r in records if r.id not in existing_ids]
        pulls: list[M] = []
        unknown_items: set[str] = set()

        with transaction.atomic():
            for record in new_records:
                try:
                    obj = self.build_instance(record)
                    pulls.append(obj)
                except ItemCatalogError:
                    unknown_items.add(key := self.unknown_key(record))
                    self.logger.warning("Added item %s to unknown items", key)
                    continue

            self.model.objects.bulk_create(pulls)
        self.logger.info(
            "Import finished: %d created, %d skipped, %d new items",
            len(pulls),
            len(existing_ids),
            self.new_item_count(),
        )
        return ImportResult(
            created=len(pulls),
            skipped=len(existing_ids),
            new_items=self.new_item_count(),
            unknown_items=unknown_items,
        )

    def result_messages(self, result: ImportResult) -> list[ImportMessage]:
        """
        Messages describing the result of write() for the user.
        Override to describe other things than pulls (e.g. pets)

        Args:
            result(ImportResult): result returned by write()
        """
        msgs = []
        if result.created:
            msgs.append(
                ImportMessage(
                    messages.SUCCESS,
                    gettext("Imported pulls: %(created)d, New items: %(items)d")
                    % {"created": result.created, "items": result.new_items},
                )
            )
        if result.unknown_items:
            msgs.append(
                ImportMessage(
                    messages.WARNING,
                    gettext("Unknown items: %(count)d") % {"count": len(result.unknown_items)},
                )
            )
        return msgs

    @abstractmethod
    def build_instance(self, record: R) -> M:
        """
        Builds an instance of given model (and all required models)

        Args:
            record(R): record to be created in DB

        Raises:
            ItemCatalogError
        """

    @abstractmethod
    def unknown_key(self, record: R) -> str:
        """
        Returns the key of unknown item
        """

    @abstractmethod
    def new_item_count(self) -> int:
        """
        Returns the amount of new created items
        """


class Cache[K, V]:
    """
    Lookup table that creates missing entries on demand and counts how many were created

    Params:
        initial(dict[K, V]): initial dictionary
    """

    def __init__(self, initial: dict[K, V]) -> None:
        self.data = dict(initial)
        self.created = 0

    def get_or_create(self, key: K, create: Callable[[], V]) -> tuple[V, bool]:
        """
        Returns (a new created) value for given key k.
        Then saves it in cache.

        Args:
            key(K): key
            create(Callable): create function

        Returns:
            ret(tuple[V, bool]): obj, True if created; obj, False if not created
        """
        if key not in self.data:
            obj = create()
            self.data[key] = obj
            self.created += 1
            return obj, True
        return self.data[key], False


@dataclass
class ImportResult:
    created: int
    skipped: int
    new_items: int
    unknown_items: set[str]


@dataclass
class ImportMessage:
    """
    Message for the user, independent from the request

    Attributes:
        level(int): message level (django.contrib.messages constants, e.g. messages.SUCCESS)
        text(str): translated message
    """

    level: int
    text: str


@dataclass
class ImportJob[R: AbstractPullRecord]:
    """
    A parser and the writer storing what the parser fetched

    Attributes:
        parser(AbstractParser): source of the records
        writer(AbstractPullWriter): writes the records to the database
    """

    parser: AbstractParser[R]
    writer: AbstractPullWriter[R, Any]

    def run(self) -> ImportResult:
        """
        Fetches all records and writes them

        Raises:
            PullImportError: expected errors like invalid authkeys
        """
        return self.writer.write(self.parser.fetch())
