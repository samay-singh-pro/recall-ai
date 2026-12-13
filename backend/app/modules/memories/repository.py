"""Database queries for memories and their attachments. No business rules live here."""

import uuid
from collections.abc import Sequence

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modules.memories.models import Attachment, Memory, MemoryType


class PinLimitExceededError(Exception):
    """The pin was not saved because the user already has the most pins allowed."""


class MemoryRepository:
    """Reads and writes rows of the memories and attachments tables."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_memory(
        self,
        user_id: uuid.UUID,
        memory_id: uuid.UUID,
        memory_type: MemoryType,
        title: str,
        raw_text: str | None,
        source_url: str | None,
        attachments: list[Attachment],
    ) -> Memory:
        """Save a new memory, with its attachments, that belongs to this user."""
        memory = Memory(
            id=memory_id,
            user_id=user_id,
            type=memory_type,
            title=title,
            raw_text=raw_text,
            source_url=source_url,
            attachments=attachments,
        )
        self._session.add(memory)
        await self._session.commit()
        return memory

    async def list_memories(
        self,
        user_id: uuid.UUID,
        limit: int,
        offset: int,
        memory_types: Sequence[MemoryType] | None = None,
        pinned: bool | None = None,
    ) -> list[Memory]:
        """Return one page of this user's memories: pinned first, then the rest, newest first."""
        # id is a tie-breaker so two memories saved at the same moment never swap between pages.
        query = (
            select(Memory)
            .where(*self._filters(user_id, memory_types, pinned))
            .order_by(Memory.is_pinned.desc(), Memory.created_at.desc(), Memory.id)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        return list(result.scalars())

    async def count_memories(
        self,
        user_id: uuid.UUID,
        memory_types: Sequence[MemoryType] | None = None,
        pinned: bool | None = None,
    ) -> int:
        """Return how many of this user's memories match the filters, over all pages."""
        query = (
            select(func.count())
            .select_from(Memory)
            .where(*self._filters(user_id, memory_types, pinned))
        )
        return await self._session.scalar(query) or 0

    @staticmethod
    def _filters(
        user_id: uuid.UUID, memory_types: Sequence[MemoryType] | None, pinned: bool | None
    ) -> list[ColumnElement[bool]]:
        """The conditions shared by the page query and the count, so `total` always matches."""
        conditions = [Memory.user_id == user_id]
        if memory_types:
            conditions.append(Memory.type.in_(memory_types))
        if pinned is not None:
            conditions.append(Memory.is_pinned.is_(pinned))
        return conditions

    async def find_memory(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> Memory | None:
        """Return this user's memory with this id, or None (also when it is someone else's)."""
        query = select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def find_attachment(
        self, user_id: uuid.UUID, memory_id: uuid.UUID, attachment_id: uuid.UUID
    ) -> Attachment | None:
        """Return this user's attachment of this memory, or None (also when it's someone else's)."""
        query = select(Attachment).where(
            Attachment.id == attachment_id,
            Attachment.memory_id == memory_id,
            Attachment.user_id == user_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def update_memory(
        self,
        user_id: uuid.UUID,
        memory_id: uuid.UUID,
        title: str | None,
        is_pinned: bool | None,
        pin_limit: int,
    ) -> Memory | None:
        """Change the title and/or the pin of this user's memory, all or nothing.

        Returns None if they have no such memory. Raises PinLimitExceededError if pinning it would
        put them over `pin_limit`; nothing is changed then (the title is not saved either).
        """
        memory = await self.find_memory(user_id, memory_id)
        if memory is None:
            return None
        if title is not None:
            memory.title = title
        if is_pinned is False:
            memory.is_pinned = False
        elif is_pinned and not memory.is_pinned:
            # Lock all of this user's memory rows first. On Postgres a second pin request for the
            # same user waits here until the first commits, so its count below sees that pin; two
            # UPDATEs on different rows would otherwise both pass the count. (SQLite has no row
            # locks, but it runs one writer at a time, so the order is safe there too.)
            await self._session.execute(
                select(Memory.id).where(Memory.user_id == user_id).with_for_update()
            )
            # One conditional UPDATE then does the count and the pin together.
            # The alias keeps the count over the whole table.
            other = aliased(Memory)
            pinned_count = (
                select(func.count())
                .where(other.user_id == user_id, other.is_pinned.is_(True))
                .scalar_subquery()
            )
            pin = (
                update(Memory)
                .where(Memory.id == memory_id, Memory.user_id == user_id, pinned_count < pin_limit)
                .values(is_pinned=True)
                .returning(Memory.id)
                .execution_options(synchronize_session=False)
            )
            # Autoflush sends a pending title change first, inside the same transaction.
            result = await self._session.execute(pin)
            if result.scalar_one_or_none() is None:
                await self._session.rollback()
                raise PinLimitExceededError
        await self._session.commit()
        # Reload: the conditional UPDATE changed the row behind the loaded object's back.
        await self._session.refresh(memory)
        return memory

    async def remove_memory(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> list[str] | None:
        """Delete this user's memory and its attachment rows.

        Returns the storage paths of its files so the caller can delete them too, or None if
        they have no such memory.
        """
        memory = await self.find_memory(user_id, memory_id)
        if memory is None:
            return None
        file_paths = [attachment.file_path for attachment in memory.attachments]
        await self._session.delete(memory)
        await self._session.commit()
        return file_paths
