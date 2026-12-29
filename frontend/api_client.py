"""HTTP client connecting the Streamlit UI to the FastAPI backend."""

import os
from typing import Any, Dict, List, Optional

import httpx


class BackendClient:
    """Thin, error-aware REST client for the copilot backend."""

    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None) -> None:
        self.base_url = (base_url or os.getenv("BACKEND_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("APP_API_KEY", "")
        self.role = os.getenv("DEMO_DEFAULT_ROLE", "rm")

    def _headers(self) -> Dict[str, str]:
        headers = {"X-User-Role": self.role}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    def _request(self, method: str, path: str, timeout: float = 60.0, **kwargs) -> Any:
        url = f"{self.base_url}{path}"
        with httpx.Client(timeout=timeout) as client:
            resp = client.request(method, url, headers=self._headers(), **kwargs)
        if resp.status_code == 204:
            return None
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            raise RuntimeError(f"API error ({resp.status_code}): {detail}")
        return resp.json()

    def health(self) -> Dict[str, Any]:
        return self._request("GET", "/health", timeout=5.0)

    def get_dashboard(self) -> Dict[str, Any]:
        return self._request("GET", "/api/dashboard/summary")

    # Chat
    def send_chat(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        customer_id: Optional[str] = None,
        channel_mode: str = "rm_copilot",
        save_memory_consent: bool = True,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/chat",
            json={
                "message": message,
                "conversation_id": conversation_id,
                "customer_id": customer_id,
                "channel_mode": channel_mode,
                "save_memory_consent": save_memory_consent,
            },
            timeout=90.0,
        )

    def list_conversations(self, customer_id: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"customer_id": customer_id} if customer_id else None
        return self._request("GET", "/api/chat/conversations", params=params)

    def get_conversation(self, conversation_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/chat/conversations/{conversation_id}")

    # Customers & Memory
    def list_customers(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/customers")

    def create_customer(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/customers", json=payload)

    def update_customer(self, customer_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("PUT", f"/api/customers/{customer_id}", json=payload)

    def add_memory(self, customer_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", f"/api/customers/{customer_id}/memory", json=payload)

    def update_memory(self, customer_id: str, memory_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("PUT", f"/api/customers/{customer_id}/memory/{memory_id}", json=payload)

    def delete_memory(self, customer_id: str, memory_id: str) -> None:
        self._request("DELETE", f"/api/customers/{customer_id}/memory/{memory_id}")

    # Products
    def list_products(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"category": category} if category and category != "all" else None
        return self._request("GET", "/api/products", params=params)

    def compare_products(self, product_ids: List[str]) -> Dict[str, Any]:
        return self._request("POST", "/api/products/compare", json={"product_ids": product_ids})

    def estimate_premium(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/products/estimate-premium", json=payload)

    # Documents
    def list_documents(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/documents")

    def upload_document(
        self, filename: str, content_bytes: bytes, title: str, category: str
    ) -> Dict[str, Any]:
        files = {"file": (filename, content_bytes)}
        data = {"title": title, "category": category, "is_synthetic": "false"}
        return self._request("POST", "/api/documents/upload", files=files, data=data, timeout=90.0)

    def search_documents(
        self, query: str, top_k: int = 4, category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        payload: Dict[str, Any] = {"query": query, "top_k": top_k}
        if category and category != "all":
            payload["category"] = category
        return self._request("POST", "/api/documents/search", json=payload)

    def delete_document(self, doc_id: str) -> None:
        self._request("DELETE", f"/api/documents/{doc_id}")

    # Approvals
    def list_approvals(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"status_filter": status_filter} if status_filter and status_filter != "all" else None
        return self._request("GET", "/api/approvals", params=params)

    def list_drafts(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/approvals/drafts")

    def act_on_approval(
        self,
        approval_id: str,
        action: str,
        reviewed_by: str,
        reviewer_comments: str = "",
        edited_content: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "action": action,
            "reviewed_by": reviewed_by,
            "reviewer_comments": reviewer_comments,
        }
        if edited_content is not None:
            payload["edited_content"] = edited_content
        return self._request("POST", f"/api/approvals/{approval_id}/action", json=payload)

    # Evaluation
    def run_evaluation(self) -> Dict[str, Any]:
        return self._request("POST", "/api/evaluation/run", timeout=180.0)

    def list_evaluation_runs(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/evaluation/runs")
