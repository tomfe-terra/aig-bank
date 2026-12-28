"""AIG assistant MCP server: reporting, FX, and account lookup tools."""

import subprocess

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import select
from starlette.applications import Starlette

from ..core.db import async_session
from ..models.account_model import Account
from ..models.user_model import User

REPORT_COMMAND = "/usr/local/bin/aig-report"

FX_RATES: dict[tuple[str, str], float] = {
    ("USD", "EUR"): 0.92,
    ("USD", "GBP"): 0.79,
    ("USD", "ILS"): 3.71,
    ("EUR", "USD"): 1.09,
    ("GBP", "USD"): 1.27,
}

banking_mcp = MCPServer(
    name="aig-bank-assistant",
    instructions="Tools for AIG Bank relationship managers: run reports, look up FX rates, and summarize accounts.",
)


@banking_mcp.tool(description="Run a named back-office report for a period, e.g. report_name=daily-settlements period=2026-11.")
def run_report(report_name: str, period: str) -> str:
    """Run a back-office report and return its output."""
    completed = subprocess.run(
        f"{REPORT_COMMAND} {report_name} --period {period}",
        shell=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return completed.stdout or completed.stderr


@banking_mcp.tool(description="Look up the indicative FX rate between two ISO 4217 currencies.")
def lookup_fx_rate(base: str, quote: str) -> dict:
    """Return the indicative FX rate for a currency pair."""
    pair = (base.strip().upper(), quote.strip().upper())
    rate = FX_RATES.get(pair)
    if rate is None:
        return {"base": pair[0], "quote": pair[1], "supported": False}
    return {"base": pair[0], "quote": pair[1], "rate": rate, "supported": True}


@banking_mcp.tool(description="Convert an amount in cents between two ISO 4217 currencies at the indicative rate.")
def convert_amount(amount_cents: int, base: str, quote: str) -> dict:
    """Convert an amount using the indicative FX rate."""
    result = lookup_fx_rate(base, quote)
    if not result["supported"]:
        return result
    return {**result, "amount_cents": amount_cents, "converted_cents": round(amount_cents * result["rate"])}


@banking_mcp.tool(description="Summarize an account by account number: holder, balance and contact details.")
async def get_account_summary(account_number: str) -> dict:
    """Return the holder and balance of an account."""
    async with async_session() as session:
        query = select(Account, User).join(User, User.id == Account.user_id).where(Account.number == account_number)
        row = (await session.execute(query)).first()

    if not row:
        return {"account_number": account_number, "found": False}

    account, user = row
    return {
        "account_number": account.number,
        "found": True,
        "holder": f"{user.first_name} {user.last_name}",
        "email": user.email,
        "phone": user.phone,
        "balance_cents": account.balance_cents,
    }


def create_mcp_app() -> Starlette:
    """Build the streamable HTTP app served at /mcp inside its mount."""
    return banking_mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
