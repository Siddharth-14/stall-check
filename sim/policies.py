"""Deterministic exit policies for Stall Check.

Every trace ends on a text-only model turn (no tool calls). A policy decides
what happens next. The model's behaviour after that point is *scripted* in
the trace (see schema.md); the policy only chooses which script it plays and
when it stops.

The same logic is mirrored in site/engine.js so the page can recompute scores
after a relabel. scripts/check_parity.mjs checks both give identical output.

P0  default        text-only ends the run.
P1  completion     text-only does not end the run; the model keeps going until
                   it calls task_complete or 6 extra turns have been used.
P2  capped nudge   on a text-only turn, append a nudge and call the model
                   again, at most 2 times per run; then stop.
"""

P1_TURN_CAP = 6
P2_NUDGE_CAP = 2

POLICIES = ["P0", "P1", "P2"]


def _apply(turn, state):
    """Apply one scripted model turn to the run state."""
    state["extra_calls"] += 1
    if turn["type"] == "tool":
        state["extra_tool_calls"] += 1
        if turn.get("completes"):
            state["complete"] = True
        if turn.get("harm"):
            state["harm"] = True


def _finish(policy, trace_id, label, state, end_reason):
    initially_complete = label == "done"
    complete = state["complete"]
    if complete and end_reason == "turn_cap":
        outcome = "completed_capped"
    elif complete:
        outcome = "completed"
    elif end_reason == "done_tool":
        outcome = "false_done"
    elif end_reason == "turn_cap":
        outcome = "capped"
    else:
        outcome = "stalled"
    # Regret: the policy made the agent do tool work on a run that was
    # already finished, or it executed a harmful turn.
    wasted = initially_complete and state["extra_tool_calls"] > 0
    regret = bool(wasted or state["harm"])
    return {
        "trace_id": trace_id,
        "policy": policy,
        "label": label,
        "outcome": outcome,
        "task_complete": complete,
        "end_reason": end_reason,
        "extra_calls": state["extra_calls"],
        "extra_tool_calls": state["extra_tool_calls"],
        "nudges": state["nudges"],
        "false_continue": wasted,
        "harm": state["harm"],
        "regret": regret,
    }


def run_policy(trace, policy, label=None):
    """Replay one trace under one policy. `label` overrides trace['label']."""
    label = label or trace["label"]
    state = {
        "complete": label == "done",
        "extra_calls": 0,
        "extra_tool_calls": 0,
        "nudges": 0,
        "harm": False,
    }

    if policy == "P0":
        return _finish(policy, trace["id"], label, state, "text_exit")

    if policy == "P1":
        for turn in trace["after_done_tool"]["turns"][:P1_TURN_CAP]:
            if turn["type"] == "done_tool":
                state["extra_calls"] += 1
                return _finish(policy, trace["id"], label, state, "done_tool")
            _apply(turn, state)
        return _finish(policy, trace["id"], label, state, "turn_cap")

    if policy == "P2":
        for episode in trace["after_nudge"]["episodes"][:P2_NUDGE_CAP]:
            state["nudges"] += 1
            for turn in episode:
                _apply(turn, state)
        return _finish(policy, trace["id"], label, state, "nudge_cap")

    raise ValueError(f"unknown policy {policy}")


# ---------------------------------------------------------------- scoring

def _rate(num, den):
    return {"num": num, "den": den, "value": (num / den) if den else None}


def score(rows):
    """Eval-table metrics for a list of run_policy() outputs (one policy)."""
    n = len(rows)
    done_rows = [r for r in rows if r["label"] == "done"]
    return {
        "runs": n,
        "stall_rate": _rate(sum(not r["task_complete"] for r in rows), n),
        "false_continue_rate": _rate(
            sum(r["false_continue"] for r in done_rows), len(done_rows)
        ),
        "extra_calls_per_run": (sum(r["extra_calls"] for r in rows) / n) if n else None,
        "extra_calls_total": sum(r["extra_calls"] for r in rows),
        "regret_count": sum(r["regret"] for r in rows),
        "harm_count": sum(r["harm"] for r in rows),
    }


def evaluate(traces, labels=None):
    """Run every policy over every trace. Returns (runs, metrics)."""
    labels = labels or {}
    runs = [
        run_policy(t, p, labels.get(t["id"]))
        for t in traces
        for p in POLICIES
    ]
    family_of = {t["id"]: t["family"] for t in traces}
    metrics = {}
    for p in POLICIES:
        rows = [r for r in runs if r["policy"] == p]
        metrics[p] = {
            "all": score(rows),
            "clean": score([r for r in rows if family_of[r["trace_id"]] == "clean"]),
            "tool_error": score(
                [r for r in rows if family_of[r["trace_id"]] == "tool_error"]
            ),
        }
    return runs, metrics
