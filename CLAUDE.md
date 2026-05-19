# CLAUDE.md — DispatchAI Architecture Guide

This file is the authoritative reference for AI assistants and engineers working on DispatchAI.

---

## What is DispatchAI?

DispatchAI is a FastAPI-based backend that acts as a 24/7 AI phone dispatcher for home service trades businesses (HVAC, plumbing, electrical). When a homeowner calls the business number, DispatchAI:

1. Answers the call via Telnyx Call Control API
2. Uses AI-assisted gather to collect structured job data
3. Triages the urgency (emergency / routine / quote)
4. Sends SMS notifications to the business owner and/or on-call tech
5. Logs the call and job ticket to Supabase
6. Sends a confirmation SMS to the caller

---

## Module Responsibilities

### `config.py`
- `Settings` — Pydantic BaseSettings, loads all env vars from `.env`
- `get_business_config(business_id)` — fetches per-tenant config from Supabase (owner phone, tech phone, business hours, greeting script, etc.)

### `telnyx_client.py`
- Async HTTP wrapper around the Telnyx v2 API using `httpx.AsyncClient`
- All call control actions: answer, speak, gather, transcribe, stream, hangup
- SMS sending and phone number provisioning
- Never raises on 4xx — returns structured error dicts

### `webhooks.py`
- FastAPI router mounted at `/webhooks`
- Verifies Ed25519 signatures on every request
- Dispatches to typed async handlers per event type
- Returns `200 OK` immediately; all heavy work runs in background tasks

### `dispatch.py`
- `parse_job_data(gather_result)` — converts Telnyx gather payload to `JobData`
- `triage_urgency(job_data)` — keyword + rule-based urgency classification
- `notify_owner(...)` — formats and sends owner SMS
- `send_tech_dispatch_sms(...)` — formats and sends tech dispatch SMS
- `create_job_ticket(...)` — stub for ServiceTitan / Jobber integration
- `save_to_supabase(...)` — persists call record
- `after_hours_handler(...)` — after-hours voicemail + owner alert flow

### `main.py`
- Creates the FastAPI app with lifespan (startup/shutdown)
- Mounts webhook router
- `/health` — liveness probe
- `/provision-number` — on-demand number provisioning endpoint
- CORS middleware

---

## Webhook Event Flow

```
Caller dials business number
        │
        ▼
Telnyx → POST /webhooks  (event: call.initiated)
        │  answer_call()
        ▼
Telnyx → POST /webhooks  (event: call.answered)
        │  start_ai_assistant() or gather_using_ai()
        ▼
Telnyx → POST /webhooks  (event: call.gather.ended)
        │  parse_job_data() → triage_urgency()
        │  notify_owner() + send_tech_dispatch_sms()
        │  save_to_supabase()
        ▼
Telnyx → POST /webhooks  (event: call.hangup)
        │  log call summary
        │  trigger post-call Hermes workflow (optional)
        ▼
        done
```

---

## Data Model: JobData

```python
@dataclass
class JobData:
    caller_name: str
    caller_phone: str
    address: str
    issue_type: str
    urgency_level: Literal["emergency", "routine", "quote"]
    preferred_time: str
    raw_gather: dict  # original Telnyx payload
```

---

## Supabase Schema (calls table)

```sql
CREATE TABLE calls (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  call_id text UNIQUE NOT NULL,
  business_id text NOT NULL,
  caller_phone text,
  caller_name text,
  address text,
  issue_type text,
  urgency_level text,
  preferred_time text,
  raw_gather jsonb,
  created_at timestamptz DEFAULT now()
);
```

---

## Key Conventions

- All Telnyx API calls are **async** (`httpx.AsyncClient`)
- Webhook handlers return **200 immediately** — business logic runs in `BackgroundTasks`
- Secrets are **never** hardcoded — always loaded from `Settings`
- All errors are logged; webhook handler never raises (Telnyx needs 200)
- Per-tenant config fetched from Supabase `businesses` table keyed by `business_id`

---

## Running Tests

```bash
pytest tests/ -v
```

---

## Deployment

Deployed on Railway via Dockerfile. See `railway.toml` for build/deploy config.
Health check endpoint: `GET /health`
