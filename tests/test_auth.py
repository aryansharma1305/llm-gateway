async def test_models_requires_api_key(client):
    response = await client.get("/v1/models")

    assert response.status_code == 401


async def test_models_rejects_unknown_api_key(client):
    response = await client.get("/v1/models", headers={"Authorization": "Bearer nope"})

    assert response.status_code == 401


async def test_models_accepts_valid_api_key(client):
    response = await client.get("/v1/models", headers={"Authorization": "Bearer test-key"})

    assert response.status_code == 200
    assert any(model["id"] == "fake-fast" for model in response.json()["data"])
