// Recompute every run and metric with the browser engine and compare to the
// Python-built results.json. Also checks relabel parity against Python by
// flipping every label (python3 sim/relabel_dump.py writes the reference).
//   node scripts/check_parity.mjs
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { evaluate } from "../site/engine.js";

import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("..", import.meta.url));
const { traces } = JSON.parse(readFileSync(root + "site/data/traces.json", "utf8"));
const results = JSON.parse(readFileSync(root + "site/data/results.json", "utf8"));

function deepEqual(a, b) {
  return JSON.stringify(sortDeep(a)) === JSON.stringify(sortDeep(b));
}
function sortDeep(x) {
  if (Array.isArray(x)) return x.map(sortDeep);
  if (x && typeof x === "object") return Object.fromEntries(Object.keys(x).sort().map((k) => [k, sortDeep(x[k])]));
  return x;
}

let fail = 0;
const js = evaluate(traces);
if (!deepEqual(js.runs, results.runs)) { console.error("FAIL runs differ"); fail++; }
if (!deepEqual(js.metrics, results.metrics)) { console.error("FAIL metrics differ"); fail++; }

// Flip every label and compare against Python on the same flip.
const flipped = Object.fromEntries(traces.map((t) => [t.id, t.label === "done" ? "stalled" : "done"]));
const py = JSON.parse(execFileSync("python3", [root + "sim/relabel_dump.py", JSON.stringify(flipped)], { encoding: "utf8" }));
const jsFlip = evaluate(traces, flipped);
if (!deepEqual(jsFlip.metrics, py.metrics) || !deepEqual(jsFlip.runs, py.runs)) { console.error("FAIL relabel parity"); fail++; }

console.log(fail ? `${fail} parity check(s) failed` : `parity OK: ${js.runs.length} runs, metrics and full relabel match Python`);
process.exit(fail ? 1 : 0);
