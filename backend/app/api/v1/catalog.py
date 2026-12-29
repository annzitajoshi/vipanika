from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import AuthContext, get_current_auth
from app.core.exceptions import ConflictError, NotFoundError
from app.core.money import ZERO_QTY, to_money, to_qty
from app.db.session import get_db
from app.models.catalog import Category, Customer, Product, Supplier
from app.repositories.base import get_scoped_or_none, paginate_query
from app.schemas.catalog import (
    CategoryCreate,
    CategoryResponse,
    CustomerCreate,
    CustomerResponse,
    CustomerUpdate,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    SupplierCreate,
    SupplierResponse,
)
from app.schemas.common import PaginatedResponse
from app.services.inventory import get_stock_map


router = APIRouter(tags=["Catalog & Directory"])


# ---------- Categories ----------
@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CategoryResponse]:
    cats = db.scalars(
        select(Category).where(Category.business_id == auth.business_id).order_by(Category.name)
    ).all()
    return [CategoryResponse.model_validate(c) for c in cats]


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    dup = db.scalars(
        select(Category).where(Category.business_id == auth.business_id, Category.name == payload.name)
    ).first()
    if dup:
        raise ConflictError(f"Category '{payload.name}' already exists.")
    cat = Category(business_id=auth.business_id, name=payload.name, description=payload.description)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return CategoryResponse.model_validate(cat)


# ---------- Products ----------
def _serialize_product(p: Product, cat_map: dict[str, str], stock_map: dict[str, object]) -> ProductResponse:
    data = ProductResponse.model_validate(p)
    data.category_name = cat_map.get(p.category_id) if p.category_id else None
    data.stock_on_hand = stock_map.get(p.id, ZERO_QTY)  # type: ignore[assignment]
    return data


@router.get("/products", response_model=PaginatedResponse[ProductResponse])
def list_products(
    search: Optional[str] = None,
    category_id: Optional[str] = None,
    active_only: bool = True,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProductResponse]:
    stmt = select(Product).where(Product.business_id == auth.business_id)
    if active_only:
        stmt = stmt.where(Product.active.is_(True))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where((Product.name.ilike(like)) | (Product.sku.ilike(like)))
    stmt = stmt.order_by(Product.name.asc())

    rows, total, pages = paginate_query(db, stmt, page=page, page_size=page_size)
    cat_map = {c.id: c.name for c in db.scalars(select(Category).where(Category.business_id == auth.business_id)).all()}
    stock_map = get_stock_map(db, auth.business_id, [p.id for p in rows])
    items = [_serialize_product(p, cat_map, stock_map) for p in rows]
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size, pages=pages)


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProductResponse:
    dup = db.scalars(
        select(Product).where(Product.business_id == auth.business_id, Product.sku == payload.sku)
    ).first()
    if dup:
        raise ConflictError(f"Product with SKU '{payload.sku}' already exists.")

    cat_id = payload.category_id
    if not cat_id and payload.category_name:
        cat = db.scalars(
            select(Category).where(Category.business_id == auth.business_id, Category.name == payload.category_name)
        ).first()
        if cat is None:
            cat = Category(business_id=auth.business_id, name=payload.category_name)
            db.add(cat)
            db.flush()
        cat_id = cat.id
    elif cat_id:
        cat = get_scoped_or_none(db, Category, business_id=auth.business_id, entity_id=cat_id)
        if cat is None:
            raise NotFoundError(f"Category '{cat_id}' not found.")

    product = Product(
        business_id=auth.business_id,
        category_id=cat_id,
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        brand=payload.brand,
        barcode=payload.barcode,
        unit=payload.unit,
        cost_price=to_money(payload.cost_price),
        selling_price=to_money(payload.selling_price),
        reorder_level=to_qty(payload.reorder_level),
        safety_stock=to_qty(payload.safety_stock),
        lead_time_days=payload.lead_time_days,
        shelf_life_days=payload.shelf_life_days,
        expiry_tracked=payload.expiry_tracked,
        active=payload.active,
        created_by=auth.user_id,
        updated_by=auth.user_id,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    cat_map = {c.id: c.name for c in db.scalars(select(Category).where(Category.business_id == auth.business_id)).all()}
    return _serialize_product(product, cat_map, {})


@router.get("/products/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProductResponse:
    product = get_scoped_or_none(db, Product, business_id=auth.business_id, entity_id=product_id)
    if product is None:
        raise NotFoundError(f"Product '{product_id}' not found.")
    cat_map = {c.id: c.name for c in db.scalars(select(Category).where(Category.business_id == auth.business_id)).all()}
    stock_map = get_stock_map(db, auth.business_id, [product.id])
    return _serialize_product(product, cat_map, stock_map)


@router.patch("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: str,
    payload: ProductUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProductResponse:
    product = get_scoped_or_none(db, Product, business_id=auth.business_id, entity_id=product_id)
    if product is None:
        raise NotFoundError(f"Product '{product_id}' not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "category_name" in updates:
        cname = updates.pop("category_name")
        if cname:
            cat = db.scalars(
                select(Category).where(Category.business_id == auth.business_id, Category.name == cname)
            ).first()
            if cat is None:
                cat = Category(business_id=auth.business_id, name=cname)
                db.add(cat)
                db.flush()
            product.category_id = cat.id
    for k, v in updates.items():
        if k in {"cost_price", "selling_price"} and v is not None:
            v = to_money(v)
        elif k in {"reorder_level", "safety_stock"} and v is not None:
            v = to_qty(v)
        setattr(product, k, v)
    product.updated_by = auth.user_id
    db.commit()
    db.refresh(product)
    cat_map = {c.id: c.name for c in db.scalars(select(Category).where(Category.business_id == auth.business_id)).all()}
    stock_map = get_stock_map(db, auth.business_id, [product.id])
    return _serialize_product(product, cat_map, stock_map)


# ---------- Suppliers ----------
@router.get("/suppliers", response_model=list[SupplierResponse])
def list_suppliers(
    search: Optional[str] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[SupplierResponse]:
    stmt = select(Supplier).where(Supplier.business_id == auth.business_id)
    if search:
        stmt = stmt.where(Supplier.name.ilike(f"%{search.strip()}%"))
    rows = db.scalars(stmt.order_by(Supplier.name)).all()
    return [SupplierResponse.model_validate(s) for s in rows]


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SupplierResponse:
    if payload.code:
        dup = db.scalars(
            select(Supplier).where(Supplier.business_id == auth.business_id, Supplier.code == payload.code)
        ).first()
        if dup:
            raise ConflictError(f"Supplier code '{payload.code}' already exists.")
    sup = Supplier(business_id=auth.business_id, **payload.model_dump())
    db.add(sup)
    db.commit()
    db.refresh(sup)
    return SupplierResponse.model_validate(sup)


# ---------- Customers ----------
@router.get("/customers", response_model=PaginatedResponse[CustomerResponse])
def list_customers(
    search: Optional[str] = None,
    segment: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CustomerResponse]:
    stmt = select(Customer).where(Customer.business_id == auth.business_id)
    if segment:
        stmt = stmt.where(Customer.segment == segment)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where((Customer.display_name.ilike(like)) | (Customer.code.ilike(like)))
    stmt = stmt.order_by(Customer.display_name)
    rows, total, pages = paginate_query(db, stmt, page=page, page_size=page_size)
    return PaginatedResponse(
        items=[CustomerResponse.model_validate(c) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/customers", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CustomerResponse:
    if payload.code:
        dup = db.scalars(
            select(Customer).where(Customer.business_id == auth.business_id, Customer.code == payload.code)
        ).first()
        if dup:
            raise ConflictError(f"Customer code '{payload.code}' already exists.")
    cust = Customer(business_id=auth.business_id, **payload.model_dump())
    db.add(cust)
    db.commit()
    db.refresh(cust)
    return CustomerResponse.model_validate(cust)


@router.patch("/customers/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CustomerResponse:
    cust = get_scoped_or_none(db, Customer, business_id=auth.business_id, entity_id=customer_id)
    if cust is None:
        raise NotFoundError(f"Customer '{customer_id}' not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cust, k, v)
    db.commit()
    db.refresh(cust)
    return CustomerResponse.model_validate(cust)
