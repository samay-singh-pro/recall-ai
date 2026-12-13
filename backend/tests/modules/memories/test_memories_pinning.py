import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.main import create_app
from app.modules.memories.models import MAX_PINNED_MEMORIES, Memory

pytestmark = pytest.mark.anyio

SIGNUP_URL = "/api/v1/auth/signup"
MEMORIES_URL = "/api/v1/memories"
PDF = ("menu.pdf", b"%PDF-1.4 fake pdf bytes", "application/pdf")
PNG = ("photo.png", b"\x89PNG fake image bytes", "image/png")


@pytest.fixture
async def client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """An HTTP client talking to the app, backed by the throwaway database from `engine`."""
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def sign_up(client: AsyncClient, email: str) -> dict[str, str]:
    """Create an account and return the header that proves we are logged in as it."""
    response = await client.post(
        SIGNUP_URL, json={"name": "Asha", "email": email, "password": "correct horse"}
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def save_text(client: AsyncClient, headers: dict[str, str], text: str) -> dict[str, Any]:
    response = await client.post(MEMORIES_URL, data={"text": text}, headers=headers)
    memory: dict[str, Any] = response.json()
    return memory


async def save_file(
    client: AsyncClient, headers: dict[str, str], file: tuple[str, bytes, str]
) -> dict[str, Any]:
    response = await client.post(MEMORIES_URL, files=[("files", file)], headers=headers)
    memory: dict[str, Any] = response.json()
    return memory


async def set_pin(
    client: AsyncClient, headers: dict[str, str], memory_id: str, pinned: bool
) -> Response:
    return await client.patch(
        f"{MEMORIES_URL}/{memory_id}", json={"is_pinned": pinned}, headers=headers
    )


async def titles(client: AsyncClient, headers: dict[str, str], query: str = "") -> list[str]:
    response = await client.get(f"{MEMORIES_URL}?limit=100{query}", headers=headers)
    return [item["title"] for item in response.json()["items"]]


async def save_many(
    client: AsyncClient, headers: dict[str, str], count: int
) -> list[dict[str, Any]]:
    """Save `count` text memories named m0, m1, ...; m0 is the oldest."""
    return [await save_text(client, headers, f"m{index}") for index in range(count)]


async def test_pin_and_unpin_changes_is_pinned(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    memory = await save_text(client, headers, "passport")

    pinned = await set_pin(client, headers, memory["id"], True)
    assert pinned.status_code == 200
    assert pinned.json()["is_pinned"] is True
    got = await client.get(f"{MEMORIES_URL}/{memory['id']}", headers=headers)
    assert got.json()["is_pinned"] is True

    unpinned = await set_pin(client, headers, memory["id"], False)
    assert unpinned.json()["is_pinned"] is False
    got = await client.get(f"{MEMORIES_URL}/{memory['id']}", headers=headers)
    assert got.json()["is_pinned"] is False


async def test_new_memory_is_unpinned_by_default(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")

    memory = await save_text(client, headers, "hello")

    assert memory["is_pinned"] is False


async def test_pinned_memories_listed_first_each_group_newest_first(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    m0, m1, m2, m3, _m4 = await save_many(client, headers, 5)
    await set_pin(client, headers, m1["id"], True)
    await set_pin(client, headers, m3["id"], True)

    assert await titles(client, headers) == ["m3", "m1", "m4", "m2", "m0"]
    assert m0["is_pinned"] is False and m2["is_pinned"] is False


async def test_pinning_does_not_change_the_order_inside_the_group(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    m0, m1, _m2 = await save_many(client, headers, 3)
    # Pinned in the opposite order to their creation: the newer one must still come first.
    await set_pin(client, headers, m0["id"], True)
    await set_pin(client, headers, m1["id"], True)

    assert await titles(client, headers) == ["m1", "m0", "m2"]


async def test_paging_through_pinned_and_unpinned_has_no_duplicates_or_gaps(
    client: AsyncClient, engine: AsyncEngine
) -> None:
    headers = await sign_up(client, "asha@example.com")
    memories = await save_many(client, headers, 9)
    # Give every memory the same timestamp so only the id tie-breaker keeps the order stable.
    same_moment = datetime(2026, 1, 1, tzinfo=UTC)
    async with async_sessionmaker(engine)() as session:
        await session.execute(update(Memory).values(created_at=same_moment))
        await session.commit()
    for memory in memories[::3]:
        await set_pin(client, headers, memory["id"], True)

    seen: list[str] = []
    for offset in range(0, 9, 2):
        page = await client.get(f"{MEMORIES_URL}?limit=2&offset={offset}", headers=headers)
        seen += [item["id"] for item in page.json()["items"]]

    assert sorted(seen) == sorted(memory["id"] for memory in memories)
    full = await client.get(f"{MEMORIES_URL}?limit=100", headers=headers)
    assert seen == [item["id"] for item in full.json()["items"]]
    assert [item["is_pinned"] for item in full.json()["items"]] == [True] * 3 + [False] * 6


async def test_type_filter_accepts_several_values(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    await save_text(client, headers, "a note")
    await save_file(client, headers, PDF)
    await save_file(client, headers, PNG)

    assert await titles(client, headers, "&type=pdf") == ["menu.pdf"]
    assert await titles(client, headers, "&type=pdf&type=image") == ["photo.png", "menu.pdf"]


async def test_pinned_filter_true_and_false(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    _m0, m1, _m2 = await save_many(client, headers, 3)
    await set_pin(client, headers, m1["id"], True)

    assert await titles(client, headers, "&pinned=true") == ["m1"]
    assert await titles(client, headers, "&pinned=false") == ["m2", "m0"]


async def test_total_reflects_the_filters(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    note = await save_text(client, headers, "a note")
    pdf = await save_file(client, headers, PDF)
    await save_file(client, headers, PNG)
    await set_pin(client, headers, note["id"], True)
    await set_pin(client, headers, pdf["id"], True)

    async def total(query: str) -> int:
        response = await client.get(f"{MEMORIES_URL}?limit=1{query}", headers=headers)
        return int(response.json()["total"])

    assert await total("") == 3
    assert await total("&type=pdf&type=image") == 2
    assert await total("&pinned=true") == 2
    assert await total("&pinned=true&type=pdf") == 1


async def test_unknown_type_returns_422(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await client.get(f"{MEMORIES_URL}?type=bogus", headers=headers)

    assert response.status_code == 422
    [problem] = response.json()["detail"]
    assert problem["loc"] == ["query", "type", 0]


async def test_eleventh_pin_returns_409_with_error_shape(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    memories = await save_many(client, headers, MAX_PINNED_MEMORIES + 1)
    for memory in memories[:MAX_PINNED_MEMORIES]:
        assert (await set_pin(client, headers, memory["id"], True)).status_code == 200

    response = await set_pin(client, headers, memories[-1]["id"], True)

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "pin_limit_reached"
    assert "at most 10" in error["message"]
    got = await client.get(f"{MEMORIES_URL}/{memories[-1]['id']}", headers=headers)
    assert got.json()["is_pinned"] is False


async def test_pin_limit_is_per_user_and_unpin_frees_a_slot(client: AsyncClient) -> None:
    asha = await sign_up(client, "asha@example.com")
    ravi = await sign_up(client, "ravi@example.com")
    memories = await save_many(client, asha, MAX_PINNED_MEMORIES + 1)
    for memory in memories[:MAX_PINNED_MEMORIES]:
        await set_pin(client, asha, memory["id"], True)
    theirs = await save_text(client, ravi, "ravi's")

    assert (await set_pin(client, ravi, theirs["id"], True)).status_code == 200
    assert (await set_pin(client, asha, memories[-1]["id"], True)).status_code == 409
    await set_pin(client, asha, memories[0]["id"], False)
    assert (await set_pin(client, asha, memories[-1]["id"], True)).status_code == 200


async def test_pinning_an_already_pinned_memory_at_the_limit_succeeds(
    client: AsyncClient,
) -> None:
    headers = await sign_up(client, "asha@example.com")
    memories = await save_many(client, headers, MAX_PINNED_MEMORIES)
    for memory in memories:
        await set_pin(client, headers, memory["id"], True)

    response = await set_pin(client, headers, memories[0]["id"], True)

    assert response.status_code == 200
    assert response.json()["is_pinned"] is True


async def test_unpinning_an_unpinned_memory_succeeds(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    memory = await save_text(client, headers, "hello")

    response = await set_pin(client, headers, memory["id"], False)

    assert response.status_code == 200
    assert response.json()["is_pinned"] is False


async def test_pin_someone_elses_memory_returns_404(client: AsyncClient) -> None:
    asha = await sign_up(client, "asha@example.com")
    ravi = await sign_up(client, "ravi@example.com")
    memory = await save_text(client, asha, "private")

    response = await set_pin(client, ravi, memory["id"], True)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "memory_not_found"
    got = await client.get(f"{MEMORIES_URL}/{memory['id']}", headers=asha)
    assert got.json()["is_pinned"] is False


async def test_pin_unknown_memory_returns_404(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await set_pin(client, headers, str(uuid.uuid4()), True)

    assert response.status_code == 404


async def test_patch_title_only_pin_only_and_both_work(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    memory = await save_text(client, headers, "first")
    url = f"{MEMORIES_URL}/{memory['id']}"

    renamed = (await client.patch(url, json={"title": "Second"}, headers=headers)).json()
    assert (renamed["title"], renamed["is_pinned"]) == ("Second", False)

    pinned = (await client.patch(url, json={"is_pinned": True}, headers=headers)).json()
    assert (pinned["title"], pinned["is_pinned"]) == ("Second", True)

    both = await client.patch(url, json={"title": "Third", "is_pinned": False}, headers=headers)
    assert (both.json()["title"], both.json()["is_pinned"]) == ("Third", False)


@pytest.mark.parametrize(
    "body", [{}, {"title": None}, {"is_pinned": None}, {"title": None, "is_pinned": None}]
)
async def test_patch_empty_body_or_all_null_returns_422(
    client: AsyncClient, body: dict[str, Any]
) -> None:
    headers = await sign_up(client, "asha@example.com")
    memory = await save_text(client, headers, "first")

    response = await client.patch(f"{MEMORIES_URL}/{memory['id']}", json=body, headers=headers)

    assert response.status_code == 422
