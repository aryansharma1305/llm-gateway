async def test_admin_dashboard_page_loads(client):
    response = await client.get("/admin/")

    assert response.status_code == 200
    assert "LLM Gateway Admin" in response.text
    assert "/admin/usage" in response.text


async def test_customer_dashboard_page_loads_from_dashboard_route(client):
    response = await client.get("/dashboard/")

    assert response.status_code == 307


async def test_metrics_endpoint_returns_prometheus_text(client):
    response = await client.get("/metrics")

    assert response.status_code == 200
    assert "llm_gateway_requests_total" in response.text
    assert response.headers["content-type"].startswith("text/plain")
