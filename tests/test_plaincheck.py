"""Tests for plaincheck. No network access."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import plaincheck  # noqa: E402


def rules(text, **kwargs):
    opts = plaincheck.Options(**kwargs)
    return [f.rule for f in plaincheck.check_text("t.txt", text, opts)]


def run_cli(argv, stdin_text=None):
    out = io.StringIO()
    err = io.StringIO()
    patch = mock.patch("sys.stdin", io.StringIO(stdin_text or ""))
    with patch, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = plaincheck.main(argv)
    return code, out.getvalue(), err.getvalue()


class RuleTests(unittest.TestCase):
    def test_long_sentence_fires(self):
        text = " ".join(["word"] * 30) + "."
        self.assertIn("PC001", rules(text))

    def test_short_sentence_is_clean(self):
        self.assertEqual(rules("The cat sat on the mat."), [])

    def test_passive_voice_fires(self):
        self.assertIn("PC002", rules("The report was written by the team."))

    def test_passive_skips_adjective(self):
        self.assertNotIn("PC002", rules("The car is red."))

    def test_nominalization_fires(self):
        found = plaincheck.check_text(
            "t.txt", "The implementation of the plan failed.", plaincheck.Options()
        )
        hits = [f for f in found if f.rule == "PC003"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].suggestion, "build")

    def test_jargon_fires(self):
        found = plaincheck.check_text(
            "t.txt", "We will leverage the synergy.", plaincheck.Options()
        )
        terms = [f.message for f in found if f.rule == "PC004"]
        self.assertEqual(len(terms), 2)

    def test_jargon_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as handle:
            handle.write("# my terms\nwidget = gadget\n")
            path = handle.name
        try:
            extra = plaincheck.load_jargon(path)
        finally:
            os.unlink(path)
        self.assertEqual(extra["widget"], "gadget")
        self.assertNotIn("# my terms", extra)
        found = plaincheck.check_text(
            "t.txt", "The widget is here.", plaincheck.Options(jargon=extra)
        )
        self.assertIn("PC004", [f.rule for f in found])

    def test_contraction_fires(self):
        found = plaincheck.check_text("t.txt", "We don't know.", plaincheck.Options())
        hits = [f for f in found if f.rule == "PC005"]
        self.assertEqual(len(hits), 1)
        self.assertIn("do not", hits[0].suggestion)

    def test_there_is_fires(self):
        self.assertIn("PC006", rules("There is a problem."))

    def test_latin_abbreviation_fires(self):
        self.assertIn("PC007", rules("Use a tool, e.g. a hammer."))

    def test_semicolon_fires(self):
        self.assertIn("PC008", rules("It works; it is fast."))

    def test_long_word_fires_with_suggestion(self):
        found = plaincheck.check_text(
            "t.txt", "We will arrive at approximately noon.", plaincheck.Options()
        )
        hits = [f for f in found if f.rule == "PC009"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].suggestion, "about")

    def test_max_sentence_option(self):
        text = "one two three four five six."
        self.assertNotIn("PC001", rules(text))
        self.assertIn("PC001", rules(text, max_sentence=5))


class SplitTests(unittest.TestCase):
    def test_abbreviation_does_not_split(self):
        spans = plaincheck.split_sentences("Dr. Smith wrote the report. It was short.")
        self.assertEqual(len(spans), 2)

    def test_eg_mid_sentence_does_not_split(self):
        spans = plaincheck.split_sentences("Use a tool, e.g. a hammer, for this job.")
        self.assertEqual(len(spans), 1)

    def test_etc_ends_sentence(self):
        spans = plaincheck.split_sentences("We use apples, pears, etc. Then we stop.")
        self.assertEqual(len(spans), 2)

    def test_line_col(self):
        self.assertEqual(plaincheck.line_col("One.\nTwo.", 5), (2, 1))

    def test_empty_text(self):
        self.assertEqual(plaincheck.check_text("t.txt", "", plaincheck.Options()), [])


class ModelTests(unittest.TestCase):
    def test_model_present_exact(self):
        self.assertTrue(plaincheck.model_present({"qwen3:4b"}, "qwen3:4b"))

    def test_model_present_latest(self):
        self.assertTrue(plaincheck.model_present({"qwen3:latest"}, "qwen3"))

    def test_model_present_missing(self):
        self.assertFalse(plaincheck.model_present({"qwen3:0.6b"}, "qwen3:4b"))

    def test_model_present_does_not_match_other_tag(self):
        self.assertFalse(plaincheck.model_present({"qwen3:0.6b"}, "qwen3"))

    def test_strip_thinking_closed_block(self):
        raw = "<think>step one</think>\n\nUse the new config."
        self.assertEqual(plaincheck.strip_thinking(raw), "Use the new config.")

    def test_strip_thinking_unterminated_block(self):
        raw = "<think>step one and then"
        self.assertEqual(plaincheck.strip_thinking(raw), "")

    def test_strip_thinking_plain_text(self):
        self.assertEqual(plaincheck.strip_thinking("Short text."), "Short text.")


class CliTests(unittest.TestCase):
    def _file(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_json_shape(self):
        path = self._file("We will leverage this.")
        code, out, _ = run_cli(["--json", "--rules-only", path])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIsInstance(data, list)
        self.assertTrue(data)
        for key in ("file", "line", "col", "rule", "message", "suggestion", "text"):
            self.assertIn(key, data[0])

    def test_strict_exit_code(self):
        path = self._file("We will leverage this.")
        self.assertEqual(run_cli(["--rules-only", path])[0], 0)
        self.assertEqual(run_cli(["--rules-only", "--strict", path])[0], 1)

    def test_clean_file_summary(self):
        path = self._file("The cat sat on the mat.")
        code, out, _ = run_cli(["--rules-only", path])
        self.assertEqual(code, 0)
        self.assertIn("no findings", out)

    def test_stdin_mode(self):
        code, out, _ = run_cli(["--stdin", "--rules-only"], "We will leverage this.")
        self.assertEqual(code, 0)
        self.assertIn("PC004", out)

    def test_missing_file_is_reported(self):
        code, _, err = run_cli(["--rules-only", "/no/such/file.txt"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_help_exits_zero(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                plaincheck.main(["--help"])
        self.assertEqual(caught.exception.code, 0)

    def test_bad_max_sentence(self):
        code, _, err = run_cli(["--rules-only", "--max-sentence", "0", "-"], "x")
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
