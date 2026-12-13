from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.main import create_app
from app.modules.memories.errors import UnsupportedFileTypeError
from app.modules.memories.models import AttachmentKind
from app.modules.memories.service import resolve_file_type

SIGNUP_URL = "/api/v1/auth/signup"
MEMORIES_URL = "/api/v1/memories"


@pytest.mark.parametrize(
    ("content_type", "file_name", "kind", "stored_type"),
    [
        ("image/heic", "IMG_0001.HEIC", AttachmentKind.IMAGE, "image/heic"),
        ("image/heif", "IMG_0002.heif", AttachmentKind.IMAGE, "image/heif"),
        ("", "IMG_0001.HEIC", AttachmentKind.IMAGE, "image/heic"),
        ("application/octet-stream", "bank.csv", AttachmentKind.EXCEL, "text/csv"),
        ("application/csv", "bank.csv", AttachmentKind.EXCEL, "text/csv"),
        ("", "report.PDF", AttachmentKind.PDF, "application/pdf"),
        ("text/plain", "photo.jpeg", AttachmentKind.IMAGE, "image/jpeg"),
        ("text/csv", "bank.csv", AttachmentKind.EXCEL, "text/csv"),
    ],
)
def test_supported_files_are_recognised_whatever_the_label(
    content_type: str, file_name: str, kind: AttachmentKind, stored_type: str
) -> None:
    assert resolve_file_type(content_type, file_name) == (kind, stored_type)


@pytest.mark.parametrize(
    ("content_type", "file_name"),
    [
        ("image/svg+xml", "logo.svg"),
        ("", "logo.svg"),
        ("application/octet-stream", "setup.exe"),
        ("", "no_extension"),
        ("", None),
    ],
)
def test_unsupported_files_are_still_refused(content_type: str, file_name: str | None) -> None:
    with pytest.raises(UnsupportedFileTypeError):
        resolve_file_type(content_type, file_name)


@pytest.fixture
async def client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def _sign_up(client: AsyncClient) -> dict[str, str]:
    response = await client.post(
        SIGNUP_URL, json={"name": "Asha", "email": "asha@example.com", "password": "correct horse"}
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.mark.anyio
async def test_a_csv_labelled_application_csv_is_saved_as_text_csv(client: AsyncClient) -> None:
    headers = await _sign_up(client)

    response = await client.post(
        MEMORIES_URL,
        files=[("files", ("bank.csv", b"a,b\n1,2\n", "application/csv"))],
        headers=headers,
    )

    assert response.status_code == 201
    [attachment] = response.json()["attachments"]
    assert attachment["kind"] == "excel"
    download = await client.get(attachment["file_url"], headers=headers)
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")


@pytest.mark.anyio
async def test_an_unsupported_file_still_gets_415(client: AsyncClient) -> None:
    headers = await _sign_up(client)

    response = await client.post(
        MEMORIES_URL,
        files=[("files", ("setup.exe", b"MZ", "application/octet-stream"))],
        headers=headers,
    )

    assert response.status_code == 415
