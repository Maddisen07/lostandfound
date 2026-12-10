"""Agentic workflow: Matcher -> Verifier -> Notifier -> Handover.
Each function is one 'agent' step; run_workflow chains them.
Swap in LangGraph later if you want an explicit graph."""
import json
from . import db, llm, matcher, notify

MAX_CLAIM_ATTEMPTS = 3


def mask_contact(contact: str | None) -> str:
    """Mask email/phone for public listing privacy until ownership is verified."""
    val = (contact or "").strip()
    if not val:
        return "anonymous"
    if "@" in val:
        local, domain = val.split("@", 1)
        head = local[:2] if len(local) > 2 else local[:1]
        return f"{head}***@{domain}"
    if len(val) > 4:
        return f"{val[:2]}***{val[-2:]}"
    return "***"


def matcher_agent(item_id, threshold=None):
    item = db.get_item(item_id)
    if not item:
        return []
    return matcher.find_candidates(item, threshold=threshold, include_breakdown=True)


def verifier_agent_questions(found_item) -> list[str]:
    """Ask questions only the real owner could answer. Never leak the answers."""
    res = llm.ask_json(
        "A finder reported this item: "
        f"{found_item['title']} — {found_item['ai_description']} / {found_item['description']}\n"
        "Write 3 specific ownership-verification questions about details NOT obvious from a public "
        "listing (e.g. contents, scratches, stickers, serial/engraving, wallpaper, exact accessories). "
        'Return JSON: ["q1","q2","q3"]',
        schema={"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 5},
    )
    if isinstance(res, dict) and isinstance(res.get("questions"), list):
        res = res["questions"]
    if not isinstance(res, list):
        return ["Describe any distinctive marks, contents, or accessories on this item."]
    questions = [str(q).strip() for q in res if str(q).strip()]
    return questions or ["Describe any distinctive marks, contents, or accessories on this item."]


def verifier_agent_judge(found_item, questions, answers) -> dict:
    res = llm.ask_json(
        f"Item on record: {found_item['title']} — {found_item['ai_description']} / {found_item['description']}\n"
        f"Questions: {questions}\nClaimant answers: {answers}\n"
        "Judge if the claimant is the true owner based on specific matching facts. "
        "Do NOT verify vague or empty answers. Return JSON: "
        '{"confidence": 0-1, "verdict": "verified"|"rejected"|"unsure", "reason": "..."}',
        schema={
            "type": "object",
            "properties": {
                "confidence": {"type": "number"},
                "verdict": {"type": "string", "enum": ["verified", "rejected", "unsure"]},
                "reason": {"type": "string"},
            },
            "required": ["confidence", "verdict", "reason"],
        },
    )
    if not isinstance(res, dict):
        return {"confidence": 0.0, "verdict": "unsure", "reason": "Unexpected verifier output."}
    verdict = str(res.get("verdict", "unsure")).lower()
    if verdict not in {"verified", "rejected", "unsure"}:
        verdict = "unsure"
    try:
        confidence = max(0.0, min(1.0, float(res.get("confidence", 0.0))))
    except (TypeError, ValueError):
        confidence = 0.0
    return {
        "confidence": confidence,
        "verdict": verdict,
        "reason": str(res.get("reason", "No explanation provided.")),
    }


def notifier_agent(match_id):
    m = db.get_match(match_id)
    if not m:
        return
    lost = db.get_item(m["lost_id"])
    notify.send(
        lost["contact"],
        f"Possible match for your lost '{lost['title']}'. Please answer a few verification "
        f"questions in the app (match #{match_id}).",
    )


def handover_agent(match_id):
    m = db.get_match(match_id)
    if not m:
        return
    lost, found = db.get_item(m["lost_id"]), db.get_item(m["found_id"])
    notify.send(lost["contact"], f"Verified! Contact the finder at {found['contact']} to collect '{found['title']}'.")
    notify.send(found["contact"], f"Owner verified for '{found['title']}'. They'll reach you at {lost['contact']}.")
    db.close_items(lost["id"], found["id"])


def submit_verification(match_id: int, answers: list[str]) -> dict:
    """Judge claimant answers with rate-limiting (max MAX_CLAIM_ATTEMPTS)."""
    m = db.get_match(match_id)
    if not m:
        raise ValueError(f"Match #{match_id} not found.")
    attempts = int(m["attempts"] or 0)
    if attempts >= MAX_CLAIM_ATTEMPTS or m["verdict"] == "locked":
        db.update_match(match_id, verdict="locked")
        return {
            "verdict": "locked",
            "confidence": 0.0,
            "reason": f"Maximum verification attempts ({MAX_CLAIM_ATTEMPTS}) reached. Case locked for safety.",
            "attempts": attempts,
        }
    if not any(str(a).strip() for a in answers):
        return {
            "verdict": "unsure",
            "confidence": 0.0,
            "reason": "Please answer at least one verification question before submitting.",
            "attempts": attempts,
        }

    found = db.get_item(m["found_id"])
    questions = json.loads(m["questions"])
    res = verifier_agent_judge(found, questions, answers)
    new_attempts = attempts + 1
    verdict = res["verdict"]

    if verdict == "verified":
        stored_verdict = "verified"
    elif new_attempts >= MAX_CLAIM_ATTEMPTS:
        stored_verdict = "locked"
        verdict = "locked"
        res["reason"] = f"{res['reason']} (Max {MAX_CLAIM_ATTEMPTS} attempts reached; match locked.)"
    elif verdict == "unsure":
        stored_verdict = "pending"
    else:
        stored_verdict = "rejected"

    db.update_match(
        match_id,
        answers=json.dumps(answers),
        verdict=stored_verdict,
        attempts=new_attempts,
        last_reason=res["reason"],
        last_confidence=res["confidence"],
    )
    if verdict == "verified":
        handover_agent(match_id)
    elif verdict == "locked":
        lost = db.get_item(m["lost_id"])
        notify.send(
            lost["contact"],
            f"Verification for '{lost['title']}' (match #{match_id}) was locked after {MAX_CLAIM_ATTEMPTS} unsuccessful attempts.",
        )

    return {
        "verdict": verdict,
        "confidence": res["confidence"],
        "reason": res["reason"],
        "attempts": new_attempts,
    }


def run_workflow(item_id, threshold=None):
    """Called whenever a new item is reported. Returns list of created match ids."""
    created = []
    for score, lost_id, found_id, breakdown in matcher_agent(item_id, threshold=threshold):
        questions = verifier_agent_questions(db.get_item(found_id))
        mid = db.save_match(lost_id, found_id, score, questions, breakdown=breakdown)
        notifier_agent(mid)
        created.append(mid)
    return created


def rescan_open_items(threshold=None) -> list[int]:
    """Scan all open items to surface any newly qualifying matches."""
    created = []
    for item in db.open_items("lost"):
        created.extend(run_workflow(item["id"], threshold=threshold))
    return created
