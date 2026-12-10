"""Agentic workflow: Matcher -> Verifier -> Notifier -> Handover.
Each function is one 'agent' step; run_workflow chains them.
Swap in LangGraph later if you want an explicit graph."""
from . import db, llm, matcher, notify


def matcher_agent(item_id):
    item = db.get_item(item_id)
    if not item:
        return []
    return matcher.find_candidates(item)


def verifier_agent_questions(found_item) -> list[str]:
    """Ask questions only the real owner could answer. Never leak the answers."""
    res = llm.ask_json(
        "A finder reported this item: "
        f"{found_item['ai_description']} / {found_item['description']}\n"
        "Write 3 ownership-verification questions about details NOT obvious from a public "
        "listing (e.g. contents, scratches, stickers, serial/engraving, wallpaper). "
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
        f"Item on record: {found_item['ai_description']} / {found_item['description']}\n"
        f"Questions: {questions}\nClaimant answers: {answers}\n"
        'Judge if the claimant is the true owner. Return JSON: '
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
    notify.send(lost["contact"], f"Verified! Contact the finder at {found['contact']} to collect it.")
    notify.send(found["contact"], f"The owner was verified. They'll reach you at {lost['contact']}.")
    db.close_items(lost["id"], found["id"])


def run_workflow(item_id):
    """Called whenever a new item is reported. Returns list of created match ids."""
    created = []
    for score, lost_id, found_id in matcher_agent(item_id):
        questions = verifier_agent_questions(db.get_item(found_id))
        mid = db.save_match(lost_id, found_id, score, questions)
        notifier_agent(mid)
        created.append(mid)
    return created
