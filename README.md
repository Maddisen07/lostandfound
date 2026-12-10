# 🕵️ Lost & Found Detective

An AI-powered Lost & Found platform that autonomously matches lost and found items across vision, semantic embeddings, time, and location, then proves ownership through a blind verifier agent before exchanging contacts.

## How it works

```
Report item ──► Vision agent (Gemini 3.8 Flash) describes photo
            ──► Embedding (gemini-embedding-001) of title + description + AI description
            ──► Matcher agent: score = 0.6·semantic + 0.2·time + 0.2·location
            ──► Blind Verifier agent: generates private ownership questions
            ──► Notifier agent: in-app + optional Gmail SMTP alert
            ──► Rate-limited Verifier (max 3 attempts) ──► Private Handover agent
```

| Agent / Module | File | Job |
|---|---|---|
| LLM Gateway | `src/llm.py` | Lazy Gemini client (`Interactions API`), vision analysis, JSON schema output, embeddings |
| Matcher | `src/matcher.py` | Multi-signal scoring (`0.6·semantic + 0.2·time + 0.2·location`) & pairwise inspector |
| Verifier | `src/agents.py` | Generates private ownership questions, judges answers, enforces 3-attempt rate limit |
| Notifier | `src/notify.py` | Logs in-app alerts and optional Gmail SMTP emails |
| Handover | `src/agents.py` | Exchanges contact details only after ownership verification and marks items recovered |

## Setup (Local & Vercel)

```bash
git clone https://github.com/Maddisen07/lostandfound.git && cd lostandfound
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                              # add your Gemini API key
uvicorn app:app --reload --port 8501
```

Get a free key at https://aistudio.google.com/apikey.

### Deploying to Vercel
- `app.py` exports a zero-config FastAPI `app` instance and serves `/static` automatically on Vercel's CDN.
- Add `GEMINI_API_KEY` (and optional `GEMINI_MODEL=gemini-3.8-flash`) in **Vercel Project Settings → Environment Variables**.
- On Vercel serverless instances, SQLite and uploads automatically use `/tmp/lostandfound` (click **✨ Quick Demo** in the UI to populate a fresh instance).

## Demo in 60 seconds

1. Open http://localhost:8501 (or your Vercel URL) and click **✨ Load Demo Scenario** (or run `python scripts/seed_demo.py`).
2. Explore **Live Board & Map** (found-item details remain shielded until verified).
3. Open **Verify Ownership** to answer the AI-generated questions for Match #1 and trigger a private handover.
4. Inspect live pairwise signal breakdowns in **AI Match Inspector**.

## Design notes
- **No paid services.** Gemini API, SQLite, FastAPI + vanilla HTML/CSS/JS.
- **Privacy-by-design.** Public boards mask contacts and shield open found-item details; contact info is shared only after verification.
- **Safety & reliability.** Claim-attempt rate limiting (3 attempts max), duplicate-match prevention, and schema-migrated SQLite storage.
