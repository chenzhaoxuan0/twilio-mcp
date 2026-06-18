"""Twilio REST API tools for Dedalus MCP.

Official API reference:
- Messaging: https://www.twilio.com/docs/messaging/api/message-resource
- Voice calls: https://www.twilio.com/docs/voice/api/call-resource
- Incoming phone numbers: https://www.twilio.com/docs/phone-numbers/api/incomingphonenumber-resource
- Lookup: https://www.twilio.com/docs/lookup/v2-api
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any
from urllib.parse import urlencode

from mcp.types import TextContent

from dedalus_mcp import HttpMethod, HttpRequest, get_context, tool
from dedalus_mcp.auth import Connection, SecretKeys
from dedalus_mcp.types import ToolAnnotations

twilio_rest_connection = Connection(
    name="twilio_rest",
    secrets=SecretKeys(token="TWILIO_BASIC_AUTH"),
    base_url="https://api.twilio.com",
    auth_header_format="Basic {api_key}",
)

twilio_lookup_connection = Connection(
    name="twilio_lookup",
    secrets=SecretKeys(token="TWILIO_BASIC_AUTH"),
    base_url="https://lookups.twilio.com",
    auth_header_format="Basic {api_key}",
)

twilio_connections = [twilio_rest_connection, twilio_lookup_connection]

TwilioResult = list[TextContent]


def _json_text(payload: Any) -> TwilioResult:
    return [TextContent(type="text", text=json.dumps(payload, indent=2, ensure_ascii=False))]


def _account_sid() -> str:
    return os.getenv("TWILIO_ACCOUNT_SID", "").strip()


def _basic_auth() -> str:
    configured = os.getenv("TWILIO_BASIC_AUTH", "").strip()
    if configured:
        return configured
    sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    if sid and token:
        return base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
    return ""


async def _request(
    method: HttpMethod,
    path: str,
    body: dict[str, Any] | None = None,
    *,
    use_lookup_host: bool = False,
) -> TwilioResult:
    if not _account_sid() and not use_lookup_host:
        return _json_text({"success": False, "error": "TWILIO_ACCOUNT_SID is required for Twilio REST API paths."})
    if not _basic_auth():
        return _json_text(
            {
                "success": False,
                "error": "TWILIO_BASIC_AUTH or both TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN are required.",
            }
        )
    ctx = get_context()
    final_path = path
    headers = {"Accept": "application/json"}
    request_body: str | None = None
    if body is not None:
        request_body = urlencode({key: value for key, value in body.items() if value is not None})
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    connection = twilio_lookup_connection if use_lookup_host else twilio_rest_connection
    resp = await ctx.dispatch(
        connection,
        HttpRequest(method=method, path=final_path, body=request_body, headers=headers),
    )
    if not resp.success:
        return _json_text({"success": False, "error": resp.error.message if resp.error else "Dispatch failed"})
    if resp.response is None:
        return _json_text({"success": False, "error": "No response returned by dispatch"})
    return _json_text({"success": 200 <= resp.response.status < 300, "status": resp.response.status, "data": resp.response.body})


@tool(
    description=(
        "Send an SMS or MMS through Twilio. This contacts a real phone number and can cost money; "
        "confirm from_number, to_number, and body before use."
    ),
    tags=["messages", "write", "cost", "user-visible"],
    annotations=ToolAnnotations(readOnlyHint=False),
)
async def send_sms(from_number: str, to_number: str, body: str, media_url: str = "") -> TwilioResult:
    """Create a Twilio message."""
    payload: dict[str, Any] = {"From": from_number, "To": to_number, "Body": body}
    if media_url:
        payload["MediaUrl"] = media_url
    return await _request(HttpMethod.POST, f"/2010-04-01/Accounts/{_account_sid()}/Messages.json", payload)


@tool(
    description="List Twilio messages for the account. Optional filters include to_number, from_number, and date_sent YYYY-MM-DD.",
    tags=["messages", "read"],
    annotations=ToolAnnotations(readOnlyHint=True),
)
async def list_messages(to_number: str = "", from_number: str = "", date_sent: str = "", page_size: int = 20) -> TwilioResult:
    """List messages."""
    params: dict[str, Any] = {"PageSize": min(max(page_size, 1), 100)}
    if to_number:
        params["To"] = to_number
    if from_number:
        params["From"] = from_number
    if date_sent:
        params["DateSent"] = date_sent
    return await _request(HttpMethod.GET, f"/2010-04-01/Accounts/{_account_sid()}/Messages.json?{urlencode(params)}")


@tool(
    description="Get one Twilio message by Message SID.",
    tags=["messages", "read"],
    annotations=ToolAnnotations(readOnlyHint=True),
)
async def get_message(message_sid: str) -> TwilioResult:
    """Fetch a message."""
    return await _request(HttpMethod.GET, f"/2010-04-01/Accounts/{_account_sid()}/Messages/{message_sid}.json")


@tool(
    description=(
        "Make a Twilio voice call. This contacts a real phone number and can cost money; "
        "the url must return valid TwiML instructions."
    ),
    tags=["calls", "write", "cost", "user-visible"],
    annotations=ToolAnnotations(readOnlyHint=False),
)
async def make_call(from_number: str, to_number: str, url: str, status_callback: str = "") -> TwilioResult:
    """Create an outbound call."""
    payload: dict[str, Any] = {"From": from_number, "To": to_number, "Url": url}
    if status_callback:
        payload["StatusCallback"] = status_callback
    return await _request(HttpMethod.POST, f"/2010-04-01/Accounts/{_account_sid()}/Calls.json", payload)


@tool(
    description="List incoming Twilio phone numbers on the account.",
    tags=["phone-numbers", "read"],
    annotations=ToolAnnotations(readOnlyHint=True),
)
async def list_phone_numbers(phone_number: str = "", friendly_name: str = "", page_size: int = 20) -> TwilioResult:
    """List incoming phone numbers."""
    params: dict[str, Any] = {"PageSize": min(max(page_size, 1), 100)}
    if phone_number:
        params["PhoneNumber"] = phone_number
    if friendly_name:
        params["FriendlyName"] = friendly_name
    return await _request(HttpMethod.GET, f"/2010-04-01/Accounts/{_account_sid()}/IncomingPhoneNumbers.json?{urlencode(params)}")


@tool(
    description=(
        "Lookup a phone number with Twilio Lookup v2. This may incur Twilio Lookup charges depending on requested fields."
    ),
    tags=["lookup", "read", "cost"],
    annotations=ToolAnnotations(readOnlyHint=True),
)
async def lookup_phone_number(phone_number: str, fields: str = "") -> TwilioResult:
    """Lookup a phone number."""
    params = f"?Fields={fields}" if fields else ""
    return await _request(HttpMethod.GET, f"/v2/PhoneNumbers/{phone_number}{params}", use_lookup_host=True)


twilio_tools = [
    send_sms,
    list_messages,
    get_message,
    make_call,
    list_phone_numbers,
    lookup_phone_number,
]
