"""Request and response shapes for the memories routes."""

import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.modules.memories.models import TITLE_MAX_LENGTH, AttachmentKind, MemoryType

CONTENT_MAX_LENGTH = 10_000

# Spaces at both ends are removed before the length is checked, so "   " counts as empty.
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX_LENGTH)
]


class MemoryUpdate(BaseModel):
    """What the browser sends to change a saved memory: the title, the pin, or both."""

    title: Title | None = Field(default=None, description="The new title")
    is_pinned: bool | None = Field(default=None, description="Pin (true) or unpin (false) it")

    @model_validator(mode="after")
    def require_a_change(self) -> Self:
        """Refuse an empty change, so a request always says what to change."""
        if self.title is None and self.is_pinned is None:
            raise ValueError("Send a title, is_pinned, or both.")
        return self


class AttachmentResponse(BaseModel):
    """One file saved as part of a memory."""

    id: uuid.UUID
    kind: AttachmentKind
    file_name: str
    file_url: str = Field(description="Where the file can be viewed or downloaded")
    file_size: int = Field(description="Size in bytes")
    preview_rows: list[list[str]] | None = Field(
        description="For spreadsheets: the first rows, header first; otherwise null"
    )


class LinkPreviewResponse(BaseModel):
    """What a saved web page is about, read from the page."""

    title: str
    description: str | None


class MemoryReference(BaseModel):
    """A pointer to another memory: enough to show its title and open it."""

    id: uuid.UUID
    title: str


class MemoryResponse(BaseModel):
    """What the API returns for a saved memory."""

    id: uuid.UUID
    type: MemoryType
    title: str
    is_pinned: bool = Field(description="True when the user pinned it to the top of the list")
    raw_text: str | None = Field(description="The typed text; null when only files were saved")
    attachments: list[AttachmentResponse]
    summary: str | None = Field(description="A 1-3 line AI summary; null when there is none")
    link_preview: LinkPreviewResponse | None = Field(
        description="For a saved link: the page's title and description; otherwise null"
    )
    source_memory: MemoryReference | None = Field(
        description="For a saved answer: the memory it was asked about; otherwise null"
    )
    created_at: datetime


class MemoryListResponse(BaseModel):
    """One page of the user's memories, plus how many they have in total."""

    items: list[MemoryResponse] = Field(
        description="This page's memories: pinned first, then the rest, each newest first"
    )
    total: int = Field(description="How many memories match the filters, over all pages")
    limit: int = Field(description="The page size that was asked for")
    offset: int = Field(description="How many memories were skipped")
