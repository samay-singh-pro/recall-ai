from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import get_settings
from app.main import create_app

pytestmark = pytest.mark.anyio

SIGNUP_URL = "/api/v1/auth/signup"
MEMORIES_URL = "/api/v1/memories"

MAX_FILE_BYTES = get_settings().max_file_size_mb * 1024 * 1024
PNG_BYTES = b"\x89PNG\r\n\x1a\n fake image"
JPEG_BYTES = b"\xff\xd8\xff\xe0 fake jpeg"
WEBP_BYTES = b"RIFF\x00\x00\x00\x00WEBP fake"
PDF_BYTES = b"%PDF-1.4 fake pdf"
XLSX_BYTES = b"PK\x03\x04 fake sheet"
XLS_BYTES = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 fake sheet"
CSV_BYTES = b"date,amount\n2026-01-01,10.50\n"


@pytest.fixture
async def client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """An HTTP client talking to the app, backed by the throwaway database from `engine`."""
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def sign_up(client: AsyncClient) -> dict[str, str]:
    response = await client.post(
        SIGNUP_URL, json={"name": "Asha", "email": "asha@example.com", "password": "correct horse"}
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def upload(
    client: AsyncClient, headers: dict[str, str], *files: tuple[str, bytes, str]
) -> Response:
    return await client.post(
        MEMORIES_URL, files=[("files", file) for file in files], headers=headers
    )


@pytest.mark.parametrize(
    ("file_name", "data", "label", "kind", "stored_type"),
    [
        ("bank.csv", CSV_BYTES, "text/plain", "excel", "text/csv"),
        ("bank.csv", CSV_BYTES, "", "excel", "text/csv"),
        ("bank.CSV", CSV_BYTES, "application/octet-stream", "excel", "text/csv"),
        (
            "budget.xlsx",
            XLSX_BYTES,
            "",
            "excel",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        ("old.xls", XLS_BYTES, "application/octet-stream", "excel", "application/vnd.ms-excel"),
        ("menu.pdf", PDF_BYTES, "application/octet-stream", "pdf", "application/pdf"),
        ("photo.png", PNG_BYTES, "application/octet-stream", "image", "image/png"),
        ("IMG_1.JPG", JPEG_BYTES, "", "image", "image/jpeg"),
        ("pic.webp", WEBP_BYTES, "image/x-unknown", "image", "image/webp"),
    ],
)
async def test_a_mislabelled_supported_file_is_saved_with_a_normalised_type(
    client: AsyncClient, file_name: str, data: bytes, label: str, kind: str, stored_type: str
) -> None:
    headers = await sign_up(client)

    response = await upload(client, headers, (file_name, data, label))

    assert response.status_code == 201
    [attachment] = response.json()["attachments"]
    assert attachment["kind"] == kind
    download = await client.get(attachment["file_url"], headers=headers)
    assert download.headers["content-type"].split(";")[0] == stored_type


@pytest.mark.parametrize(
    ("file_name", "data", "label"),
    [
        ("IMG_1.HEIC", b"\x00\x00\x00\x18ftypheic", "image/heic"),
        ("IMG_1.HEIC", b"\x00\x00\x00\x18ftypheic", ""),
        ("logo.svg", b"<svg></svg>", "image/svg+xml"),
        ("logo.svg", b"<svg></svg>", ""),
        ("notes.xyz", b"hello", "application/octet-stream"),
        ("fake.png", b"MZ not an image", "application/octet-stream"),
        ("fake.pdf", b"not a pdf", ""),
        ("fake.xlsx", b"not a zip", ""),
        ("binary.csv", b"a,b\x00\x01\x02", "text/plain"),
    ],
)
async def test_an_unsupported_or_fake_file_is_still_refused(
    client: AsyncClient, file_name: str, data: bytes, label: str
) -> None:
    headers = await sign_up(client)

    response = await upload(client, headers, (file_name, data, label))

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_file_type"


async def test_a_mislabelled_file_over_the_size_limit_is_still_refused(
    client: AsyncClient,
) -> None:
    headers = await sign_up(client)
    too_big = b"x" * (MAX_FILE_BYTES + 1)

    response = await upload(client, headers, ("bank.csv", too_big, "text/plain"))

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


async def test_a_mislabelled_file_exactly_at_the_size_limit_is_saved(
    client: AsyncClient,
) -> None:
    headers = await sign_up(client)
    at_limit = b"x" * MAX_FILE_BYTES

    response = await upload(client, headers, ("bank.csv", at_limit, "text/plain"))

    assert response.status_code == 201


async def test_a_sixth_file_is_still_refused(client: AsyncClient) -> None:
    headers = await sign_up(client)
    files = [
        (f"bank{n}.csv", CSV_BYTES, "text/plain")
        for n in range(get_settings().max_files_per_memory + 1)
    ]

    response = await upload(client, headers, *files)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "too_many_files"
