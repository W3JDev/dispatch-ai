# DispatchAI

**24/7 AI Phone Dispatcher for Home Service Trades**

DispatchAI handles inbound calls for HVAC, plumbing, electrical, and other home service businesses — automatically triaging urgency, capturing job details, notifying owners/techs via SMS, and logging everything to Supabase.

---

## Features

- **Inbound call handling** via Telnyx Voice API (TeXML / Call Control)
- **AI-assisted gather** — collects address, issue type, urgency, preferred time, caller name
- **Automatic triage** — classifies calls as `emergency`, `routine`, or `quote`
- **SMS dispatch** — notifies business owner and on-call technician
- **Supabase logging** — every call and job ticket persisted
- **Stripe** — billing hooks ready for SaaS metering
- **Railway deployment** — single Dockerfile, zero-config deploy

---

## Project Structure

```
dispatch-ai/
├── main.py           # FastAPI app entry point, routes, lifespan
├── webhooks.py       # Telnyx webhook handler (all event types)
├── telnyx_client.py  # Async Telnyx API wrapper (httpx)
├── dispatch.py       # Job parsing, triage, SMS dispatch, Supabase
├── config.py         # Pydantic Settings, env loading, business config
├── requirements.txt
├── Dockerfile
├── railway.toml
├── .env.example
├── CLAUDE.md
└── README.md
```

---

## Setup

### 1. Clone & install

```bash
git clone <repo>
cd dispatch-ai
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in all values in .env
```

### 3. Run locally

```bash
uvicorn main:app --reload --port 8000
```

Expose via ngrok for Telnyx webhooks:
```bash
ngrok http 8000
# Set webhook URL in Telnyx portal: https://<ngrok>/webhooks
```

---

## Deployment (Railway)

```bash
railway login
railway init
railway up
```

Set all env vars in the Railway dashboard.

---

## Environment Variables

| Variable | Description |
|---|---|
| `TELNYX_API_KEY` | Telnyx API key (v2) |
| `TELNYX_CONNECTION_ID` | Telnyx TeXML/Call Control connection ID |
| `TELNYX_PUBLIC_KEY` | Ed25519 public key for webhook verification |
| `STRIPE_SECRET_KEY` | Stripe secret key for billing |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_KEY` | Supabase anon or service role key |
| `HERMES_WEBHOOK_SECRET` | Shared secret for Hermes AI callbacks |
| `PORT` | Server port (default: 8000) |
