"""Short-term conversational memory and long-term DB-persisted customer memory."""

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.entities import AuditLog, Conversation, Customer, MemoryItem, Message

# Keys or patterns that must never be stored in long-term memory
_BLOCKED_MEMORY_KEYS = {
    "password", "otp", "cvv", "pin", "card_number", "credit_card",
    "debit_card", "aadhaar", "aadhar", "pan", "ssn", "bank_account", "secret",
}

_SENSITIVE_VALUE_PATTERNS = [
    re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),  # 12-digit ID (Aadhaar-like)
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),           # PAN-like
    re.compile(r"\b(?:\d[ -]*?){13,16}\b"),          # Payment card number
    re.compile(r"(?i)\b(cvv|otp|password|pin)\s*(is|:|=)?\s*\d{3,8}\b"),
]


def is_sensitive_memory(key: str, value: str) -> tuple[bool, str]:
    """Check whether a memory entry contains sensitive data that should not be persisted."""
    key_norm = key.lower().strip()
    for blocked in _BLOCKED_MEMORY_KEYS:
        if blocked in key_norm:
            return True, f"Blocked sensitive memory key '{key}'."
    for pat in _SENSITIVE_VALUE_PATTERNS:
        if pat.search(value):
            return True, "Detected sensitive identifier/credential pattern in value."
    return False, ""


class MemoryManager:
    """Coordinates short-term session history and long-term customer memory."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # --- Short-term conversational memory ---
    def get_recent_messages(self, conversation_id: str, limit: int = 12) -> List[Dict[str, str]]:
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
        if not convo:
            return {}
        return dict(convo.extracted_context or {})

    def merge_session_context(self, conversation_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        convo = self.db.query(Conversation).filter(Conversation.id == conversation_id).first()
        if not convo:
            return updates
        merged = dict(convo.extracted_context or {})
        for k, v in updates.items():
            if v is not None and v != "" and v != []:
                if isinstance(v, list) and isinstance(merged.get(k), list):
                    combined = list(dict.fromkeys([*merged[k], *v]))
                    merged[k] = combined
                else:
                    merged[k] = v
        convo.extracted_context = merged
        convo.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return merged

    # --- Long-term customer memory ---
    def get_customer_memory(self, customer_id: str) -> Dict[str, Any]:
        customer = self.db.query(Customer).filter(Customer.id == customer_id).first()
        if not customer:
            return {}
        items = (
            self.db.query(MemoryItem)
            .filter(MemoryItem.customer_id == customer_id, MemoryItem.customer_approved.is_(True))
            .order_by(MemoryItem.updated_at.desc())
            .all()
        )
        return {
            "customer_id": customer.id,
            "full_name": customer.full_name,
            "age": customer.age,
            "city": customer.city,
            "preferred_category": customer.preferred_category,
            "annual_budget_inr": customer.annual_budget_inr,
            "desired_coverage_inr": customer.desired_coverage_inr,
            "existing_policies": list(customer.existing_policies or []),
            "family_size": customer.family_size,
            "consent_to_store_memory": customer.consent_to_store_memory,
            "memory_items": [
                {
                    "id": item.id,
                    "key": item.memory_key,
                    "value": item.memory_value,
                    "category": item.category,
                    "source": item.source,
                    "updated_at": item.updated_at.isoformat() if item.updated_at else None,
                }
                for item in items
            ],
        }

    def upsert_memory_item(
        self,
        customer_id: str,
        memory_key: str,
        memory_value: str,
        category: str = "preference",
        source: str = "conversation",
        customer_approved: bool = True,
        actor: str = "copilot",
    ) -> tuple[Optional[MemoryItem], Optional[str]]:
        customer = self.db.query(Customer).filter(Customer.id == customer_id).first()
        if not customer:
            return None, f"Customer '{customer_id}' not found."
        if not customer.consent_to_store_memory and source == "conversation":
            return None, "Customer has opted out of automatic memory storage."

        blocked, reason = is_sensitive_memory(memory_key, memory_value)
        if blocked:
            self.db.add(
                AuditLog(
                    actor=actor,
                    action="memory_write_blocked_sensitive",
                    entity_type="customer",
                    entity_id=customer_id,
                    details={"memory_key": memory_key, "reason": reason},
                )
            )
            self.db.commit()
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
        self.db.refresh(item)
        return item, None

    def delete_memory_item(self, customer_id: str, memory_id: str) -> bool:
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
