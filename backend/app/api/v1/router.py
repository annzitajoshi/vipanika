from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import auth, catalog, imports, intelligence, transactions


api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(catalog.router)
api_v1_router.include_router(transactions.router)
api_v1_router.include_router(imports.router)
api_v1_router.include_router(intelligence.router)
