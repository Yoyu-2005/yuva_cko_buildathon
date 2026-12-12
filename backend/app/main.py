from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, db, seed, services
from .db import policy_conn
from .routers import contract, customer, ops


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_schema()
    seed.ensure_seeded()
    yield


app = FastAPI(title="ClaimDesk API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(customer.router)
app.include_router(ops.router)
app.include_router(contract.router)

config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=config.UPLOAD_DIR, check_dir=False), name="uploads")


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/api/health")
def health():
    with policy_conn() as conn:
        policies = conn.execute("SELECT COUNT(*) AS c FROM policies").fetchone()["c"]
    return {"ok": True, "policies": policies, "engine_version": config.ENGINE_VERSION}


@app.get("/api/garages")
def garages():
    with policy_conn() as conn:
        return {"items": services.list_garages(conn)}


@app.get("/api/meta")
def meta():
    return {
        "claim_types": [
            {
                "value": claim_type,
                "label": config.CLAIM_TYPE_LABELS[claim_type],
                "documents": [
                    {"code": doc, "label": config.DOC_LABELS.get(doc, doc)}
                    for doc in config.REQUIRED_DOCUMENTS[claim_type]
                ],
            }
            for claim_type in config.CLAIM_TYPES
        ],
        "part_types": config.PART_TYPES,
        "causes": config.CAUSE_OPTIONS,
        "statuses": [
            {"value": status, "label": config.STATUS_LABELS.get(status, status)}
            for status in config.STATUSES
        ],
        "transitions": config.ALLOWED_TRANSITIONS,
        "doc_labels": config.DOC_LABELS,
        "claim_type_labels": config.CLAIM_TYPE_LABELS,
        "deductible_inr": config.DEDUCTIBLE_INR,
        "ops_uses_key": True,
    }
