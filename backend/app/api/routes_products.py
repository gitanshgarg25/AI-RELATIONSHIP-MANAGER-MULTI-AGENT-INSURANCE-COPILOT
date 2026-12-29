"""Product catalog and comparison endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import verify_api_access
from app.database.session import get_db
from app.models.entities import Product
from app.schemas.api_schemas import ProductCompareRequest, ProductCompareResponse, ProductOut
from app.tools.insurance_tools import compare_products

router = APIRouter(prefix="/api/products", tags=["Products & Comparison"], dependencies=[Depends(verify_api_access)])


@router.get("", response_model=List[ProductOut])
def list_products(category: str | None = None, db: Session = Depends(get_db)):
    q = db.query(Product)
    if category and category in {"health", "term", "motor"}:
        q = q.filter(Product.category == category)
    return q.order_by(Product.category.asc(), Product.name.asc()).all()


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: str, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    return product


@router.post("/compare", response_model=ProductCompareResponse)
def compare_selected_products(payload: ProductCompareRequest, db: Session = Depends(get_db)):
    res = compare_products(db, payload.product_ids)
    if not res["success"]:
        raise HTTPException(status_code=400, detail=res["error"])
    return ProductCompareResponse(**res["data"])
