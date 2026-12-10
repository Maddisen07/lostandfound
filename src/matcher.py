"""Multi-signal scoring: semantic (text+image description) + time + location."""
import json, math, os
from dotenv import load_dotenv
import numpy as np
from . import db

load_dotenv()
W_SEM, W_TIME, W_LOC = 0.6, 0.2, 0.2
THRESHOLD = float(os.getenv("MATCH_THRESHOLD", 0.75))


def cosine(a, b):
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    if a.size == 0 or b.size == 0 or a.shape != b.shape:
        return 0.0
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def haversine_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (
        0.5
        - math.cos((lat2 - lat1) * p) / 2
        + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    )
    return 12742 * math.asin(math.sqrt(max(0.0, min(1.0, a))))


def time_score(ts_lost, ts_found):
    """Symmetric temporal proximity over ~7 days so finder-first reports still match."""
    dt_days = abs(ts_found - ts_lost) / 86400
    return math.exp(-dt_days / 7)


def loc_score(lost, found):
    if None in (lost["lat"], lost["lon"], found["lat"], found["lon"]):
        return 0.5  # unknown location: neutral
    return math.exp(-haversine_km(lost["lat"], lost["lon"], found["lat"], found["lon"]) / 2)


def _item_ts(row):
    ev = row["event_ts"] if "event_ts" in row.keys() else None
    return ev if ev is not None else row["ts"]


def score_pair(lost, found):
    emb_lost = json.loads(lost["embedding"]) if lost["embedding"] else []
    emb_found = json.loads(found["embedding"]) if found["embedding"] else []
    sem = max(cosine(emb_lost, emb_found), 0.0)
    t = time_score(_item_ts(lost), _item_ts(found))
    l = loc_score(lost, found)
    total = W_SEM * sem + W_TIME * t + W_LOC * l
    dist_km = (
        None
        if None in (lost["lat"], lost["lon"], found["lat"], found["lon"])
        else haversine_km(lost["lat"], lost["lon"], found["lat"], found["lon"])
    )
    return total, {"semantic": sem, "time": t, "location": l, "distance_km": dist_km}


def find_candidates(item, top_k=3, threshold=None, include_breakdown=False):
    cutoff = THRESHOLD if threshold is None else float(threshold)
    others = db.open_items("found" if item["kind"] == "lost" else "lost")
    scored = []
    for o in others:
        lost, found = (item, o) if item["kind"] == "lost" else (o, item)
        if db.match_exists(lost["id"], found["id"]):
            continue
        s, breakdown = score_pair(lost, found)
        if s >= cutoff:
            if include_breakdown:
                scored.append((s, lost["id"], found["id"], breakdown))
            else:
                scored.append((s, lost["id"], found["id"]))
    return sorted(scored, key=lambda x: x[0], reverse=True)[:top_k]


def score_all_open_pairs():
    """Return every open lost-found pair with full signal breakdowns for inspection."""
    lost_items = db.open_items("lost")
    found_items = db.open_items("found")
    pairs = []
    for lost in lost_items:
        for found in found_items:
            total, breakdown = score_pair(lost, found)
            pairs.append(
                {
                    "lost": lost,
                    "found": found,
                    "score": total,
                    "breakdown": breakdown,
                    "already_matched": db.match_exists(lost["id"], found["id"]),
                }
            )
    return sorted(pairs, key=lambda p: p["score"], reverse=True)
