"""
webhooks.py — Telnyx webhook handler for DispatchAI

Handles all inbound Telnyx events with Ed25519 signature verification.
Returns 200 immediately; all business logic runs in BackgroundTasks.
"""

import hashlib
import hmac
import json
import logging
import time
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.exceptions import InvalidSignature
import base64

from config import get_settings
from dispatch import (
    after_hours_handler,
    notify_owner,
    parse_job_data,
    save_to_supabase,
    send_tech_dispatch_sms,
    triage_urgency,
)
from telnyx_client import TelnyxClient

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Signature verification
# ---------------------------------------------------------------------------

def verify_telnyx_signature(
    payload: bytes,
    signature_b64: str,
    timestamp: str,
    tolerance_seconds: int = 300,
) -> bool:
    """
    Verify Telnyx Ed25519 webhook signature.

    Telnyx signs: timestamp + "|" + raw_body
    Public key is the TELNYX_PUBLIC_KEY env var (base64-encoded Ed25519 key).
    """
    settings = get_settings()

    # Reject stale timestamps
    try:
        ts = int(timestamp)
        if abs(time.time() - ts) > tolerance_seconds:
            logger.warning("Telnyx webhook timestamp too old: %s", timestamp)
            return False
    except (ValueError, TypeError):
        logger.warning("Invalid Telnyx-Timestamp header: %s", timestamp)
        return False

    signed_payload = f"{timestamp}|".encode() + payload

    try:
        # The public key from Telnyx is a base64-encoded raw Ed25519 public key (32 bytes)
        pub_key_bytes = base64.b64decode(settings.TELNYX_PUBLIC_KEY)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        public_key = Ed25519PublicKey.from_public_bytes(pub_key_bytes)
        sig_bytes = base64.b64decode(signature_b64)
        public_key.verify(sig_bytes, signed_payload)
        return True
    except (InvalidSignature, Exception) as exc:
        logger.warning("Telnyx signature verification failed: %s", exc)
        return False


# ---------------------------------------------------------------------------
# Main webhook route
# ---------------------------------------------------------------------------

@router.post("/webhooks")
async def handle_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    telnyx_signature_ed25519: str = Header(None, alias="telnyx-signature-ed25519"),
    telnyx_timestamp: str = Header(None, alias="telnyx-timestamp"),
):
    """
    Primary Telnyx webhook endpoint.

    Verifies signature, parses event type, and dispatches to the
    appropriate async handler via BackgroundTasks.
    """
    raw_body = await request.body()

    # --- Signature verification ---
    settings = get_settings()
    if settings.TELNYX_PUBLIC_KEY:
        if not telnyx_signature_ed25519 or not telnyx_timestamp:
            raise HTTPException(status_code=400, detail="Missing Telnyx signature headers")
        if not verify_telnyx_signature(raw_body, telnyx_signature_ed25519, telnyx_timestamp):
            raise HTTPException(status_code=403, detail="Invalid Telnyx signature")
    else:
        logger.warning("TELNYX_PUBLIC_KEY not set — skipping signature verification")

    # --- Parse event ---
    try:
        event = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    event_type = event.get("data", {}).get("event_type", "")
    payload = event.get("data", {}).get("payload", {})

    logger.info("Received Telnyx event: %s", event_type)

    # --- Dispatch to handler ---
    handler_map = {
        "call.initiated": _handle_call_initiated,
        "call.answered": _handle_call_answered,
        "call.hangup": _handle_call_hangup,
        "call.gather.ended": _handle_gather_ended,
        "call.transcription": _handle_transcription,
        "call.recording.saved": _handle_recording_saved,
        "message.received": _handle_message_received,
        "message.finalized": _handle_message_finalized,
    }

    handler = handler_map.get(event_type)
    if handler:
        background_tasks.add_task(handler, payload)
    else:
        logger.info("Unhandled event type: %s", event_type)

    # Always return 200 immediately
    return {"received": True}


# ---------------------------------------------------------------------------
# Event handlers (all async, run in background)
# ---------------------------------------------------------------------------

async def _handle_call_initiated(payload: dict[str, Any]) -> None:
    """
    call.initiated — Answer the incoming call immediately.
    """
    call_control_id = payload.get("call_control_id")
    call_leg_id = payload.get("call_leg_id")
    from_ = payload.get("from", "unknown")
    to = payload.get("to", "unknown")

    logger.info("Call initiated: from=%s to=%s call_control_id=%s", from_, to, call_control_id)

    if not call_control_id:
        logger.error("call.initiated missing call_control_id")
        return

    client = TelnyxClient()
    result = await client.answer_call(call_control_id)
    if result.get("error"):
        logger.error("Failed to answer call %s: %s", call_control_id, result)
    else:
        logger.info("Answered call %s", call_control_id)


async def _handle_call_answered(payload: dict[str, Any]) -> None:
    """
    call.answered — Start AI assistant or gather flow.
    """
    call_control_id = payload.get("call_control_id")
    from_ = payload.get("from", "unknown")

    logger.info("Call answered: call_control_id=%s from=%s", call_control_id, from_)

    if not call_control_id:
        logger.error("call.answered missing call_control_id")
        return

    settings = get_settings()
    client = TelnyxClient()

    # Greeting and structured gather
    greeting = (
        "Thank you for calling. I'm an AI assistant and I'll help get a technician "
        "scheduled for you. Could you please tell me: your name, the address where "
        "service is needed, what the issue is, how urgent it feels, and your preferred "
        "appointment time?"
    )

    parameters_schema = {
        "type": "object",
        "properties": {
            "caller_name": {"type": "string", "description": "Full name of the caller"},
            "address": {"type": "string", "description": "Service address"},
            "issue_type": {"type": "string", "description": "Description of the problem"},
            "urgency_level": {
                "type": "string",
                "enum": ["emergency", "routine", "quote"],
                "description": "Urgency: emergency (immediate), routine (scheduled), quote (pricing only)",
            },
            "preferred_time": {"type": "string", "description": "Preferred appointment time or window"},
        },
        "required": ["caller_name", "address", "issue_type"],
    }

    result = await client.gather_using_ai(call_control_id, greeting, parameters_schema)
    if result.get("error"):
        logger.error("Failed to start gather on call %s: %s", call_control_id, result)
        # Fallback: speak a message and hang up gracefully
        await client.speak(
            call_control_id,
            "I'm sorry, I'm having technical difficulties. Please call back shortly.",
        )


async def _handle_gather_ended(payload: dict[str, Any]) -> None:
    """
    call.gather.ended — Extract job data, triage, dispatch notifications.
    """
    call_control_id = payload.get("call_control_id")
    call_leg_id = payload.get("call_leg_id")
    status = payload.get("status")  # "valid" | "no_input" | "call_hangup" etc.

    logger.info(
        "Gather ended: call_control_id=%s status=%s", call_control_id, status
    )

    if status != "valid":
        logger.warning("Gather ended with non-valid status: %s", status)
        return

    # Parse structured job data from the gather result
    job_data = parse_job_data(payload)
    if not job_data:
        logger.error("Failed to parse job data from gather payload")
        return

    # Triage urgency
    urgency = triage_urgency(job_data)
    job_data.urgency_level = urgency
    logger.info("Job triaged as: %s for %s", urgency, job_data.caller_phone)

    settings = get_settings()

    # Notify business owner via SMS
    # In production, fetch owner_phone from Supabase businesses table
    owner_phone = getattr(settings, "OWNER_PHONE", None)
    owner_name = getattr(settings, "OWNER_NAME", "Business Owner")
    if owner_phone:
        await notify_owner(job_data, owner_phone, owner_name)

    # Dispatch SMS to on-call tech for emergencies
    tech_phone = getattr(settings, "TECH_PHONE", None)
    if tech_phone and urgency == "emergency":
        await send_tech_dispatch_sms(job_data, tech_phone)

    # Save to Supabase
    business_id = getattr(settings, "DEFAULT_BUSINESS_ID", "default")
    call_id = call_leg_id or call_control_id
    await save_to_supabase(job_data, call_id, business_id)

    # Confirm to caller
    client = TelnyxClient()
    if urgency == "emergency":
        confirmation = (
            f"Thank you {job_data.caller_name}. We've received your emergency request "
            f"and a technician will contact you shortly. You'll also receive a text "
            f"message confirmation."
        )
    else:
        confirmation = (
            f"Thank you {job_data.caller_name}. We've logged your service request "
            f"and someone will follow up to confirm your appointment. Have a great day!"
        )
    await client.speak(call_control_id, confirmation)


async def _handle_call_hangup(payload: dict[str, Any]) -> None:
    """
    call.hangup — Log call summary; trigger post-call workflow if needed.
    """
    call_control_id = payload.get("call_control_id")
    call_leg_id = payload.get("call_leg_id")
    hangup_cause = payload.get("hangup_cause", "unknown")
    start_time = payload.get("start_time")
    end_time = payload.get("end_time")

    logger.info(
        "Call hangup: call_control_id=%s cause=%s start=%s end=%s",
        call_control_id,
        hangup_cause,
        start_time,
        end_time,
    )

    # TODO: Trigger post-call Hermes AI workflow (summarization, follow-up scheduling)
    # e.g. await hermes_client.post_call_workflow(call_leg_id)


async def _handle_transcription(payload: dict[str, Any]) -> None:
    """
    call.transcription — Real-time transcription chunks.
    """
    call_control_id = payload.get("call_control_id")
    transcription_data = payload.get("transcription_data", {})
    transcript = transcription_data.get("transcript", "")

    logger.debug("Transcription [%s]: %s", call_control_id, transcript)

    # TODO: Stream transcript to Hermes for real-time AI processing
    # TODO: Detect keywords (e.g. "gas leak", "flooding") for immediate escalation


async def _handle_recording_saved(payload: dict[str, Any]) -> None:
    """
    call.recording.saved — Recording URL is available.
    """
    call_control_id = payload.get("call_control_id")
    recording_url = payload.get("recording_url")
    recording_id = payload.get("recording_id")

    logger.info(
        "Recording saved: call_control_id=%s recording_id=%s url=%s",
        call_control_id,
        recording_id,
        recording_url,
    )

    # TODO: Trigger transcription job or store URL in Supabase


async def _handle_message_received(payload: dict[str, Any]) -> None:
    """
    message.received — Inbound SMS received.
    """
    message_id = payload.get("id")
    from_ = payload.get("from", {}).get("phone_number", "unknown")
    to = payload.get("to", [{}])[0].get("phone_number", "unknown") if payload.get("to") else "unknown"
    text = payload.get("text", "")

    logger.info("SMS received: from=%s to=%s text=%r message_id=%s", from_, to, text, message_id)

    # TODO: Parse SMS commands (e.g. "CONFIRM", "CANCEL", "EMERGENCY")
    # TODO: Route to Hermes for NLP response


async def _handle_message_finalized(payload: dict[str, Any]) -> None:
    """
    message.finalized — Outbound SMS delivery confirmed/failed.
    """
    message_id = payload.get("id")
    status = payload.get("to", [{}])[0].get("status", "unknown") if payload.get("to") else "unknown"

    logger.info("SMS finalized: message_id=%s status=%s", message_id, status)
