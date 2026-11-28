"""Print runs+metrics as JSON for a label override map (used by parity check)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from policies import evaluate  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
traces = json.loads((ROOT / "site/data/traces.json").read_text())["traces"]
labels = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
runs, metrics = evaluate(traces, labels)
print(json.dumps({"runs": runs, "metrics": metrics}))
