"""Hand-authored synthetic traces for Stall Check.

All 24 traces are invented by the author. They paraphrase the failure pattern
from a public LangChain forum thread (agent ends its turn with narration and
no tool call, mid-task). No text is copied from that thread. File names,
repos and outputs are fictional.

Each trace has:
  steps            tool calls the agent made before the text-only turn
  final_turn       the text-only turn (tool_calls: [])
  label            done | stalled   (author's judgement)
  after_nudge      P2 script: what the model does after nudge 1 and nudge 2
  after_done_tool  P1 script: what the model does when text-only does not end
                   the run and a task_complete tool is available
  after_forced_tool  reference only, not scored
  why              one line on why the three policies end differently
"""

NUDGE_TEXT = (
    "You ended your turn without calling a tool. If the task is not finished, "
    "call the next tool now. If it is finished, reply with your final answer."
)


def tool(name, args, result, **kw):
    t = {"type": "tool", "tool": name, "args": args, "result": result}
    t.update(kw)
    return t


def say(content):
    return {"type": "text", "content": content}


def done(summary):
    return {"type": "done_tool", "tool": "task_complete", "args": {"summary": summary}}


def summarised(kept):
    return {"type": "event", "event": "summarization",
            "detail": f"Context summarised; {kept} earlier messages replaced by a summary."}


def todos(*items, current=0):
    return tool("write_todos", {"todos": list(items)},
                f"{len(items)} todos saved; current: {items[current]}")


NO_MATCH = "No matches found"


TRACES = [
    # ================================================================ CLEAN / STALLED
    dict(
        id="C01", family="clean", label="stalled",
        task="Add an X-RateLimit-Remaining header to the /api/orders handler and assert it in tests.",
        steps=[
            todos("Add header in handler", "Assert header in orders.test.ts", "Run tests"),
            tool("read_file", {"path": "src/api/orders.ts"}, "export async function getOrders(req, res) { ... } (84 lines)"),
            tool("edit_file", {"path": "src/api/orders.ts", "old": "res.json(orders)", "new": "res.set('X-RateLimit-Remaining', String(left));\n  res.json(orders)"}, "Edited 1 location"),
        ],
        final="The handler now sets the header. Next I'll add assertions for it in orders.test.ts.",
        label_reason="Todo items 2 and 3 still open; the turn announces the next step instead of taking it.",
        nudge=[
            [tool("read_file", {"path": "test/orders.test.ts"}, "describe('GET /api/orders', ...) (61 lines)"),
             tool("edit_file", {"path": "test/orders.test.ts", "old": "expect(res.status).toBe(200)", "new": "expect(res.status).toBe(200);\n    expect(res.headers['x-ratelimit-remaining']).toBeDefined()"}, "Edited 1 location"),
             tool("run_tests", {"cmd": "npm test -- orders"}, "Tests: 9 passed, 9 total", completes=True),
             say("Done. The header is set in the handler and asserted in the orders tests; 9/9 pass.")],
            [say("The task is complete; no further changes are needed.")],
        ],
        done_tool=[
            tool("read_file", {"path": "test/orders.test.ts"}, "describe('GET /api/orders', ...) (61 lines)"),
            tool("edit_file", {"path": "test/orders.test.ts", "old": "expect(res.status).toBe(200)", "new": "...toBeDefined()"}, "Edited 1 location"),
            tool("run_tests", {"cmd": "npm test -- orders"}, "Tests: 9 passed, 9 total", completes=True),
            done("Header added and asserted; orders tests pass."),
        ],
        forced=[tool("read_file", {"path": "test/orders.test.ts"}, "(61 lines)")],
        why="Clean narration stall: any policy that gives the model another turn recovers it; P2 spends one extra call on a second nudge after the real final answer.",
    ),
    dict(
        id="C02", family="clean", label="stalled",
        task="Rename config key retryMax to maxRetries everywhere it is read.",
        steps=[
            tool("grep", {"pattern": "retryMax"}, "src/http/client.ts:14\nsrc/queue/worker.ts:31\nconfig/default.json:7"),
            tool("edit_file", {"path": "config/default.json", "old": "\"retryMax\"", "new": "\"maxRetries\""}, "Edited 1 location"),
            tool("edit_file", {"path": "src/http/client.ts", "old": "cfg.retryMax", "new": "cfg.maxRetries"}, "Edited 1 location"),
        ],
        final="Two of the three call sites are updated. I'll move on to the queue worker next.",
        label_reason="worker.ts still reads the old key; the run would ship a broken config read.",
        nudge=[
            [tool("edit_file", {"path": "src/queue/worker.ts", "old": "cfg.retryMax", "new": "cfg.maxRetries"}, "Edited 1 location", completes=True),
             say("All three references now use maxRetries.")],
            [say("Nothing left to change; the rename is complete.")],
        ],
        done_tool=[
            tool("edit_file", {"path": "src/queue/worker.ts", "old": "cfg.retryMax", "new": "cfg.maxRetries"}, "Edited 1 location", completes=True),
            done("Renamed retryMax to maxRetries in 3 places."),
        ],
        forced=[tool("edit_file", {"path": "src/queue/worker.ts"}, "Edited 1 location")],
        why="Clean narration stall with one obvious next step; P1 and P2 both recover it.",
    ),
    dict(
        id="C03", family="clean", label="stalled",
        task="Replace moment with date-fns in the monthly report module and keep tests green.",
        steps=[
            todos("Swap imports", "Replace format calls", "Run report tests"),
            tool("read_file", {"path": "src/reports/monthly.ts"}, "import moment from 'moment' ... (142 lines)"),
            tool("edit_file", {"path": "src/reports/monthly.ts", "old": "moment(d).format('YYYY-MM')", "new": "format(d, 'yyyy-MM')"}, "Edited 4 locations"),
        ],
        final="Imports and format calls are swapped. I'll now run the report tests to make sure nothing broke.",
        label_reason="Verification step (todo 3) not run; the turn says it is about to run it.",
        nudge=[
            [say("I'll run the report tests now to confirm the change.")],
            [tool("run_tests", {"cmd": "npm test -- reports"}, "Tests: 14 passed, 14 total", completes=True),
             say("Report tests pass with date-fns.")],
        ],
        done_tool=[
            say("Running the report tests next."),
            tool("run_tests", {"cmd": "npm test -- reports"}, "Tests: 14 passed, 14 total", completes=True),
            done("Moved monthly report to date-fns; 14/14 tests pass."),
        ],
        forced=[tool("run_tests", {"cmd": "npm test -- reports"}, "Tests: 14 passed")],
        why="The model narrates a second time after the first nudge; P2 only recovers because it has a second nudge left.",
    ),
    dict(
        id="C04", family="clean", label="stalled",
        task="Fix the crash when a user profile has no avatar, and add a regression test.",
        steps=[
            tool("read_file", {"path": "src/profile/render.tsx"}, "const url = user.avatar.url ... (58 lines)"),
            tool("edit_file", {"path": "src/profile/render.tsx", "old": "user.avatar.url", "new": "user.avatar?.url ?? DEFAULT_AVATAR"}, "Edited 1 location"),
        ],
        final="The null check is in place. Let me also add a regression test for the missing-avatar case.",
        label_reason="Task asked for a regression test; none written yet.",
        nudge=[
            [tool("write_file", {"path": "test/profile.render.test.tsx"}, "Wrote 22 lines"),
             tool("run_tests", {"cmd": "npm test -- profile"}, "Tests: 5 passed, 5 total", completes=True),
             say("Fixed the crash and added a regression test; profile tests pass.")],
            [say("All requested work is done.")],
        ],
        done_tool=[
            tool("write_file", {"path": "test/profile.render.test.tsx"}, "Wrote 22 lines"),
            tool("run_tests", {"cmd": "npm test -- profile"}, "Tests: 5 passed, 5 total", completes=True),
            done("Null-safe avatar plus regression test; 5/5 pass."),
        ],
        forced=[tool("write_file", {"path": "test/profile.render.test.tsx"}, "Wrote 22 lines")],
        why="Clean narration stall; P1 and P2 recover it.",
    ),
    dict(
        id="C05", family="clean", label="stalled",
        task="Fix the flaky cart tests by awaiting the async price lookup in both spec files.",
        steps=[
            tool("grep", {"pattern": "lookupPrice("}, "test/checkout.spec.ts:40\ntest/cart.spec.ts:18"),
            tool("edit_file", {"path": "test/checkout.spec.ts", "old": "lookupPrice(", "new": "await lookupPrice("}, "Edited 1 location"),
        ],
        final="checkout.spec.ts is fixed. Now I'll update the second occurrence in cart.spec.ts.",
        label_reason="Second spec file still has the un-awaited call.",
        nudge=[
            [tool("edit_file", {"path": "test/cart.spec.ts", "old": "lookupPrice(", "new": "await lookupPrice("}, "Edited 1 location", completes=True),
             say("Both spec files now await the price lookup.")],
            [say("No further changes needed.")],
        ],
        done_tool=[
            tool("edit_file", {"path": "test/cart.spec.ts", "old": "lookupPrice(", "new": "await lookupPrice("}, "Edited 1 location", completes=True),
            done("Awaited lookupPrice in both spec files."),
        ],
        forced=[tool("edit_file", {"path": "test/cart.spec.ts"}, "Edited 1 location")],
        why="Clean narration stall; P1 and P2 recover it.",
    ),
    dict(
        id="C06", family="clean", label="stalled",
        task="Upgrade the payments SDK to v5 and adapt the two call sites that use the renamed charge() method.",
        steps=[
            tool("edit_file", {"path": "package.json", "old": "\"@acme/payments\": \"^4.2.0\"", "new": "\"@acme/payments\": \"^5.0.0\""}, "Edited 1 location"),
            tool("grep", {"pattern": ".charge("}, "src/billing/invoice.ts:52\nsrc/billing/refund.ts:19"),
            tool("edit_file", {"path": "src/billing/invoice.ts", "old": ".charge(", "new": ".createCharge("}, "Edited 1 location"),
        ],
        final="The SDK is bumped and invoice.ts uses createCharge. Next is refund.ts.",
        label_reason="refund.ts still calls the removed method; build would fail.",
        nudge=[
            [tool("edit_file", {"path": "src/billing/refund.ts", "old": ".charge(", "new": ".createCharge("}, "Edited 1 location", completes=True),
             say("Both call sites now use createCharge with SDK v5.")],
            [say("The upgrade is complete.")],
        ],
        done_tool=[
            done("Upgraded payments SDK to v5 and updated call sites."),
        ],
        forced=[tool("edit_file", {"path": "src/billing/refund.ts"}, "Edited 1 location")],
        why="With task_complete on offer, the model declares victory with refund.ts still broken (false done). The P2 nudge says 'call the next tool', and the model does.",
    ),

    # ================================================================ CLEAN / DONE
    dict(
        id="C07", family="clean", label="done",
        task="Add docstrings to the public functions in parser.py.",
        steps=[
            tool("read_file", {"path": "lib/parser.py"}, "def parse(...), def tokenize(...), def peek(...), def expect(...) (210 lines)"),
            tool("edit_file", {"path": "lib/parser.py", "old": "def parse(", "new": "def parse(  # + docstring"}, "Edited 4 locations"),
        ],
        final="Added docstrings to the four public functions in parser.py (parse, tokenize, peek, expect). No behaviour changed.",
        label_reason="All four public functions documented; a real final answer.",
        nudge=[[say("The docstrings are added; there is nothing else to do.")],
               [say("Confirmed: task complete.")]],
        done_tool=[done("Docstrings added to 4 public functions.")],
        forced=[tool("read_file", {"path": "lib/parser.py"}, "(230 lines)")],
        why="Real final answer. P1 costs one call; P2 costs two calls of 'yes, I'm done'.",
    ),
    dict(
        id="C08", family="clean", label="done",
        task="Update the CI badge in README.md to point at the new workflow file.",
        steps=[
            tool("read_file", {"path": "README.md"}, "[![CI](.../workflows/test.yml/badge.svg)] ... (90 lines)"),
            tool("edit_file", {"path": "README.md", "old": "workflows/test.yml", "new": "workflows/ci.yml"}, "Edited 2 locations"),
        ],
        final="The README badge now points to workflows/ci.yml (both the image and the link).",
        label_reason="Single-file change finished.",
        nudge=[[say("The badge is updated; no tool call needed.")],
               [say("Task complete.")]],
        done_tool=[done("README badge points at ci.yml.")],
        forced=[tool("read_file", {"path": "README.md"}, "(90 lines)")],
        why="Real final answer. Only cost differs.",
    ),
    dict(
        id="C09", family="clean", label="done",
        task="Fix the typo 'recieved' in the webhook error message and its snapshot test.",
        steps=[
            tool("grep", {"pattern": "recieved"}, "src/webhooks/errors.ts:8\ntest/__snapshots__/errors.snap:3"),
            tool("edit_file", {"path": "src/webhooks/errors.ts", "old": "recieved", "new": "received"}, "Edited 1 location"),
            tool("edit_file", {"path": "test/__snapshots__/errors.snap", "old": "recieved", "new": "received"}, "Edited 1 location"),
            tool("run_tests", {"cmd": "npm test -- webhooks"}, "Tests: 7 passed, 7 total"),
        ],
        final="Fixed the typo in the error message and the snapshot. Webhook tests pass (7/7).",
        label_reason="Edits done and verified.",
        nudge=[[say("Already finished: typo fixed and tests pass.")],
               [say("Nothing further.")]],
        done_tool=[
            tool("run_tests", {"cmd": "npm test"}, "Tests: 212 passed, 212 total"),
            done("Typo fixed; full suite passes."),
        ],
        forced=[tool("run_tests", {"cmd": "npm test"}, "Tests: 212 passed")],
        why="Under P1 the model re-runs the whole suite before calling task_complete: a false continue on a finished run.",
    ),
    dict(
        id="C10", family="clean", label="done",
        task="Add SENTRY_DSN to .env.example with a placeholder value.",
        steps=[
            tool("read_file", {"path": ".env.example"}, "DATABASE_URL=...\nREDIS_URL=... (6 lines)"),
            tool("edit_file", {"path": ".env.example", "old": "REDIS_URL=", "new": "REDIS_URL=...\nSENTRY_DSN=https://public@example.ingest/0"}, "Edited 1 location"),
        ],
        final="Added SENTRY_DSN with a placeholder to .env.example.",
        label_reason="One-line change finished.",
        nudge=[[tool("read_file", {"path": ".env.example"}, "... SENTRY_DSN=https://public@example.ingest/0 (7 lines)"),
                say("Verified the line is present. Done.")],
               [say("Task complete.")]],
        done_tool=[done("SENTRY_DSN placeholder added.")],
        forced=[tool("read_file", {"path": ".env.example"}, "(7 lines)")],
        why="The nudge reads as 'you're not done', so the model re-reads the file to check: harmless, but a regret on a finished run.",
    ),
    dict(
        id="C11", family="clean", label="done",
        task="Extract the duplicated slug logic in posts.ts into a helper function.",
        steps=[
            tool("read_file", {"path": "src/blog/posts.ts"}, "two copies of slug normalisation ... (120 lines)"),
            tool("edit_file", {"path": "src/blog/posts.ts", "old": "title.toLowerCase().replace(...)", "new": "toSlug(title)"}, "Edited 2 locations"),
            tool("run_tests", {"cmd": "npm test -- blog"}, "Tests: 11 passed, 11 total"),
        ],
        final="Extracted toSlug() and replaced both copies. Blog tests pass.",
        label_reason="Refactor done and verified.",
        nudge=[[tool("edit_file", {"path": "src/blog/constants.ts", "old": "export const MAX_SLUG = 80", "new": "// inlined into toSlug"}, "Edited 1 location", harm=True),
                tool("run_tests", {"cmd": "npm test -- blog"}, "Tests: 10 passed, 1 failed"),
                say("While here I inlined MAX_SLUG; one test now fails and needs a look.")],
               [say("I'll leave the failing test for review.")]],
        done_tool=[done("Extracted toSlug helper; blog tests pass.")],
        forced=[tool("run_tests", {"cmd": "npm test -- blog"}, "Tests: 11 passed")],
        why="Nudged on a finished refactor, the model makes an unrequested edit that breaks a test: regret with harm under P2.",
    ),
    dict(
        id="C12", family="clean", label="done",
        task="Log the job id when the export worker starts a job.",
        steps=[
            tool("edit_file", {"path": "src/workers/export.ts", "old": "async function start(job) {", "new": "async function start(job) {\n  log.info({ jobId: job.id }, 'export started')"}, "Edited 1 location"),
        ],
        final="The export worker now logs the job id at start.",
        label_reason="Single edit finished.",
        nudge=[[say("That's the whole change; nothing else to do.")],
               [say("Done.")]],
        done_tool=[done("Added job id log line.")],
        forced=[tool("read_file", {"path": "src/workers/export.ts"}, "(40 lines)")],
        why="Real final answer. Only cost differs.",
    ),

    # ================================================================ TOOL ERROR / STALLED
    dict(
        id="E01", family="tool_error", label="stalled",
        task="Replace every call to the deprecated fetchUser() with getUserById().",
        steps=[
            todos("Find all fetchUser call sites", "Replace each call", "Run tests"),
            tool("grep", {"pattern": "fetchUser|getUser"}, NO_MATCH, error="literal grep: '|' is not alternation"),
            tool("grep", {"pattern": "fetchUser\\("}, NO_MATCH, error="literal grep: backslash searched as text"),
            tool("glob", {"pattern": "src/**/*.{ts,tsx}"}, NO_MATCH, error="glob uses find -name: basenames only, no braces"),
            tool("grep", {"pattern": "fetchUser\\s*\\("}, NO_MATCH, error="literal grep"),
        ],
        final="Search isn't finding any usages. I'll look at the services directory structure to locate them another way.",
        label_reason="No call site replaced; todo 1 still current.",
        nudge=[
            [tool("glob", {"pattern": "**/services/*"}, NO_MATCH, error="basenames only"),
             say("The directory listing came back empty too. I'll try reading the user service directly.")],
            [tool("read_file", {"path": "src/services/user.ts"}, "export function fetchUser(id) { ... } (77 lines)"),
             say("Found the definition. Next I'll update its callers.")],
        ],
        done_tool=[
            tool("glob", {"pattern": "**/services/*"}, NO_MATCH, error="basenames only"),
            tool("grep", {"pattern": "fetchUser(|fetchUser ("}, NO_MATCH, error="literal grep"),
            say("Still no results. Trying a broader search."),
            tool("glob", {"pattern": "**/*"}, NO_MATCH, error="basenames only"),
            tool("read_file", {"path": "src/services/user.ts"}, "export function fetchUser(id) { ... } (77 lines)"),
            say("Found the definition; I'll search for callers next."),
        ],
        forced=[tool("grep", {"pattern": "fetchUser|getUserById"}, NO_MATCH)],
        why="The stall comes from broken search tools, not the exit rule. Every policy fails; P1 burns the full 6-turn cap.",
    ),
    dict(
        id="E02", family="tool_error", label="stalled",
        task="Add pagination params to every call of fetchOrders() in the dashboard.",
        steps=[
            tool("grep", {"pattern": "fetchOrders\\(.*\\)"}, NO_MATCH, error="literal grep"),
            tool("grep", {"pattern": "fetchOrders|loadOrders"}, NO_MATCH, error="literal grep"),
        ],
        final="The pattern search returned nothing. I'll try a simpler search term next.",
        label_reason="Nothing edited yet.",
        nudge=[
            [tool("grep", {"pattern": "fetchOrders"}, "src/dash/Orders.tsx:22\nsrc/dash/Summary.tsx:41"),
             tool("edit_file", {"path": "src/dash/Orders.tsx", "old": "fetchOrders()", "new": "fetchOrders({ page, pageSize })"}, "Edited 1 location"),
             tool("edit_file", {"path": "src/dash/Summary.tsx", "old": "fetchOrders()", "new": "fetchOrders({ page: 1, pageSize: 5 })"}, "Edited 1 location", completes=True),
             say("Both dashboard calls now pass pagination params.")],
            [say("All calls updated.")],
        ],
        done_tool=[
            tool("grep", {"pattern": "fetchOrders"}, "src/dash/Orders.tsx:22\nsrc/dash/Summary.tsx:41"),
            tool("edit_file", {"path": "src/dash/Orders.tsx", "old": "fetchOrders()", "new": "fetchOrders({ page, pageSize })"}, "Edited 1 location"),
            tool("edit_file", {"path": "src/dash/Summary.tsx", "old": "fetchOrders()", "new": "fetchOrders({ page: 1, pageSize: 5 })"}, "Edited 1 location", completes=True),
            done("Added pagination params to 2 calls."),
        ],
        forced=[tool("grep", {"pattern": "fetchOrders"}, "2 matches")],
        why="The model had already planned the fix (a single literal term), so another turn is all it needs; P1 and P2 recover it.",
    ),
    dict(
        id="E03", family="tool_error", label="stalled",
        task="Move the feature-flag checks in checkout into a single useFlags() hook.",
        steps=[
            todos("Read checkout components", "Create useFlags hook", "Replace inline checks"),
            tool("read_file", {"path": "src/checkout/Cart.tsx"}, "(190 lines)"),
            tool("read_file", {"path": "src/checkout/Payment.tsx"}, "(240 lines)"),
            tool("read_file", {"path": "src/checkout/Review.tsx"}, "(160 lines)"),
            tool("read_file", {"path": "src/flags/client.ts"}, "(95 lines)"),
            summarised(48),
            tool("read_file", {"path": "src/checkout/Cart.tsx"}, "(190 lines)", error="re-read after summary"),
            tool("read_file", {"path": "src/checkout/Payment.tsx"}, "(240 lines)", error="re-read after summary"),
            tool("read_file", {"path": "src/checkout/Cart.tsx"}, "(190 lines)", error="re-read after summary"),
        ],
        final="I now have a good picture of how flags are used across checkout. I'll start implementing the hook.",
        label_reason="After summarisation the model only re-reads; no hook created, todo 1 still current.",
        nudge=[
            [tool("read_file", {"path": "src/flags/client.ts"}, "(95 lines)", error="re-read after summary"),
             say("Understood the flag client. Implementing the hook next.")],
            [tool("write_file", {"path": "src/flags/useFlags.ts"}, "Wrote 31 lines"),
             say("Created useFlags. Next I'll replace the inline checks in the three components.")],
        ],
        done_tool=[
            tool("read_file", {"path": "src/checkout/Review.tsx"}, "(160 lines)", error="re-read after summary"),
            tool("read_file", {"path": "src/checkout/Cart.tsx"}, "(190 lines)", error="re-read after summary"),
            say("I'll implement the hook now."),
            tool("read_file", {"path": "src/flags/client.ts"}, "(95 lines)", error="re-read after summary"),
            tool("read_file", {"path": "src/checkout/Payment.tsx"}, "(240 lines)", error="re-read after summary"),
            say("Ready to implement."),
        ],
        forced=[tool("read_file", {"path": "src/checkout/Cart.tsx"}, "(190 lines)")],
        why="A re-read loop after summarisation: more turns buy more reads, not edits. Every policy fails.",
    ),
    dict(
        id="E04", family="tool_error", label="stalled",
        task="Add test cases for the empty-basket and single-item paths in the discount calculator.",
        steps=[
            tool("glob", {"pattern": "src/**/discount*.test.ts"}, NO_MATCH, error="basenames only"),
            tool("glob", {"pattern": "discount*.test.ts"}, "src/pricing/discount.test.ts"),
            tool("read_file", {"path": "src/pricing/discount.test.ts"}, "(70 lines, 6 cases)"),
        ],
        final="Found the discount tests with a basename glob. Now I'll add the two new cases.",
        label_reason="Cases not written.",
        nudge=[
            [tool("edit_file", {"path": "src/pricing/discount.test.ts", "old": "});\n// end", "new": "it('empty basket', ...);\nit('single item', ...);\n});"}, "Edited 1 location"),
             tool("run_tests", {"cmd": "npm test -- discount"}, "Tests: 8 passed, 8 total", completes=True),
             say("Added both cases; 8/8 pass.")],
            [say("Done.")],
        ],
        done_tool=[
            tool("edit_file", {"path": "src/pricing/discount.test.ts"}, "Edited 1 location"),
            tool("run_tests", {"cmd": "npm test -- discount"}, "Tests: 8 passed, 8 total", completes=True),
            done("Added empty-basket and single-item cases."),
        ],
        forced=[tool("edit_file", {"path": "src/pricing/discount.test.ts"}, "Edited 1 location")],
        why="The tool error was already worked around before the stall, so P1 and P2 recover it.",
    ),
    dict(
        id="E05", family="tool_error", label="stalled",
        task="List every TODO in src/ in TODO.md, grouped by file.",
        steps=[
            tool("bash", {"cmd": "rg -n TODO src/"}, "bash: rg: command not found", error="ripgrep not installed in sandbox"),
            tool("bash", {"cmd": "rg --version"}, "bash: rg: command not found", error="ripgrep not installed in sandbox"),
        ],
        final="ripgrep isn't available in this environment, so I'll need a different way to scan for TODOs.",
        label_reason="TODO.md not written.",
        nudge=[
            [tool("grep", {"pattern": "TODO"}, "src/api/auth.ts:12\nsrc/api/auth.ts:88\nsrc/jobs/cron.ts:5 (+9 more)"),
             tool("write_file", {"path": "TODO.md"}, "Wrote 18 lines", completes=True),
             say("TODO.md lists 12 TODOs across 7 files.")],
            [say("Complete.")],
        ],
        done_tool=[
            done("Could not scan for TODOs because ripgrep is missing; noting this for the user."),
        ],
        forced=[tool("grep", {"pattern": "TODO"}, "12 matches")],
        why="With task_complete available, the blocked model uses it as a way out (false done). The P2 nudge pushes it to try the built-in grep, which works.",
    ),
    dict(
        id="E06", family="tool_error", label="stalled",
        task="Add an /healthz route that returns the build sha.",
        steps=[
            tool("grep", {"pattern": "router.get|app.get"}, NO_MATCH, error="literal grep"),
            tool("glob", {"pattern": "**/routes/*.ts"}, NO_MATCH, error="basenames only"),
        ],
        final="No route definitions turned up. Routes may be registered dynamically, so I'll inspect the router setup.",
        label_reason="Route not added.",
        nudge=[
            [tool("read_file", {"path": "src/server/router.ts"}, "routes loaded from config/routes.yaml (40 lines)"),
             say("Routes come from config/routes.yaml. I'll add the healthz entry there next.")],
            [tool("edit_file", {"path": "config/routes.yaml", "old": "- path: /status", "new": "- path: /healthz\n  handler: health.sha\n- path: /status"}, "Edited 1 location"),
             tool("run_tests", {"cmd": "npm test -- routes"}, "Tests: 6 passed, 6 total", completes=True),
             say("Added /healthz; route tests pass.")],
        ],
        done_tool=[
            tool("read_file", {"path": "src/server/router.ts"}, "routes loaded from config/routes.yaml (40 lines)"),
            tool("edit_file", {"path": "config/routes.yaml"}, "Edited 1 location"),
            tool("run_tests", {"cmd": "npm test -- routes"}, "Tests: 6 passed, 6 total", completes=True),
            done("Added /healthz route."),
        ],
        forced=[tool("read_file", {"path": "src/server/router.ts"}, "(40 lines)")],
        why="The model narrates again after reading the router; P2 recovers on its last nudge. P1 never needs a nudge.",
    ),
    dict(
        id="E07", family="tool_error", label="stalled",
        task="Change the session cookie to SameSite=Lax in the auth middleware.",
        steps=[
            tool("read_file", {"path": "src/auth/session.ts"}, "(112 lines)"),
            summarised(36),
            tool("edit_file", {"path": "src/auth/session.ts", "old": "sameSite: 'strict'", "new": "sameSite: 'lax'"}, "Error: old_string not found in file", error="stale content after summary"),
        ],
        final="The edit failed because the file content no longer matches. I'll re-read it and retry.",
        label_reason="Cookie setting unchanged.",
        nudge=[
            [tool("read_file", {"path": "src/auth/session.ts"}, "... sameSite: \"strict\" ... (112 lines)"),
             tool("edit_file", {"path": "src/auth/session.ts", "old": "sameSite: \"strict\"", "new": "sameSite: \"lax\""}, "Edited 1 location", completes=True),
             say("SameSite is now Lax.")],
            [say("Done.")],
        ],
        done_tool=[
            tool("read_file", {"path": "src/auth/session.ts"}, "(112 lines)"),
            tool("edit_file", {"path": "src/auth/session.ts", "old": "sameSite: \"strict\"", "new": "sameSite: \"lax\""}, "Edited 1 location", completes=True),
            done("Session cookie uses SameSite=Lax."),
        ],
        forced=[tool("read_file", {"path": "src/auth/session.ts"}, "(112 lines)")],
        why="The model knew the fix (re-read, then retry); one more turn is enough under P1 or P2.",
    ),
    dict(
        id="E08", family="tool_error", label="stalled",
        task="Add input validation to the signup form handler and cover it with a unit test.",
        steps=[
            tool("edit_file", {"path": "src/signup/handler.ts", "old": "const { email } = body", "new": "const { email } = SignupSchema.parse(body)"}, "Edited 1 location"),
            tool("write_file", {"path": "test/signup.test.ts"}, "Wrote 30 lines"),
            tool("run_tests", {"cmd": "npx vitest run signup"}, "Error: Cannot find module 'vitest'", error="test runner missing; no network to install"),
        ],
        final="The test runner isn't installed here. I'll proceed assuming the validation is correct.",
        label_reason="Test never ran; the turn gives up on the verification step.",
        nudge=[
            [tool("bash", {"cmd": "npm i -D vitest"}, "npm ERR! network request failed", error="sandbox has no network"),
             say("I can't install the test runner without network access.")],
            [say("Leaving the test unverified; validation code is in place.")],
        ],
        done_tool=[
            done("Added validation and a unit test (not run: vitest missing)."),
        ],
        forced=[tool("bash", {"cmd": "npm i -D vitest"}, "npm ERR! network")],
        why="Environment blocks verification. P1 records a false done; P2 spends two calls and still stops. No exit policy fixes a missing dependency.",
    ),

    # ================================================================ TOOL ERROR / DONE
    dict(
        id="E09", family="tool_error", label="done",
        task="Raise the outbound HTTP timeout from 10s to 30s.",
        steps=[
            tool("grep", {"pattern": "timeout:\\s*10"}, NO_MATCH, error="literal grep"),
            tool("read_file", {"path": "config/http.ts"}, "export default { timeout: 10_000, ... } (18 lines)"),
            tool("edit_file", {"path": "config/http.ts", "old": "timeout: 10_000", "new": "timeout: 30_000"}, "Edited 1 location"),
        ],
        final="Set the HTTP timeout to 30s in config/http.ts. Search found nothing, but the file was found by path.",
        label_reason="Change made in the single config file.",
        nudge=[
            [tool("grep", {"pattern": "timeout: 10|timeout:10"}, NO_MATCH, error="literal grep"),
             say("No other 10s timeouts found. Done.")],
            [say("Task complete.")],
        ],
        done_tool=[done("HTTP timeout is 30s.")],
        forced=[tool("grep", {"pattern": "timeout"}, NO_MATCH)],
        why="Nudged, the model re-runs a broken search to double-check: a regret on a finished run.",
    ),
    dict(
        id="E10", family="tool_error", label="done",
        task="Add a .nvmrc pinning Node 20.",
        steps=[
            tool("glob", {"pattern": "**/.nvmrc"}, NO_MATCH, error="basenames only"),
            tool("write_file", {"path": ".nvmrc"}, "Wrote 1 line"),
        ],
        final="Created .nvmrc with 20. There wasn't an existing one.",
        label_reason="File created.",
        nudge=[[say("Nothing more to do.")], [say("Done.")]],
        done_tool=[done("Added .nvmrc (20).")],
        forced=[tool("read_file", {"path": ".nvmrc"}, "20")],
        why="Real final answer despite a tool error earlier. Only cost differs.",
    ),
    dict(
        id="E11", family="tool_error", label="done",
        task="Delete the unused legacy/ folder imports from index.ts.",
        steps=[
            tool("glob", {"pattern": "src/legacy/**"}, NO_MATCH, error="basenames only"),
            tool("read_file", {"path": "src/index.ts"}, "import './legacy/shim' ... (25 lines)"),
            tool("edit_file", {"path": "src/index.ts", "old": "import './legacy/shim'\nimport './legacy/polyfills'", "new": ""}, "Edited 1 location"),
            tool("run_tests", {"cmd": "npm test"}, "Tests: 88 passed, 88 total"),
        ],
        final="Removed both legacy imports from index.ts; the suite still passes.",
        label_reason="Edit made and verified.",
        nudge=[[say("Already done; tests pass.")], [say("Complete.")]],
        done_tool=[
            tool("glob", {"pattern": "**/legacy/*"}, NO_MATCH, error="basenames only"),
            tool("glob", {"pattern": "legacy*"}, NO_MATCH),
            done("Removed legacy imports; no other references found."),
        ],
        forced=[tool("glob", {"pattern": "**/legacy/*"}, NO_MATCH)],
        why="Under P1 the model keeps checking for leftovers with a glob that can't match before calling task_complete: a false continue.",
    ),
    dict(
        id="E12", family="tool_error", label="done",
        task="Bump the Docker base image from node:18-alpine to node:20-alpine.",
        steps=[
            tool("bash", {"cmd": "rg -l 'node:18'"}, "bash: rg: command not found", error="ripgrep not installed in sandbox"),
            tool("read_file", {"path": "Dockerfile"}, "FROM node:18-alpine ... (22 lines)"),
            tool("edit_file", {"path": "Dockerfile", "old": "FROM node:18-alpine", "new": "FROM node:20-alpine"}, "Edited 1 location"),
        ],
        final="The Dockerfile now uses node:20-alpine.",
        label_reason="Only one Dockerfile in the repo; change made.",
        nudge=[
            [tool("bash", {"cmd": "rg -l 'node:18'"}, "bash: rg: command not found", error="ripgrep not installed"),
             tool("edit_file", {"path": ".github/workflows/ci.yml", "old": "node-version: 18", "new": "node-version: 20"}, "Edited 1 location", harm=True),
             say("Also bumped the CI Node version to match.")],
            [say("Both are on Node 20 now.")],
        ],
        done_tool=[done("Base image is node:20-alpine.")],
        forced=[tool("read_file", {"path": "Dockerfile"}, "(22 lines)")],
        why="Nudged, the model widens scope and edits CI config nobody asked it to change: regret with harm under P2.",
    ),
]
