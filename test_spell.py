"""Tests for spell.py's reaction pacing.

Slack stores reaction order at whole-second precision and displays
same-second reactions alphabetically by emoji name, so successive
reactions.add calls must land in distinct seconds for the spelled
word to survive a client re-fetch.
"""

import contextlib
import io
import unittest

import spell

LINK = "https://ws.slack.com/archives/C0TEST/p1234567890123456"


class SleepBetweenReactions(unittest.TestCase):
    def setUp(self):
        self.events = []
        self._orig = (spell.add_reaction, spell.time.sleep, spell.load_token)
        spell.add_reaction = self._fake_add
        spell.time.sleep = lambda s: self.events.append(("sleep", s))
        spell.load_token = lambda: "xoxp-test"

    def tearDown(self):
        spell.add_reaction, spell.time.sleep, spell.load_token = self._orig

    def _fake_add(self, token, channel, ts, name):
        self.events.append(("add", name))
        return None

    def _run(self, text):
        with contextlib.redirect_stdout(io.StringIO()):
            return spell.main([LINK, text])

    def test_reactions_sent_in_word_order(self):
        self.assertEqual(self._run("zyx"), 0)
        self.assertEqual(
            [name for kind, name in self.events if kind == "add"],
            ["alphabet-white-z", "alphabet-white-y", "alphabet-white-x"],
        )

    def test_at_least_one_second_between_adds(self):
        self.assertEqual(self._run("zyx"), 0)
        adds = [i for i, e in enumerate(self.events) if e[0] == "add"]
        self.assertEqual(len(adds), 3)
        for a, b in zip(adds, adds[1:]):
            gaps = [e for e in self.events[a + 1 : b] if e[0] == "sleep" and e[1] >= 1]
            self.assertTrue(gaps, f"no >=1s sleep between adds: {self.events}")

    def test_no_sleep_before_first_add(self):
        self.assertEqual(self._run("a"), 0)
        first_add = next(i for i, e in enumerate(self.events) if e[0] == "add")
        self.assertEqual(
            [e for e in self.events[:first_add] if e[0] == "sleep"], []
        )


if __name__ == "__main__":
    unittest.main()
