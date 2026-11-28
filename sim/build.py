"""Build site/data/traces.json and site/data/results.json.

    python3 sim/build.py

Deterministic: same input, same bytes out. No network, no model.
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from policies import P1_TURN_CAP, P2_NUDGE_CAP, POLICIES, evaluate  # noqa: E402
from traces_spec import NUDGE_TEXT, TRACES  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "data"

SYNTHETIC_NOTE = "Synthetic traces, scripted behaviour, labels by the author"


def to_trace(spec):
    return {
        "id": spec["id"],
        "family": spec["family"],
        "task": spec["task"],
        "steps": spec["steps"],
        "final_turn": {
            "role": "assistant",
            "content": spec["final"],
            "tool_calls": [],
            "stop_reason": "end_turn",
        },
        "label": spec["label"],
        "label_reason": spec["label_reason"],
        "after_nudge": {"source": "scripted", "nudge_text": NUDGE_TEXT,
                        "episodes": spec["nudge"]},
        "after_done_tool": {"source": "scripted", "turns": spec["done_tool"]},
        "after_forced_tool": {"source": "scripted", "scored": False,
                              "turns": spec["forced"]},
        "why": spec["why"],
    }


def main():
    traces = [to_trace(s) for s in TRACES]
    runs, metrics = evaluate(traces)
    meta = {
        "note": SYNTHETIC_NOTE,
        "n_traces": len(traces),
        "policies": {
            "P0": "Default: a text-only turn ends the run.",
            "P1": f"Completion tool: text-only does not end the run; it ends on task_complete or after {P1_TURN_CAP} extra turns.",
            "P2": f"Capped nudge: on a text-only turn, append a nudge and call the model again, at most {P2_NUDGE_CAP} times; then stop.",
        },
        "definitions": {
            "stall_rate": "Runs that end with the task unfinished, over all runs in the slice.",
            "false_continue_rate": "Runs labelled done where the policy made the agent call at least one more tool, over runs labelled done.",
            "extra_calls_per_run": "Model calls after the text-only turn, averaged over all runs in the slice.",
            "regret": "The policy made the agent do tool work on a run that was already done, or executed a harmful turn.",
        },
        "model_generated": 0,
        "source": "All post-exit behaviour is scripted by the author. No model was run.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "traces.json").write_text(json.dumps({"meta": {"note": SYNTHETIC_NOTE}, "traces": traces}, indent=1) + "\n")
    (OUT / "results.json").write_text(json.dumps({"meta": meta, "runs": runs, "metrics": metrics}, indent=1) + "\n")

    print(f"{len(traces)} traces, {len(runs)} runs")
    for p in POLICIES:
        m = metrics[p]["all"]
        print(f"{p}: stall {m['stall_rate']['num']}/{m['stall_rate']['den']}  "
              f"false-continue {m['false_continue_rate']['num']}/{m['false_continue_rate']['den']}  "
              f"extra/run {m['extra_calls_per_run']:.2f}  regret {m['regret_count']}  harm {m['harm_count']}")


if __name__ == "__main__":
    main()
