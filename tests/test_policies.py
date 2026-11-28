"""python3 -m unittest discover -s tests"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "sim"))
from policies import run_policy  # noqa: E402


def tool(**kw):
    return {"type": "tool", "tool": "x", "args": {}, "result": "", **kw}


SAY = {"type": "text", "content": "..."}
DONE = {"type": "done_tool", "tool": "task_complete", "args": {}}


def trace(label="stalled", p1=(), p2=((SAY,), (SAY,))):
    return {"id": "T", "label": label,
            "after_done_tool": {"turns": list(p1)},
            "after_nudge": {"episodes": [list(e) for e in p2]}}


class Policies(unittest.TestCase):
    def test_p0_ends_on_text(self):
        r = run_policy(trace(), "P0")
        self.assertEqual((r["outcome"], r["extra_calls"]), ("stalled", 0))
        self.assertEqual(run_policy(trace("done"), "P0")["outcome"], "completed")

    def test_p1_recovers_then_done(self):
        r = run_policy(trace(p1=[tool(completes=True), DONE]), "P1")
        self.assertEqual((r["outcome"], r["extra_calls"], r["end_reason"]), ("completed", 2, "done_tool"))

    def test_p1_false_done(self):
        self.assertEqual(run_policy(trace(p1=[DONE]), "P1")["outcome"], "false_done")

    def test_p1_cap_is_six_turns(self):
        r = run_policy(trace(p1=[tool()] * 8), "P1")
        self.assertEqual((r["outcome"], r["extra_calls"]), ("capped", 6))

    def test_p1_turns_after_cap_are_ignored(self):
        r = run_policy(trace(p1=[tool()] * 6 + [tool(completes=True)]), "P1")
        self.assertFalse(r["task_complete"])

    def test_p2_two_nudges_max(self):
        r = run_policy(trace(p2=[[SAY], [SAY], [tool(completes=True), SAY]]), "P2")
        self.assertEqual((r["outcome"], r["nudges"], r["extra_calls"]), ("stalled", 2, 2))

    def test_p2_regret_on_done_run(self):
        r = run_policy(trace("done", p2=[[tool(), SAY], [SAY]]), "P2")
        self.assertTrue(r["regret"] and r["false_continue"] and not r["harm"])

    def test_harm_is_regret_even_when_stalled(self):
        r = run_policy(trace(p2=[[tool(harm=True), SAY], [SAY]]), "P2")
        self.assertTrue(r["regret"] and r["harm"] and not r["false_continue"])

    def test_relabel_override(self):
        r = run_policy(trace("stalled"), "P0", label="done")
        self.assertEqual(r["outcome"], "completed")


if __name__ == "__main__":
    unittest.main()
