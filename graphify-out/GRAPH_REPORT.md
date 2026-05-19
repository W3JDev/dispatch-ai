# Graph Report - dispatch-ai  (2026-05-18)

## Corpus Check
- 7 files · ~9,188 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 153 nodes · 203 edges · 6 communities
- Extraction: 85% EXTRACTED · 15% INFERRED · 0% AMBIGUOUS · INFERRED: 31 edges (avg confidence: 0.75)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Community 0|Community 0]]
- [[_COMMUNITY_Community 1|Community 1]]
- [[_COMMUNITY_Community 2|Community 2]]
- [[_COMMUNITY_Community 3|Community 3]]
- [[_COMMUNITY_Community 4|Community 4]]
- [[_COMMUNITY_Community 5|Community 5]]

## God Nodes (most connected - your core abstractions)
1. `TelnyxClient` - 29 edges
2. `get_settings()` - 17 edges
3. `Settings` - 10 edges
4. `_handle_gather_ended()` - 9 edges
5. `CLAUDE.md — DispatchAI Architecture Guide` - 9 edges
6. `JobData` - 6 edges
7. `notify_owner()` - 6 edges
8. `DispatchAI` - 6 edges
9. `Module Responsibilities` - 6 edges
10. `ProvisionNumberResponse` - 5 edges

## Surprising Connections (you probably didn't know these)
- `verify_telnyx_signature()` --calls--> `get_settings()`  [INFERRED]
  webhooks.py → config.py
- `handle_webhook()` --calls--> `get_settings()`  [INFERRED]
  webhooks.py → config.py
- `_handle_call_initiated()` --calls--> `TelnyxClient`  [INFERRED]
  webhooks.py → telnyx_client.py
- `_handle_call_answered()` --calls--> `TelnyxClient`  [INFERRED]
  webhooks.py → telnyx_client.py
- `_handle_gather_ended()` --calls--> `get_settings()`  [INFERRED]
  webhooks.py → config.py

## Communities (6 total, 0 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.08
Nodes (18): telnyx_client.py — Async Telnyx API wrapper for DispatchAI  All methods use http, Start a Telnyx AI Assistant on an active call.          POST /v2/calls/{call_con, Use AI-assisted gather to collect structured data from caller.          POST /v2, Start real-time transcription on an active call.          POST /v2/calls/{call_c, Start audio streaming to a WebSocket endpoint.          POST /v2/calls/{call_con, Stop audio streaming.          POST /v2/calls/{call_control_id}/actions/streamin, Hang up an active call.          POST /v2/calls/{call_control_id}/actions/hangup, Async HTTP client wrapper for the Telnyx v2 API.      Usage:         client = Te (+10 more)

### Community 1 - "Community 1"
Cohesion: 0.08
Nodes (23): BaseModel, BaseSettings, configure_logging(), get_business_config(), get_settings(), config.py — Pydantic Settings and business config loader for DispatchAI  Usage:, Return a cached Settings instance.      Using lru_cache ensures we only read the, Load per-tenant business configuration from Supabase.      Returns a dict with k (+15 more)

### Community 2 - "Community 2"
Cohesion: 0.10
Nodes (24): after_hours_handler(), create_job_ticket(), JobData, notify_owner(), parse_job_data(), dispatch.py — Job parsing, triage, SMS dispatch, and Supabase persistence for Di, Classify the urgency of a job based on issue description and caller-stated urgen, Send an SMS to the business owner with a full job summary. (+16 more)

### Community 3 - "Community 3"
Cohesion: 0.09
Nodes (23): _handle_call_hangup(), _handle_call_initiated(), _handle_message_finalized(), _handle_message_received(), _handle_recording_saved(), _handle_transcription(), handle_webhook(), webhooks.py — Telnyx webhook handler for DispatchAI  Handles all inbound Telnyx (+15 more)

### Community 4 - "Community 4"
Cohesion: 0.11
Nodes (17): CLAUDE.md — DispatchAI Architecture Guide, code:block1 (Caller dials business number), code:python (@dataclass), code:bash (pytest tests/ -v), `config.py`, Data Model: JobData, Deployment, `dispatch.py` (+9 more)

### Community 5 - "Community 5"
Cohesion: 0.12
Nodes (15): 1. Clone & install, 2. Configure environment, 3. Run locally, code:block1 (dispatch-ai/), code:bash (git clone <repo>), code:bash (cp .env.example .env), code:bash (uvicorn main:app --reload --port 8000), code:bash (ngrok http 8000) (+7 more)

## Knowledge Gaps
- **19 isolated node(s):** `Features`, `code:block1 (dispatch-ai/)`, `code:bash (git clone <repo>)`, `code:bash (cp .env.example .env)`, `code:bash (uvicorn main:app --reload --port 8000)` (+14 more)
  These have ≤1 connection - possible missing edges or undocumented components.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TelnyxClient` connect `Community 0` to `Community 1`, `Community 2`, `Community 3`?**
  _High betweenness centrality (0.317) - this node is a cross-community bridge._
- **Why does `get_settings()` connect `Community 1` to `Community 2`, `Community 3`?**
  _High betweenness centrality (0.176) - this node is a cross-community bridge._
- **Why does `_handle_gather_ended()` connect `Community 2` to `Community 0`, `Community 1`, `Community 3`?**
  _High betweenness centrality (0.119) - this node is a cross-community bridge._
- **Are the 10 inferred relationships involving `TelnyxClient` (e.g. with `ProvisionNumberRequest` and `ProvisionNumberResponse`) actually correct?**
  _`TelnyxClient` has 10 INFERRED edges - model-reasoned connections that need verification._
- **Are the 13 inferred relationships involving `get_settings()` (e.g. with `verify_telnyx_signature()` and `handle_webhook()`) actually correct?**
  _`get_settings()` has 13 INFERRED edges - model-reasoned connections that need verification._
- **Are the 2 inferred relationships involving `Settings` (e.g. with `ProvisionNumberRequest` and `ProvisionNumberResponse`) actually correct?**
  _`Settings` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Are the 7 inferred relationships involving `_handle_gather_ended()` (e.g. with `parse_job_data()` and `triage_urgency()`) actually correct?**
  _`_handle_gather_ended()` has 7 INFERRED edges - model-reasoned connections that need verification._