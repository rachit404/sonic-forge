"""Studio profile API integration tests."""
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sonicforge.database import Base, get_session
from sonicforge.main import app
from sonicforge.models.studio_profile import StudioProfileModel


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_session():
        async with session_maker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_session] = override_get_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client:
        yield test_client
    app.dependency_overrides.pop(get_session, None)
    await engine.dispose()


@pytest.mark.asyncio
async def test_profile_can_be_saved_with_empty_display_name(client):
    response = await client.patch("/api/profile", json={
        "display_name": "",
        "pronouns": "",
        "role": "",
        "bio": "",
        "genres": [],
        "default_bpm": 120,
    })

    assert response.status_code == 200
    assert response.json()["display_name"] == ""
    assert response.json()["default_bpm"] == 120

    saved_profile = await client.get("/api/profile")
    assert saved_profile.status_code == 200
    assert saved_profile.json()["display_name"] == ""
