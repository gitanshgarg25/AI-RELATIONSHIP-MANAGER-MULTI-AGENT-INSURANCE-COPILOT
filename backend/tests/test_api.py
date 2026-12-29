"""FastAPI REST endpoint integration tests."""

from fastapi.testclient import TestClient

from app.database.session import get_db
from app.main import app


def test_api_core_endpoints(db_session, vector_store, monkeypatch):
    def _override_db():
        yield db_session

    monkeypatch.setattr("app.api.routes_dashboard.get_vector_store", lambda: vector_store)
    monkeypatch.setattr("app.api.routes_documents.get_vector_store", lambda: vector_store)
    monkeypatch.setattr("app.tools.insurance_tools.get_vector_store", lambda: vector_store)

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)

        assert client.get("/health").status_code == 200
        assert client.get("/health").json()["version"] == client.get("/openapi.json").json()["info"]["version"]
        assert client.get("/openapi.json").status_code == 200

        dash = client.get("/api/dashboard/summary")
        assert dash.status_code == 200
        assert dash.json()["total_products"] >= 7

        products = client.get("/api/products")
        assert products.status_code == 200

        cmp_resp = client.post(
            "/api/products/compare",
            json={"product_ids": ["health_shield_plus", "health_care_essential"]},
        )
        assert cmp_resp.status_code == 200
        assert len(cmp_resp.json()["comparison_table"]) > 0

        search = client.post(
            "/api/documents/search",
            json={"query": "room rent limit", "top_k": 2},
        )
        assert search.status_code == 200
        assert len(search.json()) >= 1

        chat = client.post(
            "/api/chat",
            json={"message": "What is the suicide clause in Pure Protect term plan?", "customer_id": "cust_rohan_verma"},
        )
        assert chat.status_code == 200
        data = chat.json()
        assert data["mode"] == "demonstration"
        assert len(data["citations"]) >= 1

        # Reject invalid upload extension
        bad_up = client.post(
            "/api/documents/upload",
            files={"file": ("malware.exe", b"bad")},
            data={"category": "general"},
        )
        assert bad_up.status_code == 400
    finally:
        app.dependency_overrides.clear()
