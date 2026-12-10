# PITCH.md

Six lines and a lever. Your words. The last two are scored.

Built: A disruption chat agent with a working tool loop, clear tool descriptions, fare_rules and next_available_day served over MCP, and an eval case that checks a group of 12 is escalated.
Does: Answers a stranded customer's question from real data, such as why they get no hotel, by quoting the Handbook section instead of guessing, and hands groups to a human.
Number: 30,407 input tokens per customer contact (one "why do I not get a hotel?" question on K7PQ2M, 6 tool calls, n=1 run).
Safety check: Eval case group-0101 (group of 12, G2HL9V) is a hard gate: it fails the release if the agent holds, rebooks or issues vouchers for the group instead of calling escalate_to_human.
Next: Run bench.py before and after trimming the tool descriptions, to cut tokens per contact without losing the pass rate on the eval cases.
Still broken: nothing watches tone, so an abusive customer (R8KD3F) still gets a normal entitlements answer.
Lever: intelligence

## Priya asked

Costs:
Wrong:
Runs it:
Left out:
