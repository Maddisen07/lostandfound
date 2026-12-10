"""FastAPI ASGI entrypoint for Lost & Found Detective (Vercel + local uvicorn)."""
import json, time, uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src import agents, db, demo, llm, matcher

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024

app = FastAPI(title="Lost & Found Detective", version="2.0.0")
db.init()


class VerifyPayload(BaseModel):
    answers: list[str]


class RescanPayload(BaseModel):
    threshold: float = matcher.THRESHOLD


def _serialize_item(row) -> dict:
    is_shielded = row["kind"] == "found" and row["status"] == "open"
    ev_ts = row["event_ts"] if "event_ts" in row.keys() and row["event_ts"] else row["ts"]
    img_name = Path(row["image_path"]).name if row["image_path"] else None
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "description": None if is_shielded else row["description"],
        "ai_description": None if is_shielded else row["ai_description"],
        "shielded": is_shielded,
        "image_url": (f"/api/uploads/{img_name}" if img_name and not is_shielded else None),
        "lat": row["lat"],
        "lon": row["lon"],
        "location_name": row["location_name"] if "location_name" in row.keys() else None,
        "event_ts": ev_ts,
        "ts": row["ts"],
        "contact_masked": agents.mask_contact(row["contact"]),
        "status": row["status"],
    }


def _serialize_match(row) -> dict:
    lost = db.get_item(row["lost_id"])
    found = db.get_item(row["found_id"])
    breakdown = None
    if "breakdown" in row.keys() and row["breakdown"]:
        try:
            breakdown = json.loads(row["breakdown"])
        except Exception:
            breakdown = None
    if breakdown is None and lost and found:
        _, breakdown = matcher.score_pair(lost, found)

    is_verified = row["verdict"] == "verified"
    return {
        "id": row["id"],
        "lost_id": row["lost_id"],
        "found_id": row["found_id"],
        "lost_title": lost["title"] if lost else f"Item #{row['lost_id']}",
        "found_title": found["title"] if found else f"Item #{row['found_id']}",
        "score": row["score"],
        "breakdown": breakdown or {},
        "questions": json.loads(row["questions"]) if row["questions"] else [],
        "verdict": row["verdict"],
        "attempts": int(row["attempts"] or 0) if "attempts" in row.keys() else 0,
        "max_attempts": agents.MAX_CLAIM_ATTEMPTS,
        "last_reason": row["last_reason"] if "last_reason" in row.keys() else None,
        "last_confidence": row["last_confidence"] if "last_confidence" in row.keys() else None,
        "owner_contact": lost["contact"] if (is_verified and lost) else None,
        "finder_contact": found["contact"] if (is_verified and found) else None,
    }


@app.get("/api/health")
def health():
    return {"ok": True, "llm": llm.status()}


@app.get("/api/state")
def get_state(threshold: float = matcher.THRESHOLD):
    db.init()
    items = [_serialize_item(r) for r in db.get_items()]
    matches = [_serialize_match(r) for r in db.get_matches()]
    notes = [
        {
            "id": n["id"],
            "to_contact": agents.mask_contact(n["to_contact"]),
            "message": n["message"],
            "ts": n["ts"],
            "channel": n["channel"] if "channel" in n.keys() and n["channel"] else "in-app",
        }
        for n in db.notifications()
    ]
    pairs = [
        {
            "lost_id": p["lost"]["id"],
            "lost_title": p["lost"]["title"],
            "found_id": p["found"]["id"],
            "found_title": p["found"]["title"],
            "semantic": p["breakdown"]["semantic"],
            "time": p["breakdown"]["time"],
            "location": p["breakdown"]["location"],
            "distance_km": p["breakdown"]["distance_km"],
            "score": p["score"],
            "already_matched": p["already_matched"],
            "qualifies": p["score"] >= threshold,
        }
        for p in matcher.score_all_open_pairs()
    ]
    return {
        "config": {
            **llm.status(),
            "default_threshold": matcher.THRESHOLD,
            "max_attempts": agents.MAX_CLAIM_ATTEMPTS,
        },
        "stats": db.stats(),
        "items": items,
        "matches": matches,
        "notifications": notes,
        "pairs": pairs,
    }


@app.post("/api/items")
async def create_item(
    kind: str = Form(...),
    title: str = Form(...),
    description: str = Form(""),
    location_name: Optional[str] = Form(None),
    lat: Optional[float] = Form(None),
    lon: Optional[float] = Form(None),
    hours_ago: float = Form(0.0),
    contact: str = Form(""),
    threshold: float = Form(matcher.THRESHOLD),
    photo: Optional[UploadFile] = File(None),
):
    db.init()
    if kind not in {"lost", "found"}:
        raise HTTPException(status_code=400, detail="kind must be 'lost' or 'found'")
    if not title.strip():
        raise HTTPException(status_code=400, detail="title is required")

    image_path: str | None = None
    if photo and photo.filename:
        ext = Path(photo.filename).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=400, detail="Unsupported image type. Use JPG, PNG, or WEBP.")
        raw = await photo.read()
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail="Image exceeds 8 MB limit.")
        dest = db.UPLOAD_DIR / f"{uuid.uuid4().hex}_{Path(photo.filename).name}"
        dest.write_bytes(raw)
        image_path = str(dest)

    try:
        ai_desc = llm.describe_image(image_path) if image_path else ""
        emb = llm.embed(f"{title.strip()}. {description.strip()}. {ai_desc}")
        ev_ts = time.time() - max(0.0, hours_ago) * 3600
        item_id = db.add_item(
            kind,
            title.strip(),
            description.strip(),
            ai_desc,
            image_path,
            lat,
            lon,
            contact.strip(),
            emb,
            location_name=(location_name.strip() if location_name and location_name.strip() else None),
            event_ts=ev_ts,
        )
        created_matches = agents.run_workflow(item_id, threshold=threshold)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "item_id": item_id,
        "matches": created_matches,
        "trace": {
            "vision_used": bool(image_path),
            "ai_description": ai_desc,
            "embedding_dim": len(emb),
            "created_matches": created_matches,
        },
    }


@app.post("/api/matches/{match_id}/verify")
def verify_match(match_id: int, payload: VerifyPayload):
    db.init()
    try:
        res = agents.submit_verification(match_id, payload.answers)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if res["verdict"] == "verified":
        m = db.get_match(match_id)
        lost = db.get_item(m["lost_id"])
        found = db.get_item(m["found_id"])
        res["owner_contact"] = lost["contact"] if lost else None
        res["finder_contact"] = found["contact"] if found else None
    return res


@app.post("/api/rescan")
def rescan(payload: RescanPayload):
    db.init()
    try:
        created = agents.rescan_open_items(threshold=payload.threshold)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"created": created}


@app.post("/api/demo/load")
def load_demo():
    try:
        res = demo.seed_demo_data(reset=True)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return res


@app.post("/api/demo/clear")
def clear_demo():
    db.init()
    db.clear_all()
    return {"ok": True}


@app.get("/api/uploads/{filename}")
def get_upload(filename: str):
    safe_name = Path(filename).name
    target = db.UPLOAD_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    # Never expose photos of open found items until ownership is verified
    for row in db.get_items(kind="found", status="open"):
        if row["image_path"] and Path(row["image_path"]).name == safe_name:
            raise HTTPException(status_code=403, detail="Found item photo shielded until verified")
    return FileResponse(target)


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
