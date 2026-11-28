// Mirror of sim/policies.py. Used by the page to rescore after a relabel,
// and by scripts/check_parity.mjs to prove it matches results.json.
export const P1_TURN_CAP = 6;
export const P2_NUDGE_CAP = 2;
export const POLICIES = ["P0", "P1", "P2"];

function apply(turn, s) {
  s.extra_calls += 1;
  if (turn.type === "tool") {
    s.extra_tool_calls += 1;
    if (turn.completes) s.complete = true;
    if (turn.harm) s.harm = true;
  }
}

function finish(policy, traceId, label, s, endReason) {
  const complete = s.complete;
  let outcome;
  if (complete && endReason === "turn_cap") outcome = "completed_capped";
  else if (complete) outcome = "completed";
  else if (endReason === "done_tool") outcome = "false_done";
  else if (endReason === "turn_cap") outcome = "capped";
  else outcome = "stalled";
  const wasted = label === "done" && s.extra_tool_calls > 0;
  return {
    trace_id: traceId, policy, label, outcome,
    task_complete: complete, end_reason: endReason,
    extra_calls: s.extra_calls, extra_tool_calls: s.extra_tool_calls,
    nudges: s.nudges, false_continue: wasted, harm: s.harm,
    regret: wasted || s.harm,
  };
}

export function runPolicy(trace, policy, label = trace.label) {
  const s = { complete: label === "done", extra_calls: 0, extra_tool_calls: 0, nudges: 0, harm: false };
  if (policy === "P0") return finish(policy, trace.id, label, s, "text_exit");
  if (policy === "P1") {
    for (const turn of trace.after_done_tool.turns.slice(0, P1_TURN_CAP)) {
      if (turn.type === "done_tool") {
        s.extra_calls += 1;
        return finish(policy, trace.id, label, s, "done_tool");
      }
      apply(turn, s);
    }
    return finish(policy, trace.id, label, s, "turn_cap");
  }
  if (policy === "P2") {
    for (const ep of trace.after_nudge.episodes.slice(0, P2_NUDGE_CAP)) {
      s.nudges += 1;
      for (const turn of ep) apply(turn, s);
    }
    return finish(policy, trace.id, label, s, "nudge_cap");
  }
  throw new Error("unknown policy " + policy);
}

const rate = (num, den) => ({ num, den, value: den ? num / den : null });
const sum = (rows, f) => rows.reduce((a, r) => a + Number(f(r)), 0);

export function score(rows) {
  const n = rows.length;
  const done = rows.filter((r) => r.label === "done");
  return {
    runs: n,
    stall_rate: rate(sum(rows, (r) => !r.task_complete), n),
    false_continue_rate: rate(sum(done, (r) => r.false_continue), done.length),
    extra_calls_per_run: n ? sum(rows, (r) => r.extra_calls) / n : null,
    extra_calls_total: sum(rows, (r) => r.extra_calls),
    regret_count: sum(rows, (r) => r.regret),
    harm_count: sum(rows, (r) => r.harm),
  };
}

export function evaluate(traces, labels = {}) {
  const runs = [];
  for (const t of traces) for (const p of POLICIES) runs.push(runPolicy(t, p, labels[t.id] || t.label));
  const fam = Object.fromEntries(traces.map((t) => [t.id, t.family]));
  const metrics = {};
  for (const p of POLICIES) {
    const rows = runs.filter((r) => r.policy === p);
    metrics[p] = {
      all: score(rows),
      clean: score(rows.filter((r) => fam[r.trace_id] === "clean")),
      tool_error: score(rows.filter((r) => fam[r.trace_id] === "tool_error")),
    };
  }
  return { runs, metrics };
}
