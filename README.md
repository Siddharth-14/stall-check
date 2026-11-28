# Stall Check

**Live demo:** https://stall-check.netlify.app

A static demo that replays 24 synthetic coding-agent traces under three exit policies and scores them. **Synthetic traces, scripted behaviour, labels by the author.** No model runs anywhere in this project.

## The problem

A ReAct-style agent loop usually treats "the model replied with no tool calls" as "the model is finished". Sometimes the model is not finished. It ends a turn mid-task with narration like *"Two of three files updated, I'll do the worker next"*, and the loop exits. An open LangChain forum thread ([ReactAgent loop exits prematurely when LLM returns text-only message with empty tool_calls mid-task](https://forum.langchain.com/t/reactagent-loop-exits-prematurely-when-llm-returns-text-only-message-with-empty-tool-calls-mid-task/4608)) reports this on a small share of long multi-step runs. Replies there suggest an explicit completion tool, a capped nudge, or forced tool choice. A trace shared in the thread also shows tool trouble behind the stall: literal grep fed regex, a glob that matches basenames only, and re-reads after context summarisation.

The traces here paraphrase that pattern. None of the thread's text is copied, and every file, repo and output is invented.

## What it does

Each trace ends on a text-only turn (`tool_calls: []`). Three policies decide what happens next:

| Policy | Rule |
|---|---|
| P0 default | A text-only turn ends the run. |
| P1 completion tool | Text-only does not end the run. The run ends when the model calls `task_complete`, or after 6 extra turns. |
| P2 capped nudge | On a text-only turn, append a nudge and call the model again, at most 2 times, then stop. |

What the model does after the text-only turn is **scripted per trace** (`after_done_tool`, `after_nudge`, plus an unscored `after_forced_tool`). Every block is marked `source: "scripted"`. The policies are deterministic replays of those scripts.

The page:
- opens on a stalled trace, with the three policy outcomes side by side
- has a trace picker for all 24 traces (12 clean, 12 with tool errors; 14 labelled stalled, 10 done)
- has an eval table with stall rate, false-continue rate, extra model calls per run and regret, each split by clean vs tool-error
- flags nudge regret: a policy made the agent do tool work on a run that was already done, or made an unrequested change
- has a relabel toggle on every trace that rescores everything in the browser
- loads only its own static files, enforced by a Content-Security-Policy of `default-src 'self'`. Inline script and style are allowed only so Netlify's required free-tier badge can render; it makes no requests off the site.

### Results with author labels (synthetic)

| Policy | Stall rate | False-continue rate | Extra calls per run | Regret (harm) |
|---|---|---|---|---|
| P0 default | 14/24 (58%) | 0/10 | 0.00 | 0 (0) |
| P1 completion tool | 5/24 (21%) | 2/10 | 2.33 | 2 (0) |
| P2 capped nudge | 3/24 (13%) | 4/10 | 3.33 | 4 (2) |

The trade-off the traces were written to show: P2 recovers the most stalls, but it nudges finished runs too, so it costs the most calls and causes the only harmful edits. P1 is cheaper on finished runs, but `task_complete` gives a blocked model an easy exit (3 false "done" claims). No exit policy fixes stalls caused by broken search tools or a missing dependency (E01, E03, E08).

## Limits (read before quoting any number)

- **Not a benchmark.** The author wrote the traces, the labels and the model's continuations to illustrate trade-offs. The numbers reflect those choices, not any model.
- **Conditioned sample.** Every trace ends on a text-only turn by construction, so the stall rates are conditional on that turn. They are not production rates; the thread reports about 5-8% of runs.
- **n = 24.** Differences of one or two traces move rates by 4-25 points.
- **No model output.** Optional step 3b (generating post-nudge replies with a small local model) was not done; `model_generated` is 0.
- **Forced tool choice is not scored.** It's shown per trace for reference only. Some providers reject it when extended thinking is on.
- Relabelling changes which runs count as finished. It does not change the scripted behaviour.

## The AI PM eval artifact

This repo is an eval artifact to read before you pick an exit policy, not a fix. What it shows:
1. **Metric definitions that pull against each other**: stall rate against false-continue rate and extra calls. A policy that only minimises stalls nudges finished runs.
2. **A slice that changes the story**: clean runs vs tool-error runs. Most residual stalls under P1 and P2 come from tool errors, which points at fixing tools, not at the exit rule.
3. **Label sensitivity**: flip any label in the page and watch the table move. Author-labelled evals should be shown with that lever.
4. **Seed-data QA**: `scripts/validate_data.py` recounts every run without importing the simulator. It checks label balance, that every policy disagreement has a stated reason, and that the rendered table matches.

The next step in a real setting matches the thread's own suggestion: take 20-30 real stalled runs, cut each one just before the text-only turn, resample that call 5-10 times per policy, and replace the scripts with those samples.

## How it runs for $0

- Python 3 standard library generates the data. Plain HTML, CSS and vanilla JS (ES modules) render it, with no build step, no backend and no API keys.
- Fonts (Schibsted Grotesk, JetBrains Mono; SIL OFL) are self-hosted in `site/fonts/`.
- Hosted on the Netlify free plan ($0, no card), publishing `site/` as-is (`netlify.toml`). The plan named Vercel Hobby; that login was tied to an email the author no longer has, so the demo moved to Netlify.

```sh
python3 sim/build.py                       # writes site/data/traces.json, results.json
python3 -m unittest discover -s tests      # policy unit tests
python3 scripts/validate_data.py           # seed-data QA
node scripts/check_parity.mjs              # browser engine == Python engine, incl. full relabel
python3 -m http.server -d site 8000        # open http://localhost:8000
```

## Layout

```
sim/traces_spec.py    hand-written traces and scripted continuations
sim/policies.py       P0/P1/P2 and scoring (Python)
sim/build.py          writes the JSON the page loads
site/engine.js        same policies and scoring in JS, used for relabel
site/                 the static page
scripts/              validation and parity checks
```

## Trace schema

```jsonc
{
  "id": "E05", "family": "clean | tool_error", "task": "...",
  "steps": [{ "type": "tool", "tool": "grep", "args": {}, "result": "...", "error": "optional" },
            { "type": "event", "event": "summarization" }],
  "final_turn": { "role": "assistant", "content": "...", "tool_calls": [], "stop_reason": "end_turn" },
  "label": "done | stalled", "label_reason": "...",
  "after_nudge":       { "source": "scripted", "nudge_text": "...", "episodes": [[turn...], [turn...]] },
  "after_done_tool":   { "source": "scripted", "turns": [turn...] },
  "after_forced_tool": { "source": "scripted", "scored": false, "turns": [turn...] },
  "why": "why the policies end differently"
}
// turn: {type: "tool", completes?, harm?} | {type: "text"} | {type: "done_tool"}
```
