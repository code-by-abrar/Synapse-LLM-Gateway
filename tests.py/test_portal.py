import pytest
from fastapi import status
from sqlalchemy import text
from app.db.session_pg import AsyncSessionLocal
import jwt
from app.core.config import settings

pytestmark = pytest.mark.asyncio

async def test_portal_register_success(async_client):
    """
    Test successful portal user registration.
    """
    payload = {
        "email": "portaluser@example.com",
        "password": "portalpassword123"
    }
    response = await async_client.post("/api/portal/register", json=payload)
    
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "token" in data
    assert "email" in data
    assert data["email"] == "portaluser@example.com"
    
    # Decode token to verify user_id
    decoded = jwt.decode(data["token"], settings.SECRET_KEY, algorithms=["HS256"])
    assert "sub" in decoded

async def test_portal_register_duplicate(async_client):
    """
    Test that duplicate registration fails.
    """
    payload = {
        "email": "portaldup@example.com",
        "password": "portalpassword123"
    }
    # First time succeeds
    r1 = await async_client.post("/api/portal/register", json=payload)
    assert r1.status_code == status.HTTP_200_OK
    
    # Second time fails
    r2 = await async_client.post("/api/portal/register", json=payload)
    assert r2.status_code == status.HTTP_400_BAD_REQUEST
    assert r2.json()["detail"] == "A user with this email already exists."

async def test_portal_login_success(async_client):
    """
    Test successful login after registration.
    """
    email = "portallogin@example.com"
    password = "secretpassword"
    
    # Register
    reg_payload = {"email": email, "password": password}
    await async_client.post("/api/portal/register", json=reg_payload)
    
    # Login
    login_payload = {"email": email, "password": password}
    response = await async_client.post("/api/portal/login", json=login_payload)
    
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "token" in data
    assert data["email"] == email

async def test_portal_login_invalid_credentials(async_client):
    """
    Test login with incorrect credentials.
    """
    email = "portalinvalid@example.com"
    password = "secretpassword"
    
    # Register
    reg_payload = {"email": email, "password": password}
    await async_client.post("/api/portal/register", json=reg_payload)
    
    # Login wrong password
    response1 = await async_client.post("/api/portal/login", json={"email": email, "password": "wrongpassword"})
    assert response1.status_code == status.HTTP_401_UNAUTHORIZED
    
    # Login wrong email
    response2 = await async_client.post("/api/portal/login", json={"email": "wrongemail@example.com", "password": password})
    assert response2.status_code == status.HTTP_401_UNAUTHORIZED

async def test_portal_keys_endpoints(async_client):
    """
    Test retrieving, creating, and toggling API keys via portal endpoints.
    """
    # 1. Register & get token
    payload = {
        "email": "keyuser@example.com",
        "password": "portalpassword123"
    }
    reg_res = await async_client.post("/api/portal/register", json=payload)
    token = reg_res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    # 2. Get keys (should be empty initially)
    keys_res = await async_client.get("/api/portal/keys", headers=headers)
    assert keys_res.status_code == status.HTTP_200_OK
    assert len(keys_res.json()) == 0
    
    # 3. Create a key
    create_res = await async_client.post("/api/portal/keys", json={"rate_limit": 60}, headers=headers)
    assert create_res.status_code == status.HTTP_200_OK
    assert "api_key" in create_res.json()
    assert create_res.json()["api_key"].startswith("sk_gtwy_")
    
    # 4. Get keys again (should contain 1 key)
    keys_res2 = await async_client.get("/api/portal/keys", headers=headers)
    assert keys_res2.status_code == status.HTTP_200_OK
    keys_list = keys_res2.json()
    assert len(keys_list) == 1
    # Portal keys are created with a fixed rate limit of 50 regardless of the requested value
    assert keys_list[0]["rate_limit"] == 50
    assert keys_list[0]["is_active"] is True
    key_id = keys_list[0]["id"]
    
    # 5. Toggle key active status
    toggle_res = await async_client.post(f"/api/portal/keys/{key_id}/toggle", headers=headers)
    assert toggle_res.status_code == status.HTTP_200_OK
    assert toggle_res.json()["is_active"] is False
    
    # Verify toggled status
    keys_res3 = await async_client.get("/api/portal/keys", headers=headers)
    assert keys_res3.json()[0]["is_active"] is False

async def test_portal_analytics_and_logs(async_client):
    """
    Test analytics and logs endpoints (including fallbacks).
    """
    payload = {
        "email": "analyticsuser@example.com",
        "password": "portalpassword123"
    }
    reg_res = await async_client.post("/api/portal/register", json=payload)
    token = reg_res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    # Test analytics
    analytics_res = await async_client.get("/api/portal/analytics", headers=headers)
    assert analytics_res.status_code == status.HTTP_200_OK
    analytics_data = analytics_res.json()
    assert "total_requests" in analytics_data
    assert "avg_latency" in analytics_data
    assert "cache_hit_rate" in analytics_data
    
    # Test logs
    logs_res = await async_client.get("/api/portal/logs", headers=headers)
    assert logs_res.status_code == status.HTTP_200_OK
    logs_data = logs_res.json()
    # A brand-new user has no traffic yet, so logs are an empty list (no mock data)
    assert logs_data == []
    assert analytics_data["total_requests"] == 0

async def test_portal_unauthorized_requests(async_client):
    """
    Test that requests without authentication fail.
    """
    # Keys
    r1 = await async_client.get("/api/portal/keys")
    assert r1.status_code == status.HTTP_401_UNAUTHORIZED
    
    r2 = await async_client.post("/api/portal/keys", json={"rate_limit": 50})
    assert r2.status_code == status.HTTP_401_UNAUTHORIZED
    
    # Analytics
    r3 = await async_client.get("/api/portal/analytics")
    assert r3.status_code == status.HTTP_401_UNAUTHORIZED
    
    # Logs
    r4 = await async_client.get("/api/portal/logs")
    assert r4.status_code == status.HTTP_401_UNAUTHORIZED
