from contextlib import asynccontextmanager
from datetime import datetime
import logging

from fastapi import Depends, FastAPI, File, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import dataset_labels, get_settings
from .db import ActivityRecord, ScannedDevice, get_db, init_db
from .disposal import search_facilities
from .gemma_client import ModelProviderError, check_provider, run_gemma_vision
from .guardrails import apply_guardrails
from .prompts import SCAN_SYSTEM_PROMPT, build_user_prompt, extract_json
from .schemas import ActionLog, ActivityOut, FacilityQuery, ScanResponse, ScanResult

log = logging.getLogger("ecolens")
logging.basicConfig(level=logging.INFO)

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="EcoLens API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp"}


@app.get("/api/health")
async def health():
    ready, detail = await check_provider()
    return {
        "status": "ok",
        "ai_status": "ready" if ready else "unavailable",
        "detail": detail,
        "provider": settings.gemma_provider,
    }


@app.post("/api/scan", response_model=ScanResponse)
async def scan(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if file.content_type not in ALLOWED_MIME:
        raise HTTPException(415, "Unsupported image type")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Image too large")

    labels = dataset_labels()
    hints = labels.get("label_hints", [])

    try:
        raw, model_name = await run_gemma_vision(
            SCAN_SYSTEM_PROMPT, build_user_prompt(hints), data, file.content_type
        )
    except ModelProviderError as exc:
        log.error("Model provider failed: %s", exc)
        raise HTTPException(502, str(exc))

    try:
        parsed = extract_json(raw)
        result = ScanResult(**parsed)
    except Exception as exc:
        log.error("Invalid model output. Raw text: %s", raw[:2000])
        raise HTTPException(502, f"Model returned invalid JSON: {exc}")

    result = apply_guardrails(result)

    scan_row = ScannedDevice(
        filename=file.filename or "upload",
        content_type=file.content_type,
        image_data=data,
        item_name=result.item_name,
        category=result.category,
        condition=result.condition,
        damage_clues=[c.model_dump() for c in result.damage_clues],
        confidence=result.confidence,
        uncertainty_note=result.uncertainty_note,
        dataset_label=result.dataset_label,
        recommended_handover=result.recommended_handover,
        handover_links=list(result.handover_links),
        safety_warnings=list(result.safety_warnings),
        provider=settings.gemma_provider,
        model=model_name,
    )
    db.add(scan_row)
    db.commit()
    db.refresh(scan_row)

    return ScanResponse(
        result=result,
        provider=settings.gemma_provider,
        model=model_name,
        scan_id=scan_row.id,
    )


@app.get("/api/scans")
async def list_scans(db: Session = Depends(get_db)):
    rows = db.scalars(select(ScannedDevice).order_by(ScannedDevice.id.desc()).limit(50)).all()
    return {
        "scans": [
            {
                "id": r.id,
                "filename": r.filename,
                "content_type": r.content_type,
                "item_name": r.item_name,
                "category": r.category,
                "condition": r.condition,
                "recommended_handover": r.recommended_handover,
                "confidence": r.confidence,
                "provider": r.provider,
                "model": r.model,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@app.get("/api/scans/{scan_id}/image")
async def get_scan_image(scan_id: int, db: Session = Depends(get_db)):
    row = db.get(ScannedDevice, scan_id)
    if row is None:
        raise HTTPException(404, "Scan not found")
    return Response(content=row.image_data, media_type=row.content_type)


@app.post("/api/facilities/search")
async def facilities_search(q: FacilityQuery):
    return {"results": search_facilities(q.location, q.category, lat=q.lat, lon=q.lon)}


@app.get("/api/impact")
async def list_impact(db: Session = Depends(get_db)):
    rows = db.scalars(select(ActivityRecord).order_by(ActivityRecord.id.desc())).all()
    return {
        "activities": [
            ActivityOut(
                id=r.id,
                item=r.item,
                action=r.action,
                date=r.date,
                status="Incomplete" if r.status == "Incomplete" else "Confirmed",
                scan_id=r.scan_id,
            )
            for r in rows
        ]
    }


@app.post("/api/impact/log")
async def log_action(entry: ActionLog, db: Session = Depends(get_db)):
    date_label = entry.date or datetime.now().strftime("%b %d")
    row = ActivityRecord(
        item=entry.item,
        action=entry.action,
        date=date_label,
        status=entry.status,
        scan_id=entry.scan_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "status": "recorded",
        "entry": ActivityOut(
            id=row.id,
            item=row.item,
            action=row.action,
            date=row.date,
            status="Incomplete" if row.status == "Incomplete" else "Confirmed",
            scan_id=row.scan_id,
        ),
    }


@app.delete("/api/impact")
async def reset_impact(db: Session = Depends(get_db)):
    db.execute(delete(ActivityRecord))
    db.commit()
    return {"status": "cleared"}
