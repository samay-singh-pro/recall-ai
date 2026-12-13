import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.main import create_app
from app.modules.memories.models import Memory

pytestmark = pytest.mark.anyio

SIGNUP_URL = "/api/v1/auth/signup"
MEMORIES_URL = "/api/v1/memories"
LIMIT_ERROR = {
    "error": {
        "code": "pin_limit_reached",
        "message": "You can pin at most 10 memories. Unpin one first.",
    }
}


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


async def save(client: AsyncClient, headers: dict[str, str], text: str) -> dict[str, Any]:
    """Save a text memory and return its JSON."""
    response = await client.post(MEMORIES_URL, data={"text": text}, headers=headers)
    created: dict[str, Any] = response.json()
    return created


async def pin(
    client: AsyncClient, headers: dict[str, str], memory_id: str, is_pinned: bool = True
) -> Response:
    """PATCH the pin of one memory and return the response."""
    return await client.patch(
        f"{MEMORIES_URL}/{memory_id}", json={"is_pinned": is_pinned}, headers=headers
    )


async def titles(client: AsyncClient, headers: dict[str, str], **params: str | int) -> list[str]:
    """The titles on one list page, in order."""
    response = await client.get(MEMORIES_URL, params=params, headers=headers)
    return [item["title"] for item in response.json()["items"]]


async def test_a_new_memory_is_unpinned(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")

    created = await save(client, headers, "hello")

    assert created["is_pinned"] is False


async def test_pinning_and_unpinning_a_memory(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    created = await save(client, headers, "hello")

    pinned = await pin(client, headers, created["id"], True)
    assert pinned.status_code == 200
    assert pinned.json() == {**created, "is_pinned": True}
    stored = await client.get(f"{MEMORIES_URL}/{created['id']}", headers=headers)
    assert stored.json()["is_pinned"] is True

    unpinned = await pin(client, headers, created["id"], False)
    assert unpinned.json()["is_pinned"] is False


async def test_a_request_can_change_the_title_and_the_pin_together(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    created = await save(client, headers, "hello")

    response = await client.patch(
        f"{MEMORIES_URL}/{created['id']}",
        json={"title": "Greeting", "is_pinned": True},
        headers=headers,
    )

    assert response.status_code == 200
    assert (response.json()["title"], response.json()["is_pinned"]) == ("Greeting", True)


async def test_renaming_does_not_change_the_pin(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    created = await save(client, headers, "hello")
    await pin(client, headers, created["id"])

    response = await client.patch(
        f"{MEMORIES_URL}/{created['id']}", json={"title": "Renamed"}, headers=headers
    )

    assert (response.json()["title"], response.json()["is_pinned"]) == ("Renamed", True)


@pytest.mark.parametrize(
    "body", [{}, {"title": None}, {"is_pinned": None}, {"title": None, "is_pinned": None}]
)
async def test_an_empty_change_returns_422(client: AsyncClient, body: dict[str, Any]) -> None:
    headers = await sign_up(client, "asha@example.com")
    created = await save(client, headers, "hello")

    response = await client.patch(f"{MEMORIES_URL}/{created['id']}", json=body, headers=headers)

    assert response.status_code == 422


async def test_pinned_memories_come_first_each_group_newest_first(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    memories = [await save(client, headers, name) for name in ["a", "b", "c", "d", "e"]]
    # Pin the oldest and the third; they must lead, newest of the two first.
    await pin(client, headers, memories[0]["id"])
    await pin(client, headers, memories[2]["id"])

    assert await titles(client, headers) == ["c", "a", "e", "d", "b"]


async def test_paging_through_pinned_and_equal_timestamps_has_no_duplicates_or_gaps(
    client: AsyncClient, engine: AsyncEngine
) -> None:
    headers = await sign_up(client, "asha@example.com")
    names = [f"m{index}" for index in range(7)]
    memories = [await save(client, headers, name) for name in names]
    for memory in memories[:2]:
        await pin(client, headers, memory["id"])
    # Give everything the same timestamp: only the id tie-breaker can keep the order stable.
    async with async_sessionmaker(engine)() as session:
        await session.execute(update(Memory).values(created_at=datetime(2026, 1, 1, tzinfo=UTC)))
        await session.commit()

    walked: list[str] = []
    for offset in range(0, 7, 2):
        walked += await titles(client, headers, limit=2, offset=offset)

    assert sorted(walked) == sorted(names)
    assert len(walked) == len(set(walked)) == 7
    assert set(walked[:2]) == {"m0", "m1"}
    # The same walk again gives the same order.
    again: list[str] = []
    for offset in range(0, 7, 2):
        again += await titles(client, headers, limit=2, offset=offset)
    assert again == walked


async def test_filtering_by_a_repeated_type_returns_matching_memories_and_their_total(
    client: AsyncClient,
) -> None:
    headers = await sign_up(client, "asha@example.com")
    await save(client, headers, "plain note")
    await save(client, headers, "https://example.com/a")
    await save(client, headers, "https://maps.app.goo.gl/xyz")
    await save(client, headers, "second note")

    one = await client.get(MEMORIES_URL, params={"type": "link"}, headers=headers)
    two = await client.get(
        MEMORIES_URL, params=[("type", "link"), ("type", "map")], headers=headers
    )
    paged = await client.get(MEMORIES_URL, params=[("type", "text"), ("limit", 1)], headers=headers)

    assert [item["type"] for item in one.json()["items"]] == ["link"]
    assert one.json()["total"] == 1
    assert {item["type"] for item in two.json()["items"]} == {"link", "map"}
    assert two.json()["total"] == 2
    # total counts the filtered result, not just this page and not all memories.
    assert len(paged.json()["items"]) == 1
    assert paged.json()["total"] == 2


async def test_filtering_by_pinned_true_and_false(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    first = await save(client, headers, "first")
    await save(client, headers, "second")
    await save(client, headers, "https://example.com/third")
    await pin(client, headers, first["id"])

    only_pinned = await client.get(MEMORIES_URL, params={"pinned": "true"}, headers=headers)
    only_rest = await client.get(MEMORIES_URL, params={"pinned": "false"}, headers=headers)
    pinned_links = await client.get(
        MEMORIES_URL, params={"pinned": "true", "type": "link"}, headers=headers
    )

    assert [item["title"] for item in only_pinned.json()["items"]] == ["first"]
    assert only_pinned.json()["total"] == 1
    assert [item["title"] for item in only_rest.json()["items"]] == [
        "https://example.com/third",
        "second",
    ]
    assert only_rest.json()["total"] == 2
    # Both filters apply together (AND): the only pinned memory is not a link.
    assert pinned_links.json()["items"] == []
    assert pinned_links.json()["total"] == 0


async def test_an_unknown_type_is_rejected_with_422(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await client.get(MEMORIES_URL, params={"type": "video"}, headers=headers)

    assert response.status_code == 422


async def test_an_invalid_pinned_value_is_rejected_with_422(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await client.get(MEMORIES_URL, params={"pinned": "maybe"}, headers=headers)

    assert response.status_code == 422


async def test_the_eleventh_pin_is_refused_with_409_and_nothing_changes(
    client: AsyncClient,
) -> None:
    headers = await sign_up(client, "asha@example.com")
    memories = [await save(client, headers, f"m{index}") for index in range(11)]
    for memory in memories[:10]:
        assert (await pin(client, headers, memory["id"])).status_code == 200

    refused = await client.patch(
        f"{MEMORIES_URL}/{memories[10]['id']}",
        json={"title": "Renamed", "is_pinned": True},
        headers=headers,
    )

    assert refused.status_code == 409
    assert refused.json() == LIMIT_ERROR
    stored = await client.get(f"{MEMORIES_URL}/{memories[10]['id']}", headers=headers)
    # The refused request changed nothing, not even the title.
    assert (stored.json()["is_pinned"], stored.json()["title"]) == (False, "m10")
    pinned = await client.get(MEMORIES_URL, params={"pinned": "true"}, headers=headers)
    assert pinned.json()["total"] == 10


async def test_unpinning_one_makes_room_for_another(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    memories = [await save(client, headers, f"m{index}") for index in range(11)]
    for memory in memories[:10]:
        await pin(client, headers, memory["id"])

    await pin(client, headers, memories[0]["id"], False)
    response = await pin(client, headers, memories[10]["id"])

    assert response.status_code == 200
    assert response.json()["is_pinned"] is True


async def test_pinning_a_pinned_memory_at_the_limit_succeeds(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    memories = [await save(client, headers, f"m{index}") for index in range(10)]
    for memory in memories:
        await pin(client, headers, memory["id"])

    again = await pin(client, headers, memories[3]["id"])
    unpin_unpinned = await pin(client, headers, memories[3]["id"], False)
    unpin_again = await pin(client, headers, memories[3]["id"], False)

    assert again.status_code == 200
    assert again.json()["is_pinned"] is True
    assert unpin_unpinned.json()["is_pinned"] is False
    assert unpin_again.status_code == 200
    assert unpin_again.json()["is_pinned"] is False


async def test_other_users_pins_do_not_count_toward_my_limit(client: AsyncClient) -> None:
    asha = await sign_up(client, "asha@example.com")
    ravi = await sign_up(client, "ravi@example.com")
    for index in range(10):
        memory = await save(client, ravi, f"ravi {index}")
        await pin(client, ravi, memory["id"])
    mine = await save(client, asha, "mine")

    response = await pin(client, asha, mine["id"])

    assert response.status_code == 200
    assert response.json()["is_pinned"] is True
    # And Ravi's pins stay out of Asha's list.
    assert await titles(client, asha, pinned="true") == ["mine"]


async def test_another_users_memory_cannot_be_pinned(client: AsyncClient) -> None:
    asha = await sign_up(client, "asha@example.com")
    ravi = await sign_up(client, "ravi@example.com")
    created = await save(client, asha, "private")

    response = await pin(client, ravi, created["id"])

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "memory_not_found"
    stored = await client.get(f"{MEMORIES_URL}/{created['id']}", headers=asha)
    assert stored.json()["is_pinned"] is False


async def test_pinning_an_unknown_memory_returns_404(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await pin(client, headers, str(uuid.uuid4()))

    assert response.status_code == 404
