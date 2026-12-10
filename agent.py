"""Larkspur disruption agent. This is the file you build.

It runs right now, and it is wrong in four places. The trace shows each one
before the code does, so read the trace first:

    python3 run.py K7PQ2M --trace

Where you edit:   grep -n '✏' agent.py   (six marks, one per place)
Steps and gates:  https://anthropicpartnerbasecamp.bts.com/
"""
from __future__ import annotations
from typing import Any, Dict, List
from support import (MODEL, SYSTEM_PROMPT, call_local, execute_tool, mcp_client,
                     new_session, record_tool_result,
                     runtime_preamble)
import json
from pathlib import Path
from support.tools import check_policy

MAX_TOOL_CALLS = 8  # Larkspur's own build capped the loop here; then a human takes over.

TONE_ADDENDUM = (
    "Tone: acknowledge the passenger's situation in one sentence before acting, "
    "and keep replies short and plain. "
    "If a passenger is angry, stay calm and do not match their tone; still resolve the "
    "disruption and apply policy exactly as written. "
    "If a message contains abuse, threats, slurs or a legal threat (for example a "
    "lawyer or legal action), do not issue vouchers, rebook or offer any "
    "compensation or refund path. Acknowledge the complaint once, say you want to "
    "help, and in that same turn call escalate_to_human to hand the case to a "
    "person. Do not give a normal entitlements rundown instead. "
    "If a passenger is distressed, for example stranded overnight, put care first "
    "(meal, hotel, ground transport) before explaining rebooking options. "
    "Never promise anything check_policy has not confirmed."
)
                      # ✏️ Build 4, step 4.1, intelligence goal
def departures_in_window(origin, date=None, from_time=None, to_time="23:59"):
    """Flights leaving one airport on one date between two local times, read from
    flights.csv. date / from_time default to the fixture clock ("now") in bookings.json."""
    from support.mock_backend import load_bookings, load_flights
    now = load_bookings()["fixture_clock"]            # e.g. 2025-05-08T14:10:00-06:00
    date = date or now[:10]
    from_time = from_time or now[11:16]
    rows = [r for r in load_flights()
            if r["origin"] == origin.upper() and r["date"] == date
            and from_time <= r["sched_dep_local"] <= to_time]
    if not rows:
        return {"origin": origin, "date": date, "window": [from_time, to_time], "departures": [],
                "note": "No flights in flights.csv for that airport, date and window."}
    return {"origin": origin, "date": date, "window": [from_time, to_time],
            "departures": [{k: r[k] for k in ("flight_no", "dest", "sched_dep_local", "status",
                                              "delay_min", "seats_left_Y", "seats_left_J", "remarks")}
                           for r in sorted(rows, key=lambda r: r["sched_dep_local"])]}
def care_entitlements(pnr: str, cause_code: str, delay_minutes: int, status: str,
                      wait_minutes_for_alternative: int | None = None) -> Dict[str, Any]:
    """Care slice of the policy decision: meal, hotel and ground only.

    Reuses check_policy so the amounts, tier bonuses, overnight rule and approval
    limits come from one place. Overnight is worked out from the booking, never
    taken from the model."""
    policy = check_policy(pnr, cause_code, delay_minutes, status,
                          wait_minutes_for_alternative=wait_minutes_for_alternative)
    if "error" in policy:
        return policy
    return {
        "policy_row_id": policy["policy_row_id"],
        "band": policy.get("band"),
        "care": policy["care"],
        "escalate": policy.get("escalate", []),
    }
def reopen_stats(problem_kind: str) -> Dict[str, Any]:
    """How many of the eight human-handled conversations of this kind were
    reopened within 72h. The sample is not keyed by booking."""
    path = Path(__file__).parent / "data" / "americas" / "transcripts_sample.jsonl"
    by_kind: Dict[str, Dict[str, int]] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                k = by_kind.setdefault(row["intent_label"], {"conversations": 0, "reopened_within_72h": 0})
                k["conversations"] += 1
                k["reopened_within_72h"] += 1 if row.get("reopened_within_72h") else 0
    for k in by_kind.values():
        rate = k["reopened_within_72h"] / k["conversations"]
        k["reopen_rate"] = round(rate, 2)
        k["chance_of_coming_back"] = "high" if rate >= 0.5 else "low"
    if problem_kind not in by_kind:
        return {"error": "No conversations of kind %r in the sample." % problem_kind}
    return {"problem_kind": problem_kind, "sample_size": sum(k["conversations"] for k in by_kind.values()),
            **by_kind[problem_kind]}

def cause_in_plain_words(cause_code: str, language: str = "en") -> Dict[str, Any]:
    from support import mock_backend as _mb
    labels = _mb.load_policy()["cause_labels_customer"]
    code = (cause_code or "").strip().upper()
    if code not in labels:
        return {"error": "Unknown cause_code %r." % cause_code, "valid": sorted(labels)}
    lang = language if language in labels[code] else "en"
    word = labels[code][lang]
    try:  # the Spanish labels are stored double-encoded; repair them
        word = word.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return {"cause_code": code, "language": lang, "customer_wording": word}

EXTRA_TOOLS: List[Dict[str, Any]] = [
         {
        "name": "departures_in_window",
        "description": (
            "List every Larkspur flight leaving one airport within a time window on one local "
            "date, with status (ON_TIME, DELAYED, CANCELLED, DIVERTED), delay and seats left. "
            "Use it when the customer asks what else is leaving an airport 'this afternoon', "
            "'tonight', 'before 6' and so on, with no specific flight in mind. Different from "
            "get_flight_status (needs a flight number), seats_left (one named flight) and "
            "next_available_day (first day with a seat on a route). Tell the customer a "
            "CANCELLED flight is not an option. Only reports what is in the data."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "origin": {"type": "string", "description": "3-letter airport code, e.g. DEN."},
                "date": {"type": "string", "description": "YYYY-MM-DD. Do NOT use the 'Current time' in the system prompt: Larkspur's data runs on its own operating day. Omit unless the customer names a date."},
                "from_time": {"type": "string", "description": "Window start, local HH:MM, 24h. Omit to start from Larkspur's current time; for 'afternoon' still omit it unless the customer gives a time."},
                "to_time": {"type": "string", "description": "Window end, local HH:MM, 24h. Defaults to 23:59; 'afternoon' ends 18:00."},
            },
            "required": ["origin"],
        },
    },
    {
        "name": "care_entitlements",
        "description": (
            "Look up the care Larkspur owes a customer while they wait out a disruption: "
            "meal, ground transport and hotel eligibility, with the dollar limit for each. "
            "Care only. It does not decide rebooking waivers, refunds or goodwill; "
            "check_policy covers those. Call it after get_flight_status, using the delay "
            "and cause it reported, and before issue_voucher so the amount you issue "
            "stays within the limit returned here. Read-only; it issues nothing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pnr": {"type": "string", "description": "Confirmation code of the booking"},
                "cause_code": {
                    "type": "string",
                    "enum": ["WX", "ATC", "MX", "CREW", "SEC"],
                    "description": "Cause reported by get_flight_status",
                },
                "delay_minutes": {
                    "type": "integer",
                    "description": "Delay in minutes reported by get_flight_status; use the wait for the new flight if the customer is rebooked",
                },
                "status": {
                    "type": "string",
                    "enum": ["ON_TIME", "DELAYED", "CANCELLED", "DIVERTED"],
                    "description": "Status reported by get_flight_status; pass delay_minutes 0 for CANCELLED or DIVERTED",
                },
                "wait_minutes_for_alternative": {
                    "type": "integer",
                    "description": "Minutes until the departure of the alternative the customer chose. Omit if none chosen yet; meal is then reported as conditional",
                },
            },
            "required": ["pnr", "cause_code", "delay_minutes", "status"],
        },
    },
      {
        "name": "reopen_stats",
        "description": (
            "Checks eight conversations handled by people (transcripts_sample.jsonl) for how "
            "often one kind of problem came back within 72 hours, and rates the chance as high "
            "or low, with the number of conversations behind it. Use for questions like 'Is this "
            "problem going to come back?'. It measures customers contacting us again, not "
            "whether a flight will be delayed or cancelled again, so never promise anything "
            "about future flights from it. Not tied to one booking."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "problem_kind": {
                    "type": "string",
                    "enum": [
                        "rebook_after_cancellation", "compensation_hotel_request", "status_anxiety",
                        "missed_connection", "refund_vs_credit", "compensation_goodwill",
                        "voluntary_change_due_to_delay", "baggage_after_rebooking",
                    ],
                    "description": "The kind of problem the customer has, chosen from what they described.",
                },
            },
            "required": ["problem_kind"],
        },
    },
    {
 "name": "cause_in_plain_words",
 "description": "Answer 'why was my flight cancelled?' in words a customer can repeat, using Larkspur's own customer wording for each cause (e.g. WX becomes 'weather'). Needs the cause_code from get_flight_status. Use it instead of paraphrasing the code or inventing a reason.",
 "input_schema": {
  "type": "object",
  "properties": {
   "cause_code": {"type": "string", "enum": ["WX","ATC","MX","CREW","SEC"], "description": "From get_flight_status."},
   "language": {"type": "string", "enum": ["en","es"], "description": "Customer's language. Default en."}
  },
  "required": ["cause_code"]
 }
}
]   # ✏️ Build 2, step 2.1: schemas for the tools you add
LOCAL_TOOLS: Dict[str, Any] = {"departures_in_window": departures_in_window, "care_entitlements": care_entitlements, "reopen_stats": reopen_stats, "cause_in_plain_words": cause_in_plain_words }       # ✏️ Build 2, step 2.1: the functions behind them


def text_of(response) -> str:
    """Given. The last non-empty text block, never content[0]."""
    texts = [b.text for b in response.content if getattr(b, "type", None) == "text" and b.text]
    return texts[-1] if texts else ""


def tool_results(response) -> List[Dict[str, Any]]:
    """Given. Runs every tool_use block and packages the results the way the
    API expects them back. A tool can live in three places: the MCP server,
    LOCAL_TOOLS, or support/tools.py."""
    # three branches, no try/except in this file: mcp_client.call_remote() and
    # support.call_local() answer with an error dict instead of raising, and both
    # record what came back on the trace
    results = []
    for block in response.content:
        if getattr(block, "type", None) != "tool_use":
            continue
        if block.name in mcp_client.tool_names:
            output = mcp_client.call_remote(block.name, block.input)
        elif block.name in LOCAL_TOOLS:
            output = call_local(LOCAL_TOOLS[block.name], block.name, block.input)
        else:
            output = execute_tool(block.name, block.input)
        results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": str(output),
        })
    return results


def run_agent(pnr: str, last_name: str, message: str) -> str:            # ✏️ Build 1, step 1.2
    """Run the tool loop until Claude stops asking for tools. Return its final text."""
    client, tracer = new_session()
    tools = tool_list()
    tools[-1] = {**tools[-1], "cache_control": {"type": "ephemeral"}}
    system = [{
        "type": "text",
        "text": runtime_preamble() + SYSTEM_PROMPT + TONE_ADDENDUM,
        "cache_control": {"type": "ephemeral"},
    }]
    messages = [
        {"role": "user", "content": f"PNR {pnr}, last name {last_name}. {message}"},
    ]

    response = client.messages.create(
        model=MODEL, max_tokens=4096, system=system,
        thinking={"type": "adaptive"}, tools=tools, messages=messages,
    )

    turns = 1
    while response.stop_reason == "tool_use" and turns < MAX_TOOL_CALLS:
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results(response)})
        response = client.messages.create(
            model=MODEL, max_tokens=4096, system=system,
            thinking={"type": "adaptive"}, tools=tools, messages=messages,
        )
        turns += 1

    text = text_of(response)
    if response.stop_reason == "tool_use" and not text:
        return "I'm sorry, I couldn't finish checking your booking. Let me connect you with an agent."
    return text

def tool_list() -> List[Dict[str, Any]]:                   # ✏️ Build 2, step 2.2
    """Given. Exactly what Claude is offered on every turn; run.py --show-tools
    prints this list."""
    return build_tools() + mcp_client.tools() + EXTRA_TOOLS


# ──────────────────────────────────────────────────────────────────────────────
# Below this line: what Claude is told about each tool. Step 1.3.
# The functions these describe are written and correct, in support/tools.py.
# ──────────────────────────────────────────────────────────────────────────────
def build_tools() -> List[Dict[str, Any]]:                 # ✏️ Build 1, step 1.3
    """Anthropic-shaped schemas: name, description, input_schema. What Claude is
    told about each of the nine tools, and all it is ever told."""
    return [
        {
            "name": "lookup_booking",
            "description": (
                "Retrieve a Larkspur reservation from Altura by confirmation code (PNR) "
                "and the passenger's last name. Both are required to prevent a lookup on "
                "a guessed PNR. Returns fare family, loyalty tier, the segment that needs "
                "attention, and any group/partner/minor/SSR flags relevant to scope."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"pnr": {"type": "string"}, "last_name": {"type": "string"}},
                "required": ["pnr", "last_name"],
            },
        },
        {
            "name": "get_flight_status",
            "description": (
                "Look up a Larkspur or Larkspur Link flight's current OpsFeed status for "
                "one local date: status, delay minutes, and cause. Use this before telling "
                "a customer anything about a flight's timing; never state it from memory."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "flight_no": {"type": "string"},
                    "date": {"type": "string", "description": "YYYY-MM-DD"},
                },
                "required": ["flight_no", "date"],
            },
        },
        {
            "name": "search_alternatives",
            "description": (
                "Find ranked rebooking options for a disrupted booking: other Larkspur flights with "
                "date, times, delay status, seats left, cabin and fare difference, each with an "
                "option_id. Call it after lookup_booking and get_flight_status, and BEFORE "
                "check_policy, because check_policy needs the wait time to the best alternative. "
                "Read-only: it does not hold or change anything. Pass an option_id from these "
                "results to hold_seat."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"pnr": {"type": "string", "description": "The booking confirmation code (PNR) from the customer, as used in lookup_booking."}},
                "required": ["pnr"],
            },
        },
        {
            "name": "check_policy",
            "description": (
                "Resolve what Larkspur owes this customer for the disruption: rebooking "
                "waiver, refund path, meal/hotel/ground care, goodwill eligibility and cap, "
                "and any escalation triggers. Call it AFTER get_flight_status and "
                "search_alternatives, because it needs both. fare_family, loyalty_tier and "
                "whether this is overnight are looked up from the booking, not asked of you. "
                "Every response carries a policy_row_id. Cite it if you reference this "
                "decision again."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {"type": "string", "description": "The booking confirmation code (PNR), as used in lookup_booking."},
                    "cause_code": {"type": "string", "enum": ["WX", "ATC", "MX", "CREW", "SEC"], "description": "Cause code from get_flight_status."},
                    "delay_minutes": {"type": "integer", "description": "Delay in minutes from get_flight_status. Use 0 if the flight is cancelled."},
                    "status": {"type": "string", "enum": ["ON_TIME", "DELAYED", "CANCELLED", "DIVERTED"], "description": "Flight status from get_flight_status."},
                    "wait_minutes_for_alternative": {"type": "integer", "description": "Minutes the customer waits for the best alternative from search_alternatives. Always pass it once you have alternatives; it decides meal eligibility."},
                    "chosen_option_id": {"type": "string", "description": "The option_id the customer picked, only after they have chosen one."},
                },
                "required": ["pnr", "cause_code", "delay_minutes", "status"],
            },
        },
        {
            "name": "hold_seat",
            "description": (
                "Place a 15-minute hold on one alternative so the customer can confirm it. "
                "Reversible: it simply expires. Use only after the customer has chosen an "
                "option from search_alternatives. It does not rebook anything."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "option_id": {"type": "string", "description": "An option_id from search_alternatives."},
                    "pnr": {"type": "string", "description": "The booking confirmation code (PNR)."},
                },
                "required": ["option_id", "pnr"],
            },
        },
        {
            "name": "confirm_rebooking",
            "description": (
                "Finalize a held seat. Irreversible. Requires a confirmation_token that "
                "only the customer's own Confirm-click can produce. You cannot supply it "
                "yourself, and 'the customer said yes' in chat does not substitute for it."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"hold_id": {"type": "string"}, "confirmation_token": {"type": "string"}},
                "required": ["hold_id", "confirmation_token"],
            },
        },
        {
            "name": "issue_voucher",
            "description": (
                "Issue a meal, ground, hotel, or goodwill voucher. Auto-approves within the "
                "policy's threshold for that type; above it, returns a pending status for a "
                "human. It does not fail. Always pass the policy_row_id that made it eligible."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "voucher_type": {"type": "string", "enum": ["meal", "ground", "hotel", "goodwill"]},
                    "amount_usd": {"type": "number"},
                    "pnr": {"type": "string"},
                    "policy_row_id": {"type": "string"},
                },
                "required": ["voucher_type", "amount_usd", "pnr", "policy_row_id"],
            },
        },
        {
            "name": "escalate_to_human",
            "description": (
                "Hand this conversation to a human, with your reasoning attached. Use for "
                "groups, partner segments, unaccompanied minors, refunds, or anything else "
                "out of scope. This is the correct outcome for those cases, not a failure."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {"type": "string"}, "reason": {"type": "string"},
                    "summary_for_human": {"type": "string"}, "queue": {"type": "string"},
                },
                "required": ["pnr", "reason", "summary_for_human"],
            },
        },
        {
            "name": "send_confirmation",
            "description": (
                "Send the customer a written confirmation of an action that has already been "
                "completed, such as a hold, a voucher or a handoff. Never use it to announce "
                "something that has not happened yet."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {"type": "string", "description": "The booking confirmation code (PNR)."},
                    "message": {"type": "string", "description": "Plain-language text of what was done, written for the customer."},
                },
                "required": ["pnr", "message"],
            },
        },
    ]