# 🕵️ Lost & Found Detective

An AI-powered Lost & Found platform that autonomously matches lost and found items, verifies ownership, notifies users, and coordinates handover through an agentic workflow.

## How it works

```
Report item ──► Vision agent (Gemini) describes photo
            ──► Embedding of title + description + AI description
            ──► Matcher agent: score = 0.6·semantic + 0.2·time + 0.2·location
            ──► Verifier agent: generates private ownership questions
            ──► Notifier agent: in-app + optional email
            ──► Verifier agent judges answers ──► Handover agent connects both parties
```

| Agent | File | Job |
|---|---|---|
| Matcher | `src/matcher.py` | Finds candidates using image/text, time, and location signals |
| Verifier | `src/agents.py` | Writes questions only the true owner can answer; judges responses |
| Notifier | `src/notify.py` | Alerts users (in-app, optional Gmail SMTP) |
| Handover | `src/agents.py` | Shares contact details after verification and closes the case |

## Setup

```bash
git clone <this-repo> && cd lost-found-detective
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                              # add your free Gemini API key
streamlit run app.py
```

Get a free key at https://aistudio.google.com/apikey

## Demo in 60 seconds

```bash
python scripts/seed_demo.py     # creates a lost + found pair that match
streamlit run app.py            # open "Verify ownership" tab
```

## Design notes
- **No paid services.** Gemini free tier, SQLite, Streamlit.
- **Lightweight repo.** No model weights or datasets committed; DB and uploads are gitignored.
- **Privacy.** Verification answers are never shown to the claimant; contact details are shared only after verification.

## Roadmap
Claim-attempt rate limiting, image-to-image similarity, map UI, LangGraph orchestration.
