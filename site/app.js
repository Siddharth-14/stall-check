import { evaluate, P1_TURN_CAP, P2_NUDGE_CAP } from "./engine.js";

const DEFAULT_TRACE = "E05";
const POLICY_INFO = {
  P0: { name: "Default exit", rule: "A text-only turn ends the run." },
  P1: { name: "Completion tool", rule: `Runs until the model calls task_complete, or ${P1_TURN_CAP} extra turns.` },
  P2: { name: "Capped nudge", rule: `Nudges the model after a text-only turn, up to ${P2_NUDGE_CAP} times, then stops.` },
};
const OUTCOME_TEXT = {
  completed: "Finished",
  completed_capped: "Finished, but hit the turn cap",
  false_done: "Called task_complete while unfinished",
  capped: `Hit the ${P1_TURN_CAP}-turn cap, unfinished`,
  stalled: "Stopped with the task unfinished",
};
const FAMILY = { clean: "Clean", tool_error: "Tool error" };

const $ = (sel, el = document) => el.querySelector(sel);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (r) => (r.value === null ? "n/a" : `${Math.round(r.value * 100)}%`);
const num = (x) => (x === null ? "n/a" : x.toFixed(2));

const state = { traces: [], byId: {}, author: null, labels: {}, current: DEFAULT_TRACE, scored: null };

async function load() {
  const [t, r] = await Promise.all([
    fetch("data/traces.json").then((x) => x.json()),
    fetch("data/results.json").then((x) => x.json()),
  ]);
  state.traces = t.traces;
  state.byId = Object.fromEntries(t.traces.map((x) => [x.id, x]));
  state.author = r;
  // The page shows the precomputed results until the viewer relabels.
  state.scored = { runs: r.runs, metrics: r.metrics };
  const fromHash = location.hash.slice(1).toUpperCase();
  if (state.byId[fromHash]) state.current = fromHash;
  renderDefs();
  renderAll();
  window.addEventListener("hashchange", () => {
    const id = location.hash.slice(1).toUpperCase();
    if (state.byId[id] && id !== state.current) { state.current = id; renderPicker(); renderTrace(); }
  });
}

const labelOf = (id) => state.labels[id] || state.byId[id].label;
const isRelabelled = (id) => Boolean(state.labels[id]) && state.labels[id] !== state.byId[id].label;

function rescore() {
  const overrides = Object.fromEntries(Object.keys(state.labels).filter(isRelabelled).map((id) => [id, state.labels[id]]));
  state.scored = Object.keys(overrides).length
    ? evaluate(state.traces, overrides)
    : { runs: state.author.runs, metrics: state.author.metrics };
}

function renderAll() { renderPicker(); renderTrace(); renderTable(); }

// ------------------------------------------------------------------ picker
function renderPicker() {
  const groups = ["clean", "tool_error"].map((fam) => {
    const chips = state.traces.filter((t) => t.family === fam).map((t) => {
      const lab = labelOf(t.id);
      return `<button type="button" class="chip" data-id="${t.id}" aria-pressed="${t.id === state.current}"
        aria-label="${t.id}, labelled ${lab}${isRelabelled(t.id) ? ", relabelled" : ""}">
        <span class="dot dot-${lab}"></span>${t.id}${isRelabelled(t.id) ? '<span class="relabel-mark" aria-hidden="true">*</span>' : ""}</button>`;
    }).join("");
    return `<div class="picker-group" role="group" aria-label="${FAMILY[fam]} traces"><h3>${FAMILY[fam]}</h3>${chips}</div>`;
  });
  const el = $("#picker");
  el.innerHTML = groups.join("");
  el.onclick = (e) => {
    const b = e.target.closest(".chip");
    if (!b) return;
    state.current = b.dataset.id;
    history.replaceState(null, "", "#" + state.current);
    renderPicker(); renderTrace();
    $(`.chip[data-id="${state.current}"]`).focus();
  };
}

// ------------------------------------------------------------------ trace
function argText(args) {
  if (!args) return "";
  const main = args.pattern ?? args.path ?? args.cmd;
  if (main !== undefined) return `"${main}"`;
  if (args.todos) return `[${args.todos.length} items]`;
  if (args.summary) return `"${args.summary}"`;
  return JSON.stringify(args);
}

function stepItem(s) {
  if (s.type === "event") return `<li class="is-event"><span class="event">Context summarised.</span> <span class="result">${esc(s.detail)}</span></li>`;
  const err = s.error ? ` <span class="err">${esc(s.error)}</span>` : "";
  return `<li class="${s.error ? "is-error" : ""}"><span class="call"><b>${esc(s.tool)}</b>(${esc(argText(s.args))})</span>${err}
    <span class="result">${esc(s.result)}</span></li>`;
}

function turnItem(t) {
  if (t.type === "text") return `<li class="say">${esc(t.content)}</li>`;
  if (t.type === "done_tool") return `<li><span class="call"><b>task_complete</b>(${esc(argText(t.args))})</span></li>`;
  const flags = (t.completes ? '<span class="flag flag-done">task now finished</span>' : "") +
    (t.harm ? '<span class="flag flag-harm">unrequested change</span>' : "") +
    (t.error ? ` <span class="err">${esc(t.error)}</span>` : "");
  return `<li><span class="call"><b>${esc(t.tool)}</b>(${esc(argText(t.args))})</span>${flags}<span class="result">${esc(t.result)}</span></li>`;
}

function laneBody(trace, policy, run) {
  if (policy === "P0") return `<li class="ends">Run ends on the text-only turn. No further calls.</li>`;
  if (policy === "P1") {
    const turns = trace.after_done_tool.turns.slice(0, P1_TURN_CAP);
    const items = [];
    for (const t of turns) { items.push(turnItem(t)); if (t.type === "done_tool") break; }
    const end = run.end_reason === "turn_cap" ? `Turn cap reached (${P1_TURN_CAP}).` : "task_complete ends the run.";
    return items.join("") + `<li class="ends">${end}</li>`;
  }
  const eps = trace.after_nudge.episodes.slice(0, P2_NUDGE_CAP);
  return eps.map((ep, i) => `<li class="nudge">Nudge ${i + 1} appended</li>` + ep.map(turnItem).join("")).join("") +
    `<li class="ends">Nudge cap reached; text-only turn ends the run.</li>`;
}

function renderTrace() {
  const t = state.byId[state.current];
  const lab = labelOf(t.id);
  const relabelled = isRelabelled(t.id);
  const runs = Object.fromEntries(state.scored.runs.filter((r) => r.trace_id === t.id).map((r) => [r.policy, r]));
  const other = lab === "done" ? "stalled" : "done";

  const lanes = ["P0", "P1", "P2"].map((p) => {
    const r = runs[p];
    const finished = r.task_complete;
    const regret = r.regret
      ? `<p class="regret">Regret: ${r.harm ? "made an unrequested change" : "extra tool work on a finished run"}</p>` : "";
    return `<article class="lane ${finished ? "is-finished" : "is-unfinished"}" aria-label="${p} ${POLICY_INFO[p].name}">
      <div class="lane-head"><h3><span>${p}</span>${POLICY_INFO[p].name}</h3><p>${POLICY_INFO[p].rule}</p></div>
      <ul class="lane-body">${laneBody(t, p, r)}</ul>
      <div class="lane-foot">
        <p class="outcome">${OUTCOME_TEXT[r.outcome]}</p>
        <p class="lane-stats">${r.extra_calls} extra model call${r.extra_calls === 1 ? "" : "s"}, ${r.extra_tool_calls} tool call${r.extra_tool_calls === 1 ? "" : "s"}${p === "P2" ? `, ${r.nudges} nudge${r.nudges === 1 ? "" : "s"}` : ""}</p>
        ${regret}
      </div>
    </article>`;
  }).join("");

  $("#trace").innerHTML = `
    <div class="trace-head">
      <div>
        <h2 class="trace-title"><span class="trace-id">${t.id}</span>${esc(t.task)}</h2>
        <p class="trace-meta">${FAMILY[t.family]} run, ${t.steps.length} steps before the text-only turn. Continuations are scripted, not model output.</p>
      </div>
      <div class="label-box">
        <p>Label: <span class="label-now is-${lab}">${lab}</span>${relabelled ? ` (author said ${t.label})` : ""}</p>
        <p>${relabelled ? "You relabelled this trace. Scores below use your label." : esc(t.label_reason)}</p>
        <button type="button" class="relabel" id="relabel">${relabelled ? `Restore author label (${t.label})` : `Relabel as ${other}`}</button>
      </div>
    </div>
    <ol class="steps" aria-label="Steps before the text-only turn">${t.steps.map(stepItem).join("")}
      <li class="final-item">
        <div class="final">
          <p class="final-tag">Text-only turn <code>tool_calls: []</code></p>
          <p class="final-text">“${esc(t.final_turn.content)}”</p>
        </div>
      </li>
    </ol>
    <div class="fork"><div class="lanes">${lanes}</div></div>
    <p class="why"><strong>Why they differ:</strong> ${esc(t.why)}</p>
    <details class="forced"><summary>Forced tool choice (reference, not scored)</summary>
      <p>With <code>tool_choice: required</code>, the model's next turn is scripted as: ${t.after_forced_tool.turns.map((x) => `<code>${esc(x.tool)}(${esc(argText(x.args))})</code>`).join(", ")}. It can't end a run on text, so it needs a separate done signal. Some providers reject forced tool choice when extended thinking is on.</p>
    </details>`;

  $("#relabel").onclick = () => {
    if (relabelled) delete state.labels[t.id];
    else state.labels[t.id] = other;
    rescore();
    renderAll();
    $("#relabel").focus();
  };
}

// ------------------------------------------------------------------ table
const SLICES = [["all", "All"], ["clean", "Clean"], ["tool_error", "Tool error"]];
const COLS = [
  { key: "stall_rate", title: "Stall rate", fmt: (m) => pct(m), sub: (m) => `${m.num}/${m.den}` },
  { key: "false_continue_rate", title: "False-continue rate", fmt: (m) => pct(m), sub: (m) => `${m.num}/${m.den}` },
  { key: "extra_calls_per_run", title: "Extra calls per run", fmt: (m) => num(m), sub: () => "" },
];

function renderTable() {
  const cur = state.scored.metrics, base = state.author.metrics;
  const nRel = Object.keys(state.labels).filter(isRelabelled).length;
  const head1 = `<tr><th rowspan="2" scope="col">Policy</th>${COLS.map((c) => `<th colspan="3" scope="colgroup" class="grp">${c.title}</th>`).join("")}<th colspan="2" scope="colgroup" class="grp">Regret</th></tr>`;
  const head2 = `<tr>${COLS.map(() => SLICES.map(([, n], i) => `<th scope="col" class="${i === 0 ? "grp" : ""}">${n}</th>`).join("")).join("")}<th scope="col" class="grp">Runs</th><th scope="col">With harm</th></tr>`;
  const rows = ["P0", "P1", "P2"].map((p) => {
    const cells = COLS.map((c) => SLICES.map(([s], i) => {
      const m = cur[p][s][c.key], b = base[p][s][c.key];
      const changed = JSON.stringify(m) !== JSON.stringify(b);
      return `<td class="${i === 0 ? "grp " : ""}${changed ? "changed" : ""}">${c.fmt(m)}<span class="n">${c.sub(m)}</span>${changed ? `<span class="was">author: ${c.fmt(b)}</span>` : ""}</td>`;
    }).join("")).join("");
    const rg = cur[p].all.regret_count, rgb = base[p].all.regret_count;
    const hm = cur[p].all.harm_count, hmb = base[p].all.harm_count;
    return `<tr><th scope="row"><span>${p}</span>${POLICY_INFO[p].name}</th>${cells}
      <td class="grp ${rg !== rgb ? "changed" : ""}">${rg}<span class="n">of ${state.traces.length}</span>${rg !== rgb ? `<span class="was">author: ${rgb}</span>` : ""}</td>
      <td class="${hm !== hmb ? "changed" : ""}">${hm}${hm !== hmb ? `<span class="was">author: ${hmb}</span>` : ""}</td></tr>`;
  }).join("");
  $("#eval-caption").textContent = `Synthetic numbers: 24 author-written traces (12 clean, 12 with tool errors), scripted continuations, author labels${nRel ? `, ${nRel} relabelled by you` : ""}. Recomputed in your browser.`;
  $("#eval-table").innerHTML = `<thead>${head1}${head2}</thead><tbody>${rows}</tbody>`;

  const st = $("#relabel-status");
  st.innerHTML = nRel
    ? `${nRel} trace${nRel === 1 ? "" : "s"} relabelled by you; changed cells show the author value.<button type="button" id="reset">Reset to author labels</button>`
    : `Using author labels: ${state.traces.filter((t) => t.label === "stalled").length} stalled, ${state.traces.filter((t) => t.label === "done").length} done. Relabel any trace above to rescore.`;
  const reset = $("#reset");
  if (reset) reset.onclick = () => { state.labels = {}; rescore(); renderAll(); };
}

function renderDefs() {
  const d = state.author.meta.definitions;
  const rows = [
    ["Stall rate", d.stall_rate],
    ["False-continue rate", d.false_continue_rate],
    ["Extra calls per run", d.extra_calls_per_run],
    ["Regret", d.regret + " A nudge-regret is a regret under P2."],
  ];
  $("#defs").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");
}

load().catch((err) => {
  $("#trace").innerHTML = `<p>Couldn't load the trace data (${esc(err.message)}). Serve the site folder over HTTP, for example <code>python3 -m http.server -d site</code>, and reload.</p>`;
});
