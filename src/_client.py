"""Client smoke test for the deployed Twilio MCP server."""

from __future__ import annotations

import asyncio
import base64
import os

from dotenv import load_dotenv

load_dotenv()

from dedalus_labs import AsyncDedalus, DedalusRunner  # noqa: E402
from dedalus_mcp.auth import SecretValues  # noqa: E402
from dedalus_mcp.client import MCPClient  # noqa: E402

from twilio_tools import twilio_lookup_connection, twilio_rest_connection  # noqa: E402


def twilio_basic_auth() -> str:
    configured = os.getenv("TWILIO_BASIC_AUTH", "")
    if configured:
        return configured
    sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    token = os.getenv("TWILIO_AUTH_TOKEN", "")
    if sid and token:
        return base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
    return ""


async def run_direct() -> None:
    url = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8080/mcp")
    client = await MCPClient.connect(url)
    try:
        from_number = os.getenv("TWILIO_TEST_FROM", "+15555550100")
        to_number = os.getenv("TWILIO_TEST_TO", "+15555550101")
        message_sid = os.getenv("TWILIO_TEST_MESSAGE_SID", "SM00000000000000000000000000000000")
        calls = [
            ("send_sms", {"from_number": from_number, "to_number": to_number, "body": "Dedalus MCP smoke test SMS."}),
            ("list_messages", {"page_size": 1}),
            ("get_message", {"message_sid": message_sid}),
            ("make_call", {"from_number": from_number, "to_number": to_number, "url": os.getenv("TWILIO_TEST_CALL_URL", "http://demo.twilio.com/docs/voice.xml")}),
            ("list_phone_numbers", {"page_size": 1}),
            ("lookup_phone_number", {"phone_number": to_number}),
        ]
        for name, args in calls:
            result = await client.call_tool(name, args)
            print(f"\n=== {name} ===")
            print(result.content[0].text if result.content else result)
    finally:
        await client.close()


async def run_runner() -> None:
    basic = twilio_basic_auth()
    credentials = (
        [
            SecretValues(twilio_rest_connection, token=basic),
            SecretValues(twilio_lookup_connection, token=basic),
        ]
        if basic
        else None
    )
    client = AsyncDedalus(
        api_key=os.getenv("DEDALUS_API_KEY"),
        base_url=os.getenv("DEDALUS_API_URL", "https://api.dedaluslabs.ai"),
        as_base_url=os.getenv("DEDALUS_AS_URL", "https://as.dedaluslabs.ai"),
    )
    runner = DedalusRunner(client)
    result = await runner.run(
        input=(
            "Call each Twilio MCP tool exactly once with smoke-test arguments: "
            "send_sms, list_messages, get_message, make_call, list_phone_numbers, lookup_phone_number. "
            "Treat send_sms and make_call as real user-contacting paid actions."
        ),
        model=os.getenv("DEDALUS_TEST_MODEL", "openai/gpt-4.1"),
        mcp_servers=[os.getenv("DEDALUS_MCP_SERVER", "dedalus-labs/twilio-mcp")],
        credentials=credentials,
    )
    print(result.output)
    for item in result.mcp_results or []:
        print(f"{item.tool_name}: {str(item.result)[:500]}")


async def main() -> None:
    if os.getenv("DEDALUS_MCP_SERVER_ONLY") == "1":
        await run_runner()
    else:
        await run_direct()


if __name__ == "__main__":
    asyncio.run(main())
