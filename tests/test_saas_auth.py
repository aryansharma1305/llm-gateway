async def test_signup_login_and_me_flow(client):
    signup = await client.post(
        "/auth/signup",
        json={
            "email": "founder@example.com",
            "password": "strong-password",
            "name": "Founder",
            "organization_name": "Founder AI",
        },
    )

    assert signup.status_code == 201
    signup_body = signup.json()
    assert signup_body["token_type"] == "bearer"
    assert signup_body["user"]["email"] == "founder@example.com"
    assert signup_body["organizations"][0]["role"] == "owner"

    login = await client.post(
        "/auth/login",
        json={"email": "founder@example.com", "password": "strong-password"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "founder@example.com"


async def test_signup_rejects_duplicate_email(client):
    payload = {
        "email": "duplicate@example.com",
        "password": "strong-password",
        "name": "Duplicate",
        "organization_name": "Duplicate Org",
    }

    first = await client.post("/auth/signup", json=payload)
    second = await client.post("/auth/signup", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


async def test_invite_acceptance_and_member_listing(client):
    owner_signup = await client.post(
        "/auth/signup",
        json={
            "email": "owner-invites@example.com",
            "password": "strong-password",
            "name": "Owner",
            "organization_name": "Invite Org",
        },
    )
    owner_body = owner_signup.json()
    owner_token = owner_body["access_token"]
    organization_id = owner_body["organizations"][0]["id"]

    invite = await client.post(
        f"/orgs/{organization_id}/invites",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "developer@example.com", "role": "developer"},
    )

    assert invite.status_code == 201
    invite_token = invite.json()["invite_token"]
    assert invite_token.startswith("inv_")

    accepted = await client.post(
        "/auth/accept-invite",
        json={
            "invite_token": invite_token,
            "name": "Developer",
            "password": "developer-password",
        },
    )

    assert accepted.status_code == 200
    accepted_body = accepted.json()
    assert accepted_body["user"]["email"] == "developer@example.com"
    assert accepted_body["organizations"][0]["id"] == organization_id
    assert accepted_body["organizations"][0]["role"] == "developer"

    members = await client.get(
        f"/orgs/{organization_id}/members",
        headers={"Authorization": f"Bearer {owner_token}"},
    )

    assert members.status_code == 200
    assert {member["email"] for member in members.json()["data"]} == {
        "owner-invites@example.com",
        "developer@example.com",
    }


async def test_viewer_cannot_create_invites(client):
    owner_signup = await client.post(
        "/auth/signup",
        json={
            "email": "owner-viewer@example.com",
            "password": "strong-password",
            "name": "Owner",
            "organization_name": "Viewer Org",
        },
    )
    owner_body = owner_signup.json()
    owner_token = owner_body["access_token"]
    organization_id = owner_body["organizations"][0]["id"]

    invite = await client.post(
        f"/orgs/{organization_id}/invites",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    invite_token = invite.json()["invite_token"]
    viewer_accept = await client.post(
        "/auth/accept-invite",
        json={
            "invite_token": invite_token,
            "name": "Viewer",
            "password": "viewer-password",
        },
    )
    viewer_token = viewer_accept.json()["access_token"]

    blocked = await client.post(
        f"/orgs/{organization_id}/invites",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"email": "another@example.com", "role": "developer"},
    )

    assert blocked.status_code == 403
