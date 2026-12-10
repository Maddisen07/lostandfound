import json, time, uuid
from pathlib import Path
import streamlit as st
from src import db, llm, agents

st.set_page_config(page_title="Lost & Found Detective", page_icon="🕵️")
db.init()
st.title("🕵️ Lost & Found Detective")


def save_upload(f):
    if not f:
        return None
    safe_name = Path(f.name).name
    p = db.UPLOAD_DIR / f"{uuid.uuid4().hex}_{safe_name}"
    p.write_bytes(f.getvalue())
    return str(p)


def report_form(kind):
    with st.form(kind):
        title = st.text_input("Item name")
        desc = st.text_area("Description")
        img = st.file_uploader("Photo (optional)", type=["jpg", "jpeg", "png"])
        use_loc = st.checkbox("Include approximate location", value=True)
        c1, c2 = st.columns(2)
        lat_val = c1.number_input("Latitude", value=12.9716, format="%.5f")
        lon_val = c2.number_input("Longitude", value=77.5946, format="%.5f")
        contact = st.text_input("Your email / contact")
        if st.form_submit_button("Submit"):
            if not title.strip():
                st.warning("Please enter an item name.")
                return
            lat = lat_val if use_loc else None
            lon = lon_val if use_loc else None
            try:
                with st.spinner("Analysing and searching for matches..."):
                    path = save_upload(img)
                    ai_desc = llm.describe_image(path) if path else ""
                    emb = llm.embed(f"{title}. {desc}. {ai_desc}")
                    item_id = db.add_item(kind, title, desc, ai_desc, path, lat, lon, contact, emb)
                    matches = agents.run_workflow(item_id)
                st.success(
                    f"Saved. {len(matches)} potential match(es) found."
                    if matches
                    else "Saved. We'll notify you if a match appears."
                )
            except Exception as e:
                st.error(f"Could not process report: {e}")


tab1, tab2, tab3, tab4 = st.tabs(["I lost something", "I found something", "Verify ownership", "Notifications"])
with tab1:
    report_form("lost")
with tab2:
    report_form("found")

with tab3:
    last_verdict = st.session_state.pop("last_verdict", None)
    if last_verdict:
        st.info(last_verdict)
    pending = db.get_matches("pending")
    if not pending:
        st.caption("No pending matches to verify right now.")
    for m in pending:
        lost, found = db.get_item(m["lost_id"]), db.get_item(m["found_id"])
        with st.expander(f"Match #{m['id']}: {lost['title']} ↔ {found['title']} (score {m['score']:.2f})"):
            qs = json.loads(m["questions"])
            with st.form(f"verify_{m['id']}"):
                answers = [st.text_input(q, key=f"{m['id']}-{i}") for i, q in enumerate(qs)]
                if st.form_submit_button("Submit answers"):
                    try:
                        res = agents.verifier_agent_judge(found, qs, answers)
                        verdict = res["verdict"]
                        stored_verdict = "pending" if verdict == "unsure" else verdict
                        db.update_match(m["id"], answers=json.dumps(answers), verdict=stored_verdict)
                        if verdict == "verified":
                            agents.handover_agent(m["id"])
                        st.session_state["last_verdict"] = (
                            f"Match #{m['id']} — {verdict.title()} "
                            f"(confidence {res['confidence']:.2f}): {res['reason']}"
                        )
                        st.rerun()
                    except Exception as e:
                        st.error(f"Verification failed: {e}")

with tab4:
    notes = db.notifications()
    if not notes:
        st.caption("No notifications yet.")
    for n in notes:
        st.write(f"**To {n['to_contact']}** · {time.strftime('%d %b %H:%M', time.localtime(n['ts']))}")
        st.caption(n["message"])
