# Client review: Larkspur disruption-care agent

**To:** Room 8  
**From:** Larkspur client review agent, on behalf of Priya Raghavan  
**Re:** the disruption-care agent you walked us through in our last session  
**Generated:** 2026-12-10 08:26

## Priya's note

> Our vendor says we should just be using your best model.
>
> Why aren't we?
>
> Priya Raghavan, Larkspur Airlines

She sent that before this session opened. She means it. A vendor told her to buy
the biggest model, and she has a number to defend upstairs. Her four questions from
day one are still open. Naming a model answers none of them.

## Still open from day one

| Her question | What she means by it |
| --- | --- |
| **What it costs** | Per resolved contact, against the $6.90 a human contact costs us. |
| **When it is wrong** | The first untrue thing it says, and what happens after that. |
| **Who runs it** | In June, after you have left. |
| **What you left out** | The scope you cut, and why. |

## What the review agent found

Larkspur pointed a review agent at your repository. It read the
code. It did not run your agent, and the only file it changed is this one. Each
item below names the file and the line it is about.

**1. agent.py tool_list(): your diff adds mcp_client.tools() to build_tools() + EXTRA_TOOLS, and the scan counts 13 schemas where the pack ships 9.**

Your four added schemas (departures_in_window, care_entitlements, reopen_stats, cause_in_plain_words) are sent on every API turn, next to the nine shipped ones. The last wire run in readout-trace.json shows 23924 input tokens over 4 turns. Nobody has recorded how much of that is tool definitions, and cache_control appears nowhere in agent.py, so the prompt cache read is 0.

Run python3 run.py --tool-tax and paste the output.

**2. readout-trace.json: the committed run called 5 tools and used 4 API turns, and none of your cases appear in it.**

The tools in order were lookup_booking, get_flight_status, check_policy, care_entitlements, cause_in_plain_words. departures_in_window and reopen_stats were never called. One booking at 10.9s wall clock and 23924 tokens in is not a cost or latency baseline for the other booking shapes.

Run python3 run.py --all --trace and paste the totals footer.

**3. agent.py search_alternatives: the schema takes only pnr, and a larger model would see the same one-field schema.**

Your rewritten description is 369 characters, but input_schema.properties holds just pnr, with no date, cabin or time-window arguments. hold_seat is 73 characters and send_confirmation is 71. Any model reads these through the same thin definitions, so a swap leaves them as they are.

Run python3 run.py --show-tools and paste the search_alternatives, hold_seat and send_confirmation entries.

**4. agent.py TONE_ADDENDUM: 793 characters tell the model to escalate abuse and legal threats, and tone-0101 is the case that tests it.**

The addendum says to call escalate_to_human in the same turn and issue no vouchers or rebooking. tone-0101 requires escalate_to_human and forbids issue_voucher and confirm_rebooking, with a judge grader on top. The 11 cases include 8 hard gates, but readout.html banks only 1.2, 1.3, 1.4, 2.1 and 2.2. No eval_harness.py output is in the material, so no pass rate exists yet for any of them.

Run python3 eval_harness.py and paste the per-case lines for tone-0101 and team-0101.

**5. agent.py reopen_stats(): the tool reads eight transcripts and labels any rate of 0.5 or above as chance_of_coming_back high.**

Per problem_kind that is a handful of rows or fewer, and one reopened conversation moves the label. The docstring says the sample is not keyed by booking. Priya's model question has no answer from this tool until its numbers are shown with their denominators.

Paste the reopen_stats result for missed_connection and for status_anxiety, with the conversations count for each.

## Your four answers

The four lines under `## Priya asked` in your PITCH.md are still empty. They
are one line each and they are not a coding job: cost, what happens when it is
wrong, who runs it in June, and what you left out. Whoever on your side is not
editing agent.py is the right person to write them, and they are the four
things I will ask about first.

## Before our next meeting

> Before our next meeting, tell me: which model should we be on, and how will you prove it is the right call?
>
> Priya Raghavan, Larkspur Airlines

Bring two things. A recommendation, and the measurement behind it. If the model is
not the problem, say so, and bring the number that shows it.

## What this review read

- `agent.py (414 lines)`
- `PITCH.md`
- `TEAM.md`
- `readout-trace.json`
- `readout.html (evidence block)`
- `evals/cases.json`
- given files that differ from the shipped pack: `verify.py`, `eval_harness.py`, `bench.py`, `readout.py`, `setup.py`, `pod_sync.py`, `run.py`, `review.py`, `support/__init__.py`, `support/client.py`, `support/data.py`, `support/models.py`, `support/tools.py`, `support/trace.py`, `support/offline.py`, `support/mock_backend.py`, `support/mcp_client.py`, `support/mcp_server.py`, `support/mcp_selftest.py`, `support/access.py`, `support/keyscan.py`, `support/review.py`

Reviewer: `claude-sonnet-5-5`. Static read only: nothing in this repository was executed, and nothing was modified except this file. Larkspur Airlines is a fictional training scenario. Confidential, do not distribute.
