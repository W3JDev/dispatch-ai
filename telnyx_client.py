"""
telnyx_client.py — Async Telnyx API wrapper for DispatchAI

All methods use httpx.AsyncClient with Bearer token auth.
Never raises on 4xx/5xx — returns structured result dicts.
Base URL: https://api.telnyx.com/v2
"""

import logging
from typing import Any

import httpx

from config import get_settings

logger = logging.getLogger(__name__)

TELNYX_BASE_URL = "https://api.telnyx.com/v2"


class TelnyxClient:
    """
    Async HTTP client wrapper for the Telnyx v2 API.

    Usage:
        client = TelnyxClient()
        result = await client.answer_call(call_control_id)
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.TELNYX_API_KEY
        self._connection_id = settings.TELNYX_CONNECTION_ID
        self._base_url = TELNYX_BASE_URL

    def _get_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def _post(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        Perform an async POST to the Telnyx API.
        Returns the parsed JSON response or an error dict.
        """
        url = f"{self._base_url}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(url, json=body or {}, headers=self._get_headers())
                if response.status_code >= 400:
                    logger.error(
                        "Telnyx API error %s on POST %s: %s",
                        response.status_code,
                        path,
                        response.text,
                    )
                    return {"error": True, "status_code": response.status_code, "body": response.text}
                return response.json()
            except httpx.RequestError as exc:
                logger.error("Telnyx request error on POST %s: %s", path, exc)
                return {"error": True, "exception": str(exc)}

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        Perform an async GET to the Telnyx API.
        """
        url = f"{self._base_url}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(url, params=params, headers=self._get_headers())
                if response.status_code >= 400:
                    logger.error(
                        "Telnyx API error %s on GET %s: %s",
                        response.status_code,
                        path,
                        response.text,
                    )
                    return {"error": True, "status_code": response.status_code, "body": response.text}
                return response.json()
            except httpx.RequestError as exc:
                logger.error("Telnyx request error on GET %s: %s", path, exc)
                return {"error": True, "exception": str(exc)}

    # -----------------------------------------------------------------------
    # Call Control Actions
    # -----------------------------------------------------------------------

    async def answer_call(self, call_control_id: str) -> dict[str, Any]:
        """
        Answer an inbound call.

        POST /v2/calls/{call_control_id}/actions/answer
        """
        path = f"/calls/{call_control_id}/actions/answer"
        body: dict[str, Any] = {}
        if self._connection_id:
            body["client_state"] = ""  # optional caller state passthrough

        logger.info("Answering call: %s", call_control_id)
        return await self._post(path, body)

    async def start_ai_assistant(
        self,
        call_control_id: str,
        assistant_id: str,
        extra_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Start a Telnyx AI Assistant on an active call.

        POST /v2/calls/{call_control_id}/actions/ai_assistant_start
        """
        path = f"/calls/{call_control_id}/actions/ai_assistant_start"
        body: dict[str, Any] = {
            "assistant_id": assistant_id,
        }
        if extra_config:
            body.update(extra_config)

        logger.info("Starting AI assistant %s on call %s", assistant_id, call_control_id)
        return await self._post(path, body)

    async def gather_using_ai(
        self,
        call_control_id: str,
        greeting: str,
        parameters_schema: dict[str, Any],
        voice: str = "Polly.Joanna",
        language: str = "en-US",
    ) -> dict[str, Any]:
        """
        Use AI-assisted gather to collect structured data from caller.

        POST /v2/calls/{call_control_id}/actions/gather_using_ai
        Speaks greeting, listens, and returns structured JSON per schema.
        """
        path = f"/calls/{call_control_id}/actions/gather_using_ai"
        body: dict[str, Any] = {
            "greeting": greeting,
            "parameters": parameters_schema,
            "voice": voice,
            "language": language,
            "minimum_silence_ms": 1000,
            "no_input_timeout_ms": 10000,
        }

        logger.info("Starting AI gather on call %s", call_control_id)
        return await self._post(path, body)

    async def start_transcription(
        self,
        call_control_id: str,
        engine: str = "Deepgram",
        language: str = "en",
    ) -> dict[str, Any]:
        """
        Start real-time transcription on an active call.

        POST /v2/calls/{call_control_id}/actions/transcription_start
        """
        path = f"/calls/{call_control_id}/actions/transcription_start"
        body: dict[str, Any] = {
            "transcription_engine": engine,
            "language": language,
        }

        logger.info("Starting transcription (engine=%s) on call %s", engine, call_control_id)
        return await self._post(path, body)

    async def start_streaming(
        self,
        call_control_id: str,
        stream_url: str,
        codec: str = "L16",
        track: str = "inbound_track",
    ) -> dict[str, Any]:
        """
        Start audio streaming to a WebSocket endpoint.

        POST /v2/calls/{call_control_id}/actions/streaming_start
        """
        path = f"/calls/{call_control_id}/actions/streaming_start"
        body: dict[str, Any] = {
            "stream_url": stream_url,
            "stream_track": track,
            "codec": codec,
        }

        logger.info("Starting stream to %s on call %s", stream_url, call_control_id)
        return await self._post(path, body)

    async def stop_streaming(self, call_control_id: str) -> dict[str, Any]:
        """
        Stop audio streaming.

        POST /v2/calls/{call_control_id}/actions/streaming_stop
        """
        path = f"/calls/{call_control_id}/actions/streaming_stop"
        logger.info("Stopping stream on call %s", call_control_id)
        return await self._post(path, {})

    async def hang_up(self, call_control_id: str) -> dict[str, Any]:
        """
        Hang up an active call.

        POST /v2/calls/{call_control_id}/actions/hangup
        """
        path = f"/calls/{call_control_id}/actions/hangup"
        logger.info("Hanging up call %s", call_control_id)
        return await self._post(path, {})

    async def speak(
        self,
        call_control_id: str,
        text: str,
        voice: str = "Polly.Joanna",
        language: str = "en-US",
    ) -> dict[str, Any]:
        """
        Speak text-to-speech on an active call.

        POST /v2/calls/{call_control_id}/actions/speak
        """
        path = f"/calls/{call_control_id}/actions/speak"
        body: dict[str, Any] = {
            "payload": text,
            "payload_type": "text",
            "voice": voice,
            "language": language,
        }

        logger.info("Speaking on call %s: %r", call_control_id, text[:80])
        return await self._post(path, body)

    async def gather_using_speak(
        self,
        call_control_id: str,
        text: str,
        valid_digits: str = "0123456789#*",
        max_digits: int = 1,
        voice: str = "Polly.Joanna",
    ) -> dict[str, Any]:
        """
        Speak a prompt and collect DTMF digits.

        POST /v2/calls/{call_control_id}/actions/gather_using_speak
        """
        path = f"/calls/{call_control_id}/actions/gather_using_speak"
        body: dict[str, Any] = {
            "payload": text,
            "payload_type": "text",
            "voice": voice,
            "valid_digits": valid_digits,
            "max_digits": max_digits,
            "timeout_millis": 10000,
        }
        return await self._post(path, body)

    async def start_recording(
        self,
        call_control_id: str,
        format_: str = "mp3",
        channels: str = "single",
    ) -> dict[str, Any]:
        """
        Start recording an active call.

        POST /v2/calls/{call_control_id}/actions/record_start
        """
        path = f"/calls/{call_control_id}/actions/record_start"
        body: dict[str, Any] = {
            "format": format_,
            "channels": channels,
        }
        logger.info("Starting recording on call %s", call_control_id)
        return await self._post(path, body)

    # -----------------------------------------------------------------------
    # Messaging
    # -----------------------------------------------------------------------

    async def send_sms(
        self,
        to: str,
        from_: str,
        message: str,
        messaging_profile_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Send an SMS message via Telnyx.

        POST /v2/messages
        """
        body: dict[str, Any] = {
            "from": from_,
            "to": to,
            "text": message,
            "type": "SMS",
        }
        if messaging_profile_id:
            body["messaging_profile_id"] = messaging_profile_id

        logger.info("Sending SMS from=%s to=%s: %r", from_, to, message[:80])
        return await self._post("/messages", body)

    # -----------------------------------------------------------------------
    # Number Provisioning
    # -----------------------------------------------------------------------

    async def search_available_numbers(
        self,
        area_code: str,
        features: list[str] | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        """
        Search for available phone numbers.

        GET /v2/available_phone_numbers
        """
        params: dict[str, Any] = {
            "filter[national_destination_code]": area_code,
            "filter[limit]": limit,
            "filter[country_code]": "US",
        }
        if features:
            params["filter[features][]"] = features

        logger.info("Searching available numbers in area code %s", area_code)
        return await self._get("/available_phone_numbers", params)

    async def provision_number(
        self,
        area_code: str,
        features: list[str] | None = None,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Search for and provision a phone number in the given area code.

        1. GET /v2/available_phone_numbers (search)
        2. POST /v2/phone_numbers (order)
        """
        features = features or ["voice", "sms"]
        connection_id = connection_id or self._connection_id

        # Step 1: Find an available number
        search_result = await self.search_available_numbers(area_code, features)
        if search_result.get("error"):
            return search_result

        numbers = search_result.get("data", [])
        if not numbers:
            logger.error("No available numbers found in area code %s", area_code)
            return {"error": True, "detail": f"No available numbers in area code {area_code}"}

        phone_number = numbers[0].get("phone_number")
        if not phone_number:
            return {"error": True, "detail": "Could not extract phone_number from search result"}

        # Step 2: Order the number
        body: dict[str, Any] = {
            "phone_numbers": [{"phone_number": phone_number}],
        }
        if connection_id:
            body["connection_id"] = connection_id

        logger.info("Provisioning number %s (area_code=%s)", phone_number, area_code)
        return await self._post("/phone_numbers", body)
