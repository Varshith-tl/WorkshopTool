"""One way to page a list, so every list pages the same way.

`data` stays an array. The envelope is `{ success, data, error }` and adding a
fourth key for paging metadata would change the shape of every response in the
product to solve a problem four endpoints have.

The cursor is the `created_at` of the oldest row the caller already holds,
rather than an offset. Rows arrive while a facilitator is reading — a
contribution lands, everything shifts down one, and offset paging shows them a
row they already read. A timestamp cursor is stable under insertion at the top,
which is the only place rows are inserted here.

Ties on `created_at` are broken by id so the order is total. Without that,
forty people submitting in the same millisecond can straddle a page boundary
and a row can be skipped.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Query
from sqlalchemy import Select, and_, or_
from sqlalchemy.orm import Session

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


class Page:
    """How much, and from where."""

    def __init__(
        self,
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=MAX_LIMIT,
                description=f"Rows to return, at most {MAX_LIMIT}.",
            ),
        ] = DEFAULT_LIMIT,
        before: Annotated[
            datetime | None,
            Query(
                description="Rows older than this — the created_at of your last row.",
            ),
        ] = None,
        before_id: Annotated[
            uuid.UUID | None,
            Query(description="The id of that same row, to break ties on created_at."),
        ] = None,
        after: Annotated[
            datetime | None,
            Query(
                description="Rows newer than this — for lists read oldest first.",
            ),
        ] = None,
        after_id: Annotated[
            uuid.UUID | None,
            Query(description="The id of that same row, to break ties on created_at."),
        ] = None,
    ) -> None:
        self.limit = limit
        self.before = before
        self.before_id = before_id
        self.after = after
        self.after_id = after_id

    def apply(self, statement: Select[Any], model: Any, session: Session) -> Select[Any]:
        """Newest first, capped, and starting after the caller's cursor.

        The cursor is (created_at, id), not created_at alone. Forty people
        submitting in the same second share a timestamp, and a timestamp-only
        cursor either repeats those rows or skips them depending on which side
        of the comparison they fall. The id breaks the tie the same way the
        ordering does, so the two agree.

        The session is here for the cursor's awareness, not for querying.
        Postgres holds these as timestamptz and compares against an aware
        value; SQLite holds them naive, and binding an aware datetime there
        compares two differently-shaped strings and silently matches nothing.
        The same dialect check guards `PostgresBus.publish`.
        """
        if self.before is not None:
            cursor = self._as_stored(self.before, session)
            older = model.created_at < cursor
            if self.before_id is not None:
                same_moment = and_(model.created_at == cursor, model.id < self.before_id)
                older = or_(older, same_moment)
            statement = statement.where(older)
        return statement.order_by(model.created_at.desc(), model.id.desc()).limit(self.limit)

    def apply_oldest_first(
        self, statement: Select[Any], model: Any, session: Session
    ) -> Select[Any]:
        """The same walk, in the other direction — for lists read front to back.

        Questions are answered first-asked-first, so the first page has to be
        the oldest rows, not the newest. The comparison and the ORDER BY flip
        together: reversing only one of them either repeats the first page
        forever or skips everything after it.
        """
        if self.after is not None:
            cursor = self._as_stored(self.after, session)
            newer = model.created_at > cursor
            if self.after_id is not None:
                same_moment = and_(model.created_at == cursor, model.id > self.after_id)
                newer = or_(newer, same_moment)
            statement = statement.where(newer)
        return statement.order_by(model.created_at.asc(), model.id.asc()).limit(self.limit)

    @staticmethod
    def _as_stored(moment: datetime, session: Session) -> datetime:
        bind = session.get_bind()
        if bind.dialect.name == "postgresql" or moment.tzinfo is None:
            return moment
        return moment.astimezone(UTC).replace(tzinfo=None)


PageDep = Annotated[Page, Depends()]
