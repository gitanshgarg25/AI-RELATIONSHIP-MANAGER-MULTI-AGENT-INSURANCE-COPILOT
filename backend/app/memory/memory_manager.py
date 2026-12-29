"""Simple session conversation history and SQLite customer record helpers."""

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.entities import Conversation, Customer, MemoryItem, Message

_BLOCKED_KEYS = {"password", "otp", "cvv", "pin", "card_number", "aadhaar", "aadhar", "pan"}
_SENSITIVE_RE = re.compile(
    r"(\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b|\b[A-Z]{5}\d{4}[A-Z]\b|\b(?:\d[ -]*?){13,16}\b)"
)


def is_sensitive_entry(key: str, value: str) -> tuple[bool, str]:
    """Prevent storing passwords, IDs, or payment card numbers in SQLite notes."""
    k = key.lower().strip()
    if any(b in k for b in _BLOCKED_KEYS):
        return True, f"Cannot store sensitive key '{key}'."
    if _SENSITIVE_RE.search(value):
        return True, "Cannot store sensitive ID or card number patterns."
    return False, ""


class MemoryManager:
    """Reads/writes session chat history and basic SQLite customer notes."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_recent_messages(self, conversation_id: str, limit: int = 10) -> List[Dict[str, str]]:
        rows = (
            self.db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
            .all()
        )
        rows.reverse()
        return [{"role": m.role, "content": m.content} for m in rows]

    def get_session_context(self, conversation_id: str) -> Dict[str, Any]:
        convo = self.db.query(Conversation).filter(Conversation.id == conversation_id).first()
        return dict(convo.extracted_context or {}) if convo else {}

    def save_session_context(self, conversation_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        convo = self.db.query(Conversation).filter(Conversation.id == conversation_id).first()
        if not convo:
            return updates
        merged = dict(convo.extracted_context or {})
        for k, v in updates.items():
            if v is not None and v != "" and v != []:
                merged[k] = v
        convo.extracted_context = merged
        convo.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return merged

    def get_customer_summary(self, customer_id: str) -> Dict[str, Any]:
        cust = self.db.query(Customer).filter(Customer.id == customer_id).first()
        if not cust:
            return {}
        return {
            "customer_id": cust.id,
            "full_name": cust.full_name,
            "age": cust.age,
            "city": cust.city,
            "preferred_category": cust.preferred_category,
            "annual_budget_inr": cust.annual_budget_inr,
            "desired_coverage_inr": cust.desired_coverage_inr,
            "family_size": cust.family_size,
            "notes": cust.notes,
        }

    def upsert_note(
        self,
        customer_id: str,
        memory_key: str,
        memory_value: str,
        category: str = "preference",
        source: str = "rm_manual",
        customer_approved: bool = True,
    ) -> tuple[Optional[MemoryItem], Optional[str]]:
        cust = self.db.query(Customer).filter(Customer.id == customer_id).first()
        if not cust:
            return None, f"Customer '{customer_id}' not found."
        blocked, reason = is_sensitive_entry(memory_key, memory_value)
        if blocked:
            return None, reason

        existing = (
            self.db.query(MemoryItem)
            .filter(MemoryItem.customer_id == customer_id, MemoryItem.memory_key == memory_key)
            .first()
        )
        if existing:
            existing.memory_value = memory_value
            existing.category = category
            existing.source = source
            existing.customer_approved = customer_approved
            existing.updated_at = datetime.now(timezone.utc)
            item = existing
        else:
            item = MemoryItem(
                customer_id=customer_id,
                memory_key=memory_key,
                memory_value=memory_value,
                category=category,
                source=source,
                customer_approved=customer_approved,
            )
            self.db.add(item)
        self.db.commit()
        db_item = item
        self.db.refresh(db_item)
        return db_item, None

    def delete_note(self, customer_id: str, memory_id: str) -> bool:
        item = (
            self.db.query(MemoryItem)
            .filter(MemoryItem.id == memory_id, MemoryItem.customer_id == customer_id)
            .first()
        )
        if not item:
            return False
        self.db.delete(item)
        self.db.commit()
        return True
