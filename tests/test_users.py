from tests.conftest import authenticate
from tests.test_auth import SIGNUP, signup_and_verify

ADMIN = {"email": "admin@example.com", "password": "AdminPassw0rd!"}


async def user_context(client, sender) -> tuple[dict, dict]:
    user = await signup_and_verify(client, sender)
    headers = await authenticate(client, SIGNUP["email"], SIGNUP["password"])
    return user, headers


async def test_me_returns_own_profile(client, sender):
    user, headers = await user_context(client, sender)

    response = await client.get("/api/v1/me", headers=headers)

    assert response.status_code == 200
    assert response.json()["id"] == user["id"]


async def test_me_requires_authentication(client):
    response = await client.get("/api/v1/me")

    assert response.status_code == 401


async def test_regular_user_cannot_list_users(client, sender):
    _, headers = await user_context(client, sender)

    response = await client.get("/api/v1/users", headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


async def test_user_can_update_own_profile(client, sender):
    user, headers = await user_context(client, sender)

    response = await client.patch(
        f"/api/v1/users/{user['id']}", json={"first_name": "Renamed"}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["first_name"] == "Renamed"
    # The field that was not sent must survive the partial update.
    assert response.json()["last_name"] == user["last_name"]


async def test_user_cannot_promote_themselves(client, sender):
    user, headers = await user_context(client, sender)

    response = await client.patch(
        f"/api/v1/users/{user['id']}", json={"role": "admin"}, headers=headers
    )

    assert response.status_code == 403

    after = await client.get("/api/v1/me", headers=headers)
    assert after.json()["role"] == "user"


async def test_user_cannot_edit_someone_else(client, sender, admin):
    _, headers = await user_context(client, sender)

    response = await client.patch(
        f"/api/v1/users/{admin.id}", json={"first_name": "Hacked"}, headers=headers
    )

    assert response.status_code == 403


async def test_admin_can_list_users(client, sender, admin):
    await user_context(client, sender)
    headers = await authenticate(client, **ADMIN)

    response = await client.get("/api/v1/users", headers=headers)

    assert response.status_code == 200
    assert response.json()["total"] == 2


async def test_admin_cannot_delete_themselves(client, admin):
    headers = await authenticate(client, **ADMIN)

    response = await client.delete(f"/api/v1/users/{admin.id}", headers=headers)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "cannot_delete_self"


async def test_deleted_user_disappears_and_cannot_log_in(client, sender, admin):
    user, _ = await user_context(client, sender)
    headers = await authenticate(client, **ADMIN)

    deleted = await client.delete(f"/api/v1/users/{user['id']}", headers=headers)
    assert deleted.status_code == 204

    listing = await client.get("/api/v1/users", headers=headers)
    assert listing.json()["total"] == 1

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": SIGNUP["email"], "password": SIGNUP["password"]},
    )
    assert login.status_code == 401