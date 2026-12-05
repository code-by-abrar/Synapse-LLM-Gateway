import pytest
from fastapi import status
from sqlalchemy import text
from app.db.session_pg import AsyncSessionLocal

pytestmark = pytest.mark.asyncio

async def test_register_user_success(async_client):
    """
    Test successful user registration and API key generation.
    """
    payload = {
        "email": "testuser@example.com",
        "password": "strongpassword123"
    }
    response = await async_client.post("/api/auth/register", json=payload)
    
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert "user" in data
    assert "api_key" in data
    assert data["user"]["email"] == "testuser@example.com"
    assert data["user"]["is_active"] is True
    assert data["api_key"].startswith("sk_gtwy_")

    # Verify user exists in DB
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT id, email, is_active FROM users WHERE email = :email"),
            {"email": "testuser@example.com"}
        )
        user = result.fetchone()
        assert user is not None
        assert user[1] == "testuser@example.com"
        assert user[2] is True

async def test_register_user_duplicate_email(async_client):
    """
    Test that registering a duplicate email returns 400 Bad Request.
    """
    payload = {
        "email": "duplicate@example.com",
        "password": "password123"
    }
    
    # First registration
    response1 = await async_client.post("/api/auth/register", json=payload)
    assert response1.status_code == status.HTTP_201_CREATED

    # Second registration with same email
    response2 = await async_client.post("/api/auth/register", json=payload)
    assert response2.status_code == status.HTTP_400_BAD_REQUEST
    assert response2.json()["detail"] == "A user with this email already exists."

async def test_generate_new_key_success(async_client):
    """
    Test that an authenticated user can generate a new API key.
    """
    # 1. Register user
    reg_payload = {
        "email": "keyowner@example.com",
        "password": "validpassword"
    }
    await async_client.post("/api/auth/register", json=reg_payload)

    # 2. Request new key
    key_payload = {
        "email": "keyowner@example.com",
        "password": "validpassword",
        "rate_limit": 100
    }
    response = await async_client.post("/api/auth/key", json=key_payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert "api_key" in data
    assert data["api_key"].startswith("sk_gtwy_")
    assert data["rate_limit"] == 100

async def test_generate_new_key_invalid_credentials(async_client):
    """
    Test that invalid credentials block API key generation.
    """
    # Register user
    reg_payload = {
        "email": "authfail@example.com",
        "password": "validpassword"
    }
    await async_client.post("/api/auth/register", json=reg_payload)

    # Request new key with bad password
    bad_payload = {
        "email": "authfail@example.com",
        "password": "wrongpassword"
    }
    response = await async_client.post("/api/auth/key", json=bad_payload)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid email or password"

    # Request new key with non-existent email
    bad_payload_email = {
        "email": "notfound@example.com",
        "password": "validpassword"
    }
    response = await async_client.post("/api/auth/key", json=bad_payload_email)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
