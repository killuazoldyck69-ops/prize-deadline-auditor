"""Hosted Agentverse version: paste into a hosted agent editor.
The platform may pre-create agent; local execution creates one.
"""

"""Deterministic prize, payout and deadline auditor for ASI:One.

No LLM key is required. The only network call is a short, keyless live
USD/BDT lookup; every audit still completes if that lookup is unavailable.
"""


import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BD = ZoneInfo("Asia/Dhaka")
FX_URL = os.getenv(
    "FX_API_URL",
    "https://open.er-api.com/v6/latest/USD",
)

_TZ = {
    "UTC": timezone.utc,
    "GMT": timezone.utc,
    "PT": ZoneInfo("America/Los_Angeles"),
    "PST": ZoneInfo("America/Los_Angeles"),
    "PDT": ZoneInfo("America/Los_Angeles"),
    "ET": ZoneInfo("America/New_York"),
    "EST": ZoneInfo("America/New_York"),
    "EDT": ZoneInfo("America/New_York"),
    "IST": ZoneInfo("Asia/Kolkata"),
    "BST": BD,
    "BDT": BD,
    "BANGLADESH": BD,
    "DHAKA": BD,
    "CET": ZoneInfo("Europe/Paris"),
    "CEST": ZoneInfo("Europe/Paris"),
}

_MONTHS = {
    name: i
    for i, name in enumerate(
        [
            "january", "february", "march", "april", "may", "june",
            "july", "august", "september", "october", "november", "december",
        ],
        start=1,
    )
}
_MONTHS.update({name[:3]: value for name, value in list(_MONTHS.items())})


def _num(raw: str) -> float:
    return float(raw.replace(",", ""))


def _money_values(text: str) -> list[float]:
    values: list[float] = []
    patterns = [
        r"(?:US\$|\$|USD\s*)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*([kKmM])?",
        r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*([kKmM])?\s*(?:USD|USDC|USDT|dollars?)\b",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.I):
            value = _num(match.group(1))
            suffix = (match.group(2) or "").lower()
            if suffix == "k":
                value *= 1_000
            elif suffix == "m":
                value *= 1_000_000
            values.append(value)
    # Preserve order while removing exact duplicates created by overlap.
    return list(dict.fromkeys(values))


def _first_int(text: str, patterns: list[str]) -> int | None:
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return int(_num(match.group(1)))
    return None


def _first_float(text: str, patterns: list[str]) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return _num(match.group(1))
    return None


def parse_deadline(text: str, *, now: datetime | None = None) -> datetime | None:
    """Parse common explicit deadline formats and return an aware datetime."""
    now = now or datetime.now(timezone.utc)
    patterns = [
        # Dec 20, 2026 1:59 PM Bangladesh / 20 December 2026 23:59 PT
        r"(?P<month>[A-Za-z]{3,9})\.?\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<year>20\d{2})(?:\s+(?:at\s+)?(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>AM|PM)?)?\s*(?P<tz>UTC|GMT|PT|PST|PDT|ET|EST|EDT|IST|BST|BDT|CET|CEST|Bangladesh(?:\s+time)?|Dhaka)?",
        r"(?P<day>\d{1,2})(?:st|nd|rd|th)?\s+(?P<month>[A-Za-z]{3,9})\.?\s+(?P<year>20\d{2})(?:\s+(?:at\s+)?(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>AM|PM)?)?\s*(?P<tz>UTC|GMT|PT|PST|PDT|ET|EST|EDT|IST|BST|BDT|CET|CEST|Bangladesh(?:\s+time)?|Dhaka)?",
        # 2026-12-20 13:59 UTC
        r"(?P<year>20\d{2})-(?P<month_num>\d{1,2})-(?P<day>\d{1,2})(?:[T\s]+(?P<hour>\d{1,2}):(?P<minute>\d{2}))?\s*(?P<tz>UTC|GMT|PT|PST|PDT|ET|EST|EDT|IST|BST|BDT|CET|CEST|Bangladesh(?:\s+time)?|Dhaka)?",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.I):
            groups = match.groupdict()
            month = int(groups["month_num"]) if groups.get("month_num") else _MONTHS.get(
                groups["month"].lower().rstrip(".")
            )
            if not month:
                continue
            hour = int(groups.get("hour") or 23)
            minute = int(groups.get("minute") or 59)
            ampm = (groups.get("ampm") or "").upper()
            if ampm == "PM" and hour < 12:
                hour += 12
            elif ampm == "AM" and hour == 12:
                hour = 0
            tz_name = re.sub(r"\s+time$", "", (groups.get("tz") or "UTC"), flags=re.I).upper()
            tz = _TZ.get(tz_name, timezone.utc)
            try:
                return datetime(
                    int(groups["year"]), month, int(groups["day"]), hour, minute, tzinfo=tz
                )
            except ValueError:
                continue
    return None


def live_usd_bdt(timeout: float = 3.0) -> float | None:
    if os.getenv("DISABLE_LIVE_FX", "").lower() == "true":
        return None
    try:
        request = urllib.request.Request(FX_URL, headers={"User-Agent": "PrizeDeadlineAuditor/1.0"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        rate = float(payload["rates"]["BDT"])
        return rate if rate > 0 else None
    except Exception:
        return None


def audit(text: str, *, now: datetime | None = None, fx_rate: float | None = None) -> dict:
    started = time.perf_counter()
    clean = " ".join((text or "").split())
    lower = clean.lower()
    now = now or datetime.now(timezone.utc)

    money = _money_values(clean)
    fee = _first_float(
        clean,
        [
            r"(?:entry|joining|registration)\s+fee[^0-9$]{0,20}(?:US\$|\$|USD\s*)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
            r"fee\s*(?:is|:)?\s*(?:US\$|\$|USD\s*)\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        ],
    )
    if fee is None and re.search(r"\bfree(?:\s+to\s+enter|\s+entry)?\b|\bno\s+(?:entry\s+)?fee\b", lower):
        fee = 0.0

    pool = _first_float(
        clean,
        [
            r"(?:prize\s+pool|total\s+prizes?|pool)\D{0,25}(?:US\$|\$|USD\s*)\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
            r"(?:US\$|\$|USD\s*)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s+(?:prize\s+)?pool",
        ],
    )
    if pool is None and money:
        # A stated first prize is not a pool; use the largest amount only as
        # an explicitly-labelled upper-bound pool estimate.
        pool = max(money)

    winners = _first_int(
        clean,
        [
            r"([0-9][0-9,]*)\s+(?:winners?|places?|prizes?|spots?)\b",
            r"(?:winners?|places?|spots?)\s*(?::|is|are)?\s*([0-9][0-9,]*)",
        ],
    )
    entrants = _first_int(
        clean,
        [
            r"([0-9][0-9,]*)\s+(?:entrants?|entries|participants?|builders?|applicants?)\b",
            r"(?:entrants?|entries|participants?|builders?|applicants?)\s*(?::|is|are)?\s*([0-9][0-9,]*)",
        ],
    )
    hours = _first_float(
        clean,
        [r"([0-9]+(?:\.[0-9]+)?)\s*(?:hours?|hrs?)\s+(?:of\s+)?(?:work|effort|building)?"],
    )
    deadline = parse_deadline(clean, now=now)

    flags: list[str] = []
    checks: list[str] = []
    score = 70

    if fee is None:
        flags.append("Entry fee not stated — verify it is truly $0 before joining.")
        score -= 8
    elif fee > 0:
        flags.append(f"Paid entry: ${fee:,.2f}. Treat it as a purchase, not a free bounty.")
        score -= 18
    else:
        checks.append("Free entry stated.")

    danger_terms = {
        "seed phrase": "Never share a seed phrase to claim a prize.",
        "private key": "Never share a private key to claim a prize.",
        "deposit": "A deposit requirement can turn a prize into paid gambling.",
        "connect wallet": "Verify the exact domain before connecting a wallet.",
        "gift card": "Gift-card prizes are harder to verify and convert than cash.",
        "credits": "Credits are not cash unless redemption terms prove otherwise.",
        "token": "Token prizes need a liquid market and a real withdrawal route.",
    }
    for term, warning in danger_terms.items():
        if term in lower:
            flags.append(warning)
            score -= 12 if term in {"seed phrase", "private key"} else 6

    gates = []
    for label, terms in {
        "X/Twitter": ["twitter", "x post", "post on x", "follow on x"],
        "video/recording": ["demo video", "screen recording", "record a video", "video pitch"],
        "KYC/ID": ["kyc", "government id", "identity verification", "passport"],
        "PayPal": ["paypal"],
        "peer feedback/users": ["peer feedback", "outside users", "real users"],
    }.items():
        if any(term in lower for term in terms):
            gates.append(label)
    if gates:
        flags.append("Hidden gates found: " + ", ".join(gates) + ".")
        score -= min(15, 4 * len(gates))

    if any(term in lower for term in ["usdc", "usdt", "bank transfer", "wise", "cash"]):
        checks.append("Cash-like payout route mentioned; still verify settled payouts.")
        score += 6
    else:
        flags.append("Payout method/settlement not proven in the text.")
        score -= 8

    if deadline:
        remaining = deadline.astimezone(timezone.utc) - now.astimezone(timezone.utc)
        if remaining.total_seconds() < 0:
            flags.append("Deadline appears to have passed.")
            score -= 35
        elif remaining < timedelta(hours=24):
            flags.append("Less than 24 hours remain — registration/indexing delays matter.")
            score -= 8
        else:
            checks.append("Deadline is still open.")
            score += 4
    else:
        flags.append("No explicit deadline with timezone found.")
        score -= 10

    if pool and entrants:
        expected = pool / entrants - (fee or 0)
        checks.append(
            f"Equal-chance expected value: ${expected:,.2f} "
            f"(${pool:,.2f} pool ÷ {entrants:,} entrants − ${fee or 0:,.2f} fee)."
        )
        if hours:
            checks.append(f"Expected value per work hour: ${expected / hours:,.2f}/hour.")
        if expected < 1:
            score -= 10
        elif expected >= 10:
            score += 8
    elif pool:
        checks.append("Entrant count missing, so expected value cannot be calculated honestly.")
        score -= 5

    if winners and entrants:
        checks.append(f"Any-prize chance if equal: {100 * winners / entrants:.2f}% ({winners}/{entrants:,}).")

    rate = fx_rate if fx_rate is not None else live_usd_bdt()
    if pool and rate:
        checks.append(f"Live conversion: ${pool:,.2f} ≈ ৳{pool * rate:,.0f} (USD/BDT {rate:.2f}).")

    score = max(0, min(100, score))
    verdict = "GO" if score >= 75 else "CAUTION" if score >= 50 else "SKIP / VERIFY FIRST"

    lines = [f"**Verdict: {verdict} — {score}/100**"]
    if deadline:
        bd_deadline = deadline.astimezone(BD)
        lines.append(
            "**Bangladesh deadline:** "
            + bd_deadline.strftime("%d %b %Y, %I:%M %p Bangladesh time")
            + "."
        )
    if checks:
        lines.append("\n**What checks out / math:**")
        lines.extend(f"- {item}" for item in checks)
    if flags:
        lines.append("\n**Risks to verify:**")
        lines.extend(f"- {item}" for item in flags)
    lines.append(
        "\nSend the official rules text with prize split, winners, entrants, fee, "
        "payout method and timezone for a sharper audit."
    )

    return {
        "text": "\n".join(lines),
        "model": "deterministic-auditor + live-fx" if rate else "deterministic-auditor",
        "provider": "local-tool",
        "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
        "score": score,
        "verdict": verdict,
    }


# --- Agent Chat Protocol wrapper ---
import asyncio
from uuid import uuid4
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

try:
    agent
except NameError:
    from uagents import Agent
    agent = Agent(name="prize-deadline-auditor", mailbox=True)

chat_proto = Protocol(spec=chat_protocol_spec)

@chat_proto.on_message(ChatMessage)
async def on_chat_message(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc),
            acknowledged_msg_id=msg.msg_id,
        ),
    )
    user_text = "\n".join(
        item.text.strip()
        for item in msg.content
        if getattr(item, "type", "") == "text" and getattr(item, "text", "").strip()
    )
    if not user_text:
        return
    try:
        result = await asyncio.wait_for(asyncio.to_thread(audit, user_text), timeout=15)
        reply = "### Prize & Deadline Audit\n\n" + result["text"]
        reply += "\n\n`status: completed | model: " + result["model"] + " | latency: " + str(result["latency_ms"]) + " ms`"
    except Exception as exc:
        reply = (
            "### Prize & Deadline Audit\n\nTemporary tool error ("
            + type(exc).__name__
            + "). Retry with prize, winners, entrants, fee, payout method and deadline timezone."
        )
    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)],
        ),
    )

@chat_proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.debug("Ack for %s", msg.acknowledged_msg_id)

agent.include(chat_proto, publish_manifest=True)
