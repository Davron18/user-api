SIGNUP = {"email": "user@example.com", "password": "Passw0rd!", "first_name": "Ivan"}


async def signup_and_verify(client, sender, **overrides) -> dict:
    payload = SIGNUP | overrides
    response = await client.post("/api/v1/auth/signup", json=payload)
    assert response.status_code == 201
    await client.post(
        "/api/v1/auth/verify",
        json={"email": payload["email"], "code": sender.last_code},
    )
    return response.json()


async def test_signup_creates_unverified_user(client, sender):
    response = await client.post("/api/v1/auth/signup", json=SIGNUP)

    assert response.status_code == 201
    body = response.json()
    assert body["is_verified"] is False
    assert body["role"] == "user"
    assert "password" not in body and "hashed_password" not in body
    assert len(sender.messages) == 1


async def test_signup_rejects_duplicate_email(client):
    await client.post("/api/v1/auth/signup", json=SIGNUP)
    response = await client.post("/api/v1/auth/signup", json=SIGNUP)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_already_exists"


async def test_signup_normalises_email_case(client):
    await client.post("/api/v1/auth/signup", json=SIGNUP)
    response = await client.post(
        "/api/v1/auth/signup", json=SIGNUP | {"email": "USER@EXAMPLE.COM"}
    )

    assert response.status_code == 409


async def test_login_is_refused_before_verification(client):
    await client.post("/api/v1/auth/signup", json=SIGNUP)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": SIGNUP["email"], "password": SIGNUP["password"]},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "email_not_verified"


async def test_wrong_verification_code_is_rejected(client):
    await client.post("/api/v1/auth/signup", json=SIGNUP)
    response = await client.post(
        "/api/v1/auth/verify", json={"email": SIGNUP["email"], "code": "000000"}
    )

    assert response.status_code == 400


async def test_full_signup_to_login_cycle(client, sender):
    await signup_and_verify(client, sender)

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": SIGNUP["email"], "password": SIGNUP["password"]},
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"


async def test_refresh_token_reuse_revokes_the_family(client, sender):
    await signup_and_verify(client, sender)
    tokens = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": SIGNUP["email"], "password": SIGNUP["password"]},
        )
    ).json()

    rotated = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert rotated.status_code == 200

    reused = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reused.status_code == 401

    after = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": rotated.json()["refresh_token"]},
    )
    assert after.status_code == 401