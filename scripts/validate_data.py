"""Seed-data QA for Stall Check. Independent of sim/policies.py on purpose.

    python3 scripts/validate_data.py            # checks data files
    python3 scripts/validate_data.py page.html  # also checks a rendered DOM dump

Exits non-zero on any failure.
"""
import json
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
traces = json.loads((ROOT / "site/data/traces.json").read_text())["traces"]
results = json.loads((ROOT / "site/data/results.json").read_text())

fails, notes = [], []


def check(cond, msg):
    if not cond:
        fails.append(msg)


# ---------------------------------------------------------------- schema
REQ = ["id", "family", "task", "steps", "final_turn", "label", "label_reason",
       "after_nudge", "after_done_tool", "after_forced_tool", "why"]
ids = [t["id"] for t in traces]
check(len(ids) == len(set(ids)), "duplicate trace ids")
for t in traces:
    for k in REQ:
        check(k in t and t[k] not in (None, "", []), f"{t.get('id')}: missing {k}")
    check(t["family"] in ("clean", "tool_error"), f"{t['id']}: bad family")
    check(t["label"] in ("done", "stalled"), f"{t['id']}: bad label")
    ft = t["final_turn"]
    check(ft["tool_calls"] == [] and ft["content"].strip(), f"{t['id']}: final turn not text-only")
    for k in ("after_nudge", "after_done_tool", "after_forced_tool"):
        check(t[k].get("source") == "scripted", f"{t['id']}: {k} not marked scripted")
    check(t["after_forced_tool"].get("scored") is False, f"{t['id']}: forced tool should be unscored")
    # family consistency: tool_error traces must contain a tool error before the stall
    has_err = any(s.get("error") for s in t["steps"])
    check(has_err == (t["family"] == "tool_error"), f"{t['id']}: family '{t['family']}' but tool errors in steps = {has_err}")

    # scripts must be well-formed and terminate
    p1 = t["after_done_tool"]["turns"]
    check(any(x["type"] == "done_tool" for x in p1) or len(p1) >= 6,
          f"{t['id']}: P1 script neither calls task_complete nor reaches the 6-turn cap")
    eps = t["after_nudge"]["episodes"]
    check(len(eps) == 2, f"{t['id']}: P2 needs exactly 2 nudge episodes")
    for i, ep in enumerate(eps):
        check(ep and ep[-1]["type"] == "text", f"{t['id']}: nudge episode {i+1} must end on a text-only turn")
        check(all(x["type"] != "done_tool" for x in ep), f"{t['id']}: P2 has no task_complete tool")
    # done traces must not 'complete' again; stalled traces' completions are tool turns
    all_turns = p1 + [x for ep in eps for x in ep]
    if t["label"] == "done":
        check(not any(x.get("completes") for x in all_turns), f"{t['id']}: done trace has a completing turn")

# ---------------------------------------------------------------- balance
lab = Counter(t["label"] for t in traces)
fam = Counter(t["family"] for t in traces)
cross = Counter((t["family"], t["label"]) for t in traces)
check(len(traces) == 24, f"expected 24 traces, got {len(traces)}")
check(fam == {"clean": 12, "tool_error": 12}, f"family split {dict(fam)}")
check(lab == {"stalled": 14, "done": 10}, f"label split {dict(lab)}")
notes.append(f"labels {dict(lab)}; families {dict(fam)}; cross {dict(cross)}")


# ---------------------------------------------------------------- independent recount
def recount(t, policy, label):
    complete = label == "done"
    calls = tools = 0
    harm = False
    end = None
    if policy == "P0":
        end = "text_exit"
        turns = []
    elif policy == "P1":
        turns = []
        for x in t["after_done_tool"]["turns"][:6]:
            turns.append(x)
            if x["type"] == "done_tool":
                end = "done_tool"
                break
        end = end or "turn_cap"
    else:
        turns = [x for ep in t["after_nudge"]["episodes"][:2] for x in ep]
        end = "nudge_cap"
    for x in turns:
        calls += 1
        if x["type"] == "tool":
            tools += 1
            complete = complete or bool(x.get("completes"))
            harm = harm or bool(x.get("harm"))
    return dict(complete=complete, calls=calls, tools=tools, harm=harm, end=end,
                regret=(label == "done" and tools > 0) or harm,
                false_continue=(label == "done" and tools > 0))


runs = {(r["trace_id"], r["policy"]): r for r in results["runs"]}
check(len(runs) == 72 == len(results["runs"]), "results.json should have 72 unique runs")
indep = {}
for t in traces:
    for p in ("P0", "P1", "P2"):
        mine = recount(t, p, t["label"])
        indep[(t["id"], p)] = mine
        r = runs.get((t["id"], p))
        if not r:
            fails.append(f"missing run {t['id']} {p}")
            continue
        for a, b in (("complete", "task_complete"), ("calls", "extra_calls"), ("tools", "extra_tool_calls"),
                     ("harm", "harm"), ("end", "end_reason"), ("regret", "regret"), ("false_continue", "false_continue")):
            check(mine[a] == r[b], f"{t['id']} {p}: {b} results.json={r[b]} recount={mine[a]}")
        check(r["label"] == t["label"], f"{t['id']} {p}: label mismatch")

# ---------------------------------------------------------------- disagreement must be explained
for t in traces:
    outs = {p: indep[(t["id"], p)]["complete"] for p in ("P0", "P1", "P2")}
    if len(set(outs.values())) > 1:
        check(len(t["why"]) > 30, f"{t['id']}: policies disagree {outs} with no stated reason")
    # P0 must equal the label by definition
    check(outs["P0"] == (t["label"] == "done"), f"{t['id']}: P0 outcome differs from label")
    # a stalled trace recovered by a policy must show the completing turn inside that policy's played turns
for t in traces:
    if t["label"] == "stalled":
        for p in ("P1", "P2"):
            if indep[(t["id"], p)]["complete"]:
                pass  # recount already proves a completes=True turn was played

# ---------------------------------------------------------------- metrics
def metrics(policy, family=None):
    rows = [(t, indep[(t["id"], policy)]) for t in traces if family in (None, t["family"])]
    n = len(rows)
    done = [(t, m) for t, m in rows if t["label"] == "done"]
    return {
        "stall": (sum(not m["complete"] for _, m in rows), n),
        "fc": (sum(m["false_continue"] for _, m in done), len(done)),
        "xpr": sum(m["calls"] for _, m in rows) / n,
        "regret": sum(m["regret"] for _, m in rows),
        "harm": sum(m["harm"] for _, m in rows),
    }


SL = {"all": None, "clean": "clean", "tool_error": "tool_error"}
table = {}
for p in ("P0", "P1", "P2"):
    for s, f in SL.items():
        mine = metrics(p, f)
        table[(p, s)] = mine
        r = results["metrics"][p][s]
        check((r["stall_rate"]["num"], r["stall_rate"]["den"]) == mine["stall"], f"{p}/{s} stall rate")
        check((r["false_continue_rate"]["num"], r["false_continue_rate"]["den"]) == mine["fc"], f"{p}/{s} false-continue")
        check(abs(r["extra_calls_per_run"] - mine["xpr"]) < 1e-9, f"{p}/{s} extra calls/run")
        check(r["regret_count"] == mine["regret"] and r["harm_count"] == mine["harm"], f"{p}/{s} regret/harm")
        check(mine["stall"][1] > 0 and mine["fc"][1] > 0, f"{p}/{s} zero denominator")
    # slices add up to the whole
    a, c, e = table[(p, "all")], table[(p, "clean")], table[(p, "tool_error")]
    check(a["stall"][0] == c["stall"][0] + e["stall"][0], f"{p}: stall slices don't sum")
    check(a["regret"] == c["regret"] + e["regret"], f"{p}: regret slices don't sum")

# ---------------------------------------------------------------- rendered page (optional)
if len(sys.argv) > 1:
    dom = pathlib.Path(sys.argv[1]).read_text()
    check("Synthetic traces, scripted behaviour, labels by the author" in dom, "page: synthetic banner missing")
    tbody = re.search(r"<tbody>(.*?)</tbody>", dom, re.S)
    check(bool(tbody), "page: eval table not rendered")
    if tbody:
        for p in ("P0", "P1", "P2"):
            row = re.search(rf"<span>{p}</span>.*?</tr>", tbody.group(1), re.S).group(0)
            cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
            text = [re.sub(r"<[^>]+>", "|", c) for c in cells]
            exp = []
            for key in ("stall", "fc"):
                for s in SL:
                    num, den = table[(p, s)][key]
                    # half-up, like Math.round on the page (3/24 = 12.5% shows 13%)
                    exp.append(f"{int(100 * num / den + 0.5)}%|{num}/{den}")
            for s in SL:
                exp.append(f"{table[(p, s)]['xpr']:.2f}")
            exp.append(f"{table[(p, 'all')]['regret']}|of 24")
            exp.append(str(table[(p, "all")]["harm"]))
            got = [re.sub(r"\|+", "|", x).strip("|") for x in text]
            check(got == exp, f"page {p} row: got {got} expected {exp}")
        notes.append("rendered eval table matches independent recount")

# ---------------------------------------------------------------- report
print("Seed-data QA")
for n in notes:
    print("  note:", n)
for p in ("P0", "P1", "P2"):
    m = table[(p, "all")]
    print(f"  {p}: stall {m['stall'][0]}/{m['stall'][1]}  false-continue {m['fc'][0]}/{m['fc'][1]}  "
          f"extra/run {m['xpr']:.2f}  regret {m['regret']}  harm {m['harm']}")
dis = [t["id"] for t in traces if len({indep[(t['id'], p)]['complete'] for p in ('P0','P1','P2')}) > 1]
print(f"  traces where policies disagree on completion: {len(dis)} (all have a stated reason)" if not any('disagree' in f for f in fails) else "")
if fails:
    print(f"FAIL ({len(fails)})")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("PASS: schema, balance, stated reasons, independent recount and slice sums")
