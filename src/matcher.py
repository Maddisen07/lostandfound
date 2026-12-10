"""Multi-signal scoring: semantic (text+image description) + time + location."""
import math, os
from dotenv import load_dotenv
import numpy as np
from . import db

load_dotenv()
W_SEM, W_TIME, W_LOC = 0.6, 0.2, 0.2
THRESHOLD = float(os.getenv("MATCH_THRESHOLD", 0.60))

def cosine(a, b):
    a, b = np.array(a), np.array(b)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

def haversine_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (0.5 - math.cos((lat2 - lat1) * p) / 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2)
    return 12742 * math.asin(math.sqrt(a))

def time_score(ts_lost, ts_found):
    """Symmetric temporal proximity over ~7 days so finder-first reports still match."""
    dt_days = abs(ts_found - ts_lost) / 86400
    return math.exp(-dt_days / 7)

def loc_score(lost, found):
    if None in (lost["lat"], lost["lon"], found["lat"], found["lon"]):
        return 0.5  # unknown location: neutral
    return math.exp(-haversine_km(lost["lat"], lost["lon"], found["lat"], found["lon"]) / 2)

def score_pair(lost, found):
    import json
    sem = max(cosine(json.loads(lost["embedding"]), json.loads(found["embedding"])), 0)
    t, l = time_score(lost["ts"], found["ts"]), loc_score(lost, found)
    return W_SEM * sem + W_TIME * t + W_LOC * l, {"semantic": sem, "time": t, "location": l}

def find_candidates(item, top_k=3):
    others = db.open_items("found" if item["kind"] == "lost" else "lost")
    scored = []
    for o in others:
        lost, found = (item, o) if item["kind"] == "lost" else (o, item)
        if db.match_exists(lost["id"], found["id"]):
            continue
        s, _ = score_pair(lost, found)
        if s >= THRESHOLD:
            scored.append((s, lost["id"], found["id"]))
    return sorted(scored, reverse=True)[:top_k]
