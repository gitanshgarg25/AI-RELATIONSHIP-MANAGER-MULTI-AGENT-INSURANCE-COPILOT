"""Tests for simplified session history and SQLite customer notes."""

from app.memory.memory_manager import MemoryManager, is_sensitive_entry
from app.models.entities import Customer


def test_sensitive_entry_blocked():
    blocked, _ = is_sensitive_entry("aadhaar_number", "1234 5678 9012")
    assert blocked is True
    blocked_val, _ = is_sensitive_entry("notes", "My PAN is ABCDE1234F")
    assert blocked_val is True
    safe, _ = is_sensitive_entry("preferred_features", "No room rent limit")
    assert safe is False


def test_customer_notes_crud(db_session):
    cust = Customer(full_name="Memory Test User", is_synthetic=True)
    db_session.add(cust)
    db_session.commit()
    db_session.refresh(cust)

    mgr = MemoryManager(db_session)
    item, err = mgr.upsert_note(cust.id, "city_preference", "Pune")
    assert err is None and item is not None

    blocked, berr = mgr.upsert_note(cust.id, "card_cvv", "445")
    assert blocked is None and berr is not None

    assert mgr.get_customer_summary(cust.id)["full_name"] == "Memory Test User"
    assert mgr.delete_note(cust.id, item.id) is True
