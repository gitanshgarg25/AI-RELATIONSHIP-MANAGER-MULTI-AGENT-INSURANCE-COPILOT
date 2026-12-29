"""Customer profile and long-term memory CRUD endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import require_rm_role, verify_api_access
from app.database.session import get_db
from app.memory.memory_manager import MemoryManager
from app.models.entities import Customer, MemoryItem
from app.schemas.api_schemas import (
    CustomerCreate,
    CustomerOut,
    CustomerUpdate,
    MemoryItemCreate,
    MemoryItemOut,
    MemoryItemUpdate,
)

router = APIRouter(prefix="/api/customers", tags=["Customers & Memory"], dependencies=[Depends(verify_api_access)])


@router.get("", response_model=List[CustomerOut])
def list_customers(db: Session = Depends(get_db)):
    return db.query(Customer).order_by(Customer.updated_at.desc()).all()


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)):
    customer = Customer(**payload.model_dump(), is_synthetic=True)
    db.add(customer)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Customer with this email already exists.")
    db.refresh(customer)
    return customer


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: str, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")
    return customer


@router.put("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: str, payload: CustomerUpdate, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(customer, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already belongs to another customer.")
    db.refresh(customer)
    return customer


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(
    customer_id: str,
    _role: str = Depends(require_rm_role),
    db: Session = Depends(get_db),
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")
    db.delete(customer)
    db.commit()


@router.post("/{customer_id}/memory", response_model=MemoryItemOut, status_code=status.HTTP_201_CREATED)
def add_memory_item(customer_id: str, payload: MemoryItemCreate, db: Session = Depends(get_db)):
    mgr = MemoryManager(db)
    item, err = mgr.upsert_memory_item(
        customer_id=customer_id,
        memory_key=payload.memory_key,
        memory_value=payload.memory_value,
        category=payload.category,
        source=payload.source,
        customer_approved=payload.customer_approved,
        actor="rm_api",
    )
    if err:
        raise HTTPException(status_code=400, detail=err)
    return item


@router.put("/{customer_id}/memory/{memory_id}", response_model=MemoryItemOut)
def update_memory_item(
    customer_id: str, memory_id: str, payload: MemoryItemUpdate, db: Session = Depends(get_db)
):
    item = (
        db.query(MemoryItem)
        .filter(MemoryItem.id == memory_id, MemoryItem.customer_id == customer_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Memory item not found.")
    if payload.memory_value is not None:
        from app.memory.memory_manager import is_sensitive_memory

        blocked, reason = is_sensitive_memory(item.memory_key, payload.memory_value)
        if blocked:
            raise HTTPException(status_code=400, detail=reason)
        item.memory_value = payload.memory_value
    if payload.category is not None:
        item.category = payload.category
    if payload.customer_approved is not None:
        item.customer_approved = payload.customer_approved
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{customer_id}/memory/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory_item(
    customer_id: str,
    memory_id: str,
    _role: str = Depends(require_rm_role),
    db: Session = Depends(get_db),
):
    mgr = MemoryManager(db)
    if not mgr.delete_memory_item(customer_id, memory_id):
        raise HTTPException(status_code=404, detail="Memory item not found.")
