from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.main import create_app

pytestmark = pytest.mark.anyio

SIGNUP_URL = "/api/v1/auth/signup"
MEMORIES_URL = "/api/v1/memories"
DB_MAX = 2**63 - 1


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


@pytest.mark.parametrize("offset", [DB_MAX, DB_MAX + 1, 99999999999999999999, 10**400])
async def test_offset_at_or_beyond_the_database_maximum_returns_an_empty_page(
    client: AsyncClient, offset: int
) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await client.get(MEMORIES_URL, params={"offset": str(offset)}, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["offset"] == offset


@pytest.mark.parametrize("offset", [100, DB_MAX - 1])
async def test_offset_just_below_the_maximum_still_works(client: AsyncClient, offset: int) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await client.get(MEMORIES_URL, params={"offset": str(offset)}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": offset}


async def test_a_huge_offset_still_returns_the_users_total(client: AsyncClient) -> None:
    headers = await sign_up(client, "asha@example.com")
    for content in ["one", "two"]:
        await client.post(MEMORIES_URL, data={"text": content}, headers=headers)

    response = await client.get(
        MEMORIES_URL, params={"offset": "99999999999999999999"}, headers=headers
    )

    body = response.json()
    assert response.status_code == 200
    assert (body["items"], body["total"]) == ([], 2)


@pytest.mark.parametrize(
    "params",
    [{"limit": "99999999999999999999"}, {"limit": "abc"}, {"offset": "abc"}],
)
async def test_a_huge_limit_or_non_numeric_value_returns_422_json(
    client: AsyncClient, params: dict[str, str]
) -> None:
    headers = await sign_up(client, "asha@example.com")

    response = await client.get(MEMORIES_URL, params=params, headers=headers)

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/json")


async def test_a_huge_offset_without_a_token_still_returns_401_json(client: AsyncClient) -> None:
    response = await client.get(MEMORIES_URL, params={"offset": "99999999999999999999"})

    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")
