"""Tests for short-term and long-term memory persistence and sensitive data blocking."""

from app.memory.memory_manager import MemoryManager, is_sensitive_memory
from app.models.entities import Customer


def test_sensitive_memory_blocked():
    blocked, _ = is_sensitive_memory("aadhaar_number", "1234 5678 9012")
    assert blocked is True
    blocked_val, _ = is_sensitive_memory("notes", "My PAN is ABCDE1234F")
    assert blocked_val is True
    safe, _ = is_sensitive_memory("preferred_features", "No room rent limit")
    assert safe is False


def test_memory_crud_and_consent_opt_out(db_session):
    cust = Customer(full_name="Memory Test User", consent_to_store_memory=True, is_synthetic=True)
    db_session.add(cust)
    db_session.commit()
    db_session.refresh(cust)

    mgr = MemoryManager(db_session)
    item, err = mgr.upsert_memory_item(cust.id, "city_preference", "Pune", source="test")
    assert err is None and item is not None

    blocked_item, berr = mgr.upsert_memory_item(cust.id, "card_cvv", "445", source="test")
    assert blocked_item is None and berr is not None

    data = mgr.get_customer_memory(cust.id)
    assert any(m["key"] == "city_preference" for m in data["memory_items"])

    assert mgr.delete_memory_item(cust.id, item.id) is True

    cust.consent_to_store_memory = False
    db_session.commit()
    denied, derr = mgr.upsert_memory_item(cust.id, "hobby", "cycling", source="conversation")
    assert denied is None and "opted out" in derr.lower()
