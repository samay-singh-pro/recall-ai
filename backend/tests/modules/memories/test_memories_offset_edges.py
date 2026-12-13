from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.main import create_app

pytestmark = pytest.mark.anyio

SIGNUP_URL = "/api/v1/auth/signup"
MEMORIES_URL = "/api/v1/memories"
HUGE_NUMBER = 99999999999999999999


@pytest.fixture
async def client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """An HTTP client talking to the app, backed by the throwaway database from `engine`."""
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def sign_up_and_save_three(client: AsyncClient) -> dict[str, str]:
    """Create an account with three memories and return its login header."""
    response = await client.post(
        SIGNUP_URL, json={"name": "Asha", "email": "asha@example.com", "password": "correct horse"}
    )
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    for text in ["one", "two", "three"]:
        await client.post(MEMORIES_URL, data={"text": text}, headers=headers)
    return headers


async def test_offset_past_the_end_returns_an_empty_page(client: AsyncClient) -> None:
    headers = await sign_up_and_save_three(client)

    response = await client.get(MEMORIES_URL, params={"offset": 100}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 3, "limit": 20, "offset": 100}


@pytest.mark.parametrize("offset", [2**63 - 1, 2**63, HUGE_NUMBER])
async def test_offset_at_and_above_the_database_maximum_returns_an_empty_page(
    client: AsyncClient, offset: int
) -> None:
    headers = await sign_up_and_save_three(client)

    response = await client.get(MEMORIES_URL, params={"offset": offset}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 3, "limit": 20, "offset": offset}


async def test_offset_just_below_the_maximum_still_works(client: AsyncClient) -> None:
    headers = await sign_up_and_save_three(client)

    response = await client.get(MEMORIES_URL, params={"offset": 2**63 - 2}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 3, "limit": 20, "offset": 2**63 - 2}


@pytest.mark.parametrize(
    "params",
    [
        {"offset": -1},
        {"offset": "abc"},
        {"offset": "1.5"},
        {"limit": 0},
        {"limit": 101},
        {"limit": HUGE_NUMBER},
    ],
)
async def test_bad_offset_and_limit_values_still_return_422(
    client: AsyncClient, params: dict[str, int | str]
) -> None:
    headers = await sign_up_and_save_three(client)

    response = await client.get(MEMORIES_URL, params=params, headers=headers)

    assert response.status_code == 422
