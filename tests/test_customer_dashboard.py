async def _signup(client, email: str, org_name: str):
    response = await client.post(
        "/auth/signup",
        json={
            "email": email,
            "password": "strong-password",
            "name": email.split("@")[0],
            "organization_name": org_name,
        },
    )
    assert response.status_code == 201
    return response.json()


async def test_customer_dashboard_page_loads(client):
    response = await client.get("/dashboard/")

    assert response.status_code == 307
    assert response.headers["location"] == "http://127.0.0.1:3000"


async def test_org_dashboard_summary_requires_user_auth(client):
    signup = await _signup(client, "summary-owner@example.com", "Summary Org")
    organization_id = signup["organizations"][0]["id"]
    client.cookies.clear()

    response = await client.get(f"/orgs/{organization_id}/dashboard-summary")

    assert response.status_code == 401


async def test_org_dashboard_summary_returns_usage_keys_and_providers(client):
    signup = await _signup(client, "dashboard-owner@example.com", "Dashboard Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    response = await client.get(
        f"/orgs/{organization_id}/dashboard-summary",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["organization"]["id"] == organization_id
    assert "totals" in body
    assert "by_day" in body
    assert "api_keys" in body
    assert "providers" in body


async def test_org_dashboard_summary_denies_cross_org_access(client):
    first = await _signup(client, "first-org@example.com", "First Org")
    second = await _signup(client, "second-org@example.com", "Second Org")

    response = await client.get(
        f"/orgs/{second['organizations'][0]['id']}/dashboard-summary",
        headers={"Authorization": f"Bearer {first['access_token']}"},
    )

    assert response.status_code == 404
