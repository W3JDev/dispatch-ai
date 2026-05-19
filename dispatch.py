"""
dispatch.py — Job parsing, triage, SMS dispatch, and Supabase persistence for DispatchAI

All async. No external state held in module scope.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Literal

from config import get_settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

UrgencyLevel = Literal["emergency", "routine", "quote"]


@dataclass
class JobData:
    """Structured job/service request captured from caller."""

    caller_name: str
    caller_phone: str
    address: str
    issue_type: str
    urgency_level: UrgencyLevel
    preferred_time: str
    raw_gather: dict[str, Any] = field(default_factory=dict)

    def short_summary(self) -> str:
        """One-liner summary for SMS messages."""
        return (
            f"[{self.urgency_level.upper()}] {self.caller_name} @ {self.address} — "
            f"{self.issue_type} — Preferred: {self.preferred_time}"
        )

    def full_summary(self) -> str:
        """Multi-line summary for owner notifications."""
        return (
            f"📞 New Service Request\n"
            f"Name: {self.caller_name}\n"
            f"Phone: {self.caller_phone}\n"
            f"Address: {self.address}\n"
            f"Issue: {self.issue_type}\n"
            f"Urgency: {self.urgency_level.upper()}\n"
            f"Preferred Time: {self.preferred_time}"
        )


# ---------------------------------------------------------------------------
# Emergency keyword lists
# ---------------------------------------------------------------------------

EMERGENCY_KEYWORDS = [
    # HVAC
    "gas leak", "carbon monoxide", "co alarm", "no heat", "furnace out",
    "heat is out", "no heat at all", "heat not working", "frozen pipes",
    # Plumbing
    "flooding", "flood", "burst pipe", "pipe burst", "sewage backup",
    "sewer backup", "overflowing", "water everywhere", "no water",
    # Electrical
    "sparks", "burning smell", "smoke", "electrical fire", "power out",
    "no power", "breaker sparking", "outlet sparking",
    # General
    "emergency", "urgent", "right now", "immediately", "asap",
]

QUOTE_KEYWORDS = [
    "quote", "estimate", "how much", "price", "cost", "pricing",
    "just looking", "curious", "wondering about cost",
]


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse_job_data(gather_result: dict[str, Any]) -> JobData | None:
    """
    Convert a Telnyx call.gather.ended payload into a JobData instance.

    The gather payload may contain `result` (structured AI gather JSON)
    or `digits` (DTMF gather). We handle both.

    Returns None if required fields are missing.
    """
    # AI-structured gather result arrives under payload.result (dict)
    result: dict[str, Any] = gather_result.get("result", {})

    # If result is a string (sometimes Telnyx returns raw JSON string), parse it
    if isinstance(result, str):
        import json
        try:
            result = json.loads(result)
        except Exception:
            result = {}

    caller_name = result.get("caller_name") or gather_result.get("from_", "") or "Unknown Caller"
    address = result.get("address") or ""
    issue_type = result.get("issue_type") or result.get("issue") or ""
    urgency_level = result.get("urgency_level") or "routine"
    preferred_time = result.get("preferred_time") or result.get("preferred_appointment") or "ASAP"
    caller_phone = gather_result.get("from") or gather_result.get("from_") or ""

    # Validate urgency value
    valid_urgencies: set[UrgencyLevel] = {"emergency", "routine", "quote"}
    if urgency_level not in valid_urgencies:
        urgency_level = "routine"

    if not address and not issue_type:
        logger.warning("parse_job_data: missing address and issue_type in gather result")
        # Return a partial record rather than None — we still want to log the call
        address = "Unknown — caller did not provide"
        issue_type = "Unknown — caller did not provide"

    job = JobData(
        caller_name=str(caller_name).strip(),
        caller_phone=str(caller_phone).strip(),
        address=str(address).strip(),
        issue_type=str(issue_type).strip(),
        urgency_level=urgency_level,  # type: ignore[arg-type]
        preferred_time=str(preferred_time).strip(),
        raw_gather=gather_result,
    )

    logger.info("Parsed job: %s", job.short_summary())
    return job


# ---------------------------------------------------------------------------
# Triage
# ---------------------------------------------------------------------------

def triage_urgency(job_data: JobData) -> UrgencyLevel:
    """
    Classify the urgency of a job based on issue description and caller-stated urgency.

    Priority order:
    1. If caller explicitly said "emergency" → emergency
    2. Keyword scan of issue_type → emergency or quote
    3. Caller-stated urgency_level (from AI gather)
    4. Default → routine
    """
    issue_lower = job_data.issue_type.lower()
    stated = job_data.urgency_level.lower()

    # Hard override: explicit emergency keywords in the issue description
    for kw in EMERGENCY_KEYWORDS:
        if kw in issue_lower:
            logger.info("Triage → emergency (keyword match: %r)", kw)
            return "emergency"

    # Hard override: caller said emergency
    if stated == "emergency":
        logger.info("Triage → emergency (caller stated)")
        return "emergency"

    # Quote keywords
    for kw in QUOTE_KEYWORDS:
        if kw in issue_lower:
            logger.info("Triage → quote (keyword match: %r)", kw)
            return "quote"

    if stated == "quote":
        logger.info("Triage → quote (caller stated)")
        return "quote"

    logger.info("Triage → routine")
    return "routine"


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

async def notify_owner(
    job_data: JobData,
    owner_phone: str,
    owner_name: str,
) -> None:
    """
    Send an SMS to the business owner with a full job summary.
    """
    from telnyx_client import TelnyxClient

    settings = get_settings()
    client = TelnyxClient()

    # Use the TELNYX_FROM_NUMBER setting or fall back to a placeholder
    from_number = getattr(settings, "TELNYX_FROM_NUMBER", None) or "+18005550100"

    message = f"Hi {owner_name},\n\n{job_data.full_summary()}"

    result = await client.send_sms(
        to=owner_phone,
        from_=from_number,
        message=message,
    )

    if result.get("error"):
        logger.error("Failed to send owner SMS to %s: %s", owner_phone, result)
    else:
        logger.info("Owner SMS sent to %s", owner_phone)


async def send_tech_dispatch_sms(
    job_data: JobData,
    tech_phone: str,
) -> None:
    """
    Send a dispatch SMS to the on-call technician.
    """
    from telnyx_client import TelnyxClient

    settings = get_settings()
    client = TelnyxClient()

    from_number = getattr(settings, "TELNYX_FROM_NUMBER", None) or "+18005550100"

    message = (
        f"🚨 DISPATCH — {job_data.urgency_level.upper()}\n"
        f"Customer: {job_data.caller_name} ({job_data.caller_phone})\n"
        f"Address: {job_data.address}\n"
        f"Issue: {job_data.issue_type}\n"
        f"Preferred: {job_data.preferred_time}\n"
        f"Please call customer ASAP."
    )

    result = await client.send_sms(
        to=tech_phone,
        from_=from_number,
        message=message,
    )

    if result.get("error"):
        logger.error("Failed to send tech dispatch SMS to %s: %s", tech_phone, result)
    else:
        logger.info("Tech dispatch SMS sent to %s", tech_phone)


# ---------------------------------------------------------------------------
# Job Ticket (stub — ready for ServiceTitan / Jobber integration)
# ---------------------------------------------------------------------------

async def create_job_ticket(
    job_data: JobData,
    business_config: dict[str, Any],
) -> dict[str, Any]:
    """
    Create a job ticket in the external field service management platform.

    Currently a stub — returns a mock ticket ID.
    Production: integrate with ServiceTitan, Jobber, or Housecall Pro APIs.

    Args:
        job_data: Parsed job data from caller.
        business_config: Per-tenant config dict (from Supabase businesses table).

    Returns:
        dict with ticket_id and platform name.
    """
    platform = business_config.get("fsm_platform", "mock")

    if platform == "servicetitan":
        # TODO: POST to ServiceTitan jobs API
        # https://developer.servicetitan.io/
        logger.info("ServiceTitan integration: stub (not yet implemented)")
        return {"ticket_id": "ST-STUB-001", "platform": "servicetitan", "status": "stub"}

    elif platform == "jobber":
        # TODO: POST to Jobber GraphQL API
        # https://developer.getjobber.com/
        logger.info("Jobber integration: stub (not yet implemented)")
        return {"ticket_id": "JB-STUB-001", "platform": "jobber", "status": "stub"}

    elif platform == "housecall_pro":
        # TODO: POST to Housecall Pro API
        logger.info("Housecall Pro integration: stub (not yet implemented)")
        return {"ticket_id": "HCP-STUB-001", "platform": "housecall_pro", "status": "stub"}

    else:
        # Mock ticket for development / testing
        import uuid
        ticket_id = f"MOCK-{str(uuid.uuid4())[:8].upper()}"
        logger.info("Mock job ticket created: %s", ticket_id)
        return {
            "ticket_id": ticket_id,
            "platform": "mock",
            "status": "created",
            "job": {
                "caller_name": job_data.caller_name,
                "caller_phone": job_data.caller_phone,
                "address": job_data.address,
                "issue_type": job_data.issue_type,
                "urgency_level": job_data.urgency_level,
                "preferred_time": job_data.preferred_time,
            },
        }


# ---------------------------------------------------------------------------
# Supabase persistence
# ---------------------------------------------------------------------------

async def save_to_supabase(
    job_data: JobData,
    call_id: str,
    business_id: str,
) -> dict[str, Any] | None:
    """
    Persist a call record to the Supabase `calls` table.

    Schema expected:
        id, call_id, business_id, caller_phone, caller_name,
        address, issue_type, urgency_level, preferred_time, raw_gather, created_at

    Returns the inserted record or None on error.
    """
    settings = get_settings()

    if not settings.SUPABASE_URL or not settings.SUPABASE_KEY:
        logger.warning("Supabase not configured — skipping persistence")
        return None

    try:
        from supabase import create_client

        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)

        record = {
            "call_id": call_id,
            "business_id": business_id,
            "caller_phone": job_data.caller_phone,
            "caller_name": job_data.caller_name,
            "address": job_data.address,
            "issue_type": job_data.issue_type,
            "urgency_level": job_data.urgency_level,
            "preferred_time": job_data.preferred_time,
            "raw_gather": job_data.raw_gather,
        }

        # Supabase Python client is sync; run in thread pool in production
        response = supabase.table("calls").insert(record).execute()
        logger.info("Saved call %s to Supabase", call_id)
        return response.data[0] if response.data else None

    except ImportError:
        logger.error("supabase package not installed")
        return None
    except Exception as exc:
        logger.error("Failed to save call %s to Supabase: %s", call_id, exc)
        return None


# ---------------------------------------------------------------------------
# After-hours handler
# ---------------------------------------------------------------------------

async def after_hours_handler(
    call_control_id: str,
    job_data: JobData,
) -> None:
    """
    Handle calls received outside business hours.

    Flow:
    1. Speak an after-hours message to the caller.
    2. Start recording (voicemail capture).
    3. Send owner an SMS alert with job summary.
    4. Send caller a confirmation SMS.
    """
    from telnyx_client import TelnyxClient

    settings = get_settings()
    client = TelnyxClient()

    from_number = getattr(settings, "TELNYX_FROM_NUMBER", None) or "+18005550100"
    owner_phone = getattr(settings, "OWNER_PHONE", None)
    owner_name = getattr(settings, "OWNER_NAME", "Business Owner")

    logger.info("After-hours handler for call %s", call_control_id)

    # 1. Greet caller and capture message
    after_hours_message = (
        "Thank you for calling. Our office is currently closed. "
        "Please leave a detailed message after the tone — including your name, "
        "address, and the issue — and we will call you back first thing. "
        "For gas leaks or other life-threatening emergencies, please hang up and "
        "call 911. Leave your message after the beep."
    )
    await client.speak(call_control_id, after_hours_message)

    # 2. Start recording (voicemail)
    await client.start_recording(call_control_id)

    # 3. Alert the owner
    if owner_phone:
        owner_alert = (
            f"⚠️ After-Hours Call\n\n"
            f"{job_data.full_summary()}\n\n"
            f"Voicemail recording will be available in the Telnyx portal."
        )
        client2 = TelnyxClient()
        result = await client2.send_sms(
            to=owner_phone,
            from_=from_number,
            message=owner_alert,
        )
        if result.get("error"):
            logger.error("Failed to send after-hours owner alert: %s", result)
        else:
            logger.info("After-hours owner alert sent to %s", owner_phone)

    # 4. Send confirmation SMS to caller (if phone is known)
    if job_data.caller_phone:
        confirmation = (
            f"Hi {job_data.caller_name}, we received your after-hours message. "
            f"We'll call you back during business hours. "
            f"For emergencies, call 911."
        )
        client3 = TelnyxClient()
        result = await client3.send_sms(
            to=job_data.caller_phone,
            from_=from_number,
            message=confirmation,
        )
        if result.get("error"):
            logger.error("Failed to send caller confirmation SMS: %s", result)
        else:
            logger.info("After-hours caller confirmation SMS sent to %s", job_data.caller_phone)
