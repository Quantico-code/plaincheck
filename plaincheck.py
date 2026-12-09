#!/usr/bin/env python3
"""plaincheck - an offline plain-English checker.

Finds long sentences, passive voice, nominalizations, jargon, contractions,
Latin abbreviations and other habits that make text hard to read. Uses a local
Ollama model to rewrite the text when one is available. Works without it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

VERSION = "0.1.0"
DEFAULT_MODEL = "qwen3:4b"
DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_MAX_SENTENCE = 25

# --------------------------------------------------------------------------
# Word lists
# --------------------------------------------------------------------------

# Abbreviations that never end a sentence.
NEVER_BOUNDARY = {
    "dr", "mr", "mrs", "ms", "prof", "sr", "jr", "st", "vs", "fig", "no",
    "vol", "pp", "cf", "viz", "al", "inc", "ltd", "co", "approx", "dept",
    "est", "min", "max", "u.s", "a.m", "p.m", "jan", "feb", "mar", "apr",
    "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
}

# Abbreviations that may end a sentence when the next word is capitalised.
MAYBE_BOUNDARY = {"etc", "e.g", "i.e"}

JARGON: Dict[str, str] = {
    "leverage": "use",
    "utilize": "use",
    "utilise": "use",
    "facilitate": "help",
    "robust": "strong",
    "seamless": "smooth",
    "synergy": "teamwork",
    "paradigm": "model",
    "holistic": "complete",
    "actionable": "useful",
    "deliverable": "result",
    "best-in-class": "best",
    "mission-critical": "essential",
    "going forward": "from now on",
    "reach out": "contact",
    "circle back": "follow up",
    "deep dive": "review",
    "low-hanging fruit": "easy wins",
    "touch base": "talk",
    "move the needle": "make a difference",
    "bandwidth": "time",
    "ideate": "think",
    "at the end of the day": "in the end",
    "think outside the box": "think of new ideas",
    "value-add": "benefit",
    "core competency": "strength",
    "drill down": "look closer",
    "incentivize": "encourage",
    "operationalize": "run",
    "socialize": "share",
}

CONTRACTIONS: Dict[str, str] = {
    "don't": "do not",
    "can't": "cannot",
    "won't": "will not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "hasn't": "has not",
    "haven't": "have not",
    "hadn't": "had not",
    "doesn't": "does not",
    "didn't": "did not",
    "couldn't": "could not",
    "shouldn't": "should not",
    "wouldn't": "would not",
    "it's": "it is",
    "that's": "that is",
    "there's": "there is",
    "we're": "we are",
    "they're": "they are",
    "you're": "you are",
    "i'm": "I am",
    "he's": "he is",
    "she's": "she is",
    "let's": "let us",
    "we've": "we have",
    "they've": "they have",
    "you've": "you have",
    "i've": "I have",
    "we'll": "we will",
    "they'll": "they will",
    "you'll": "you will",
    "i'll": "I will",
    "he'll": "he will",
    "she'll": "she will",
}

LATIN = {
    "e.g.": "for example",
    "i.e.": "that is",
    "etc.": "and so on",
    "viz.": "namely",
    "cf.": "compare",
}

SHORT_WORDS: Dict[str, str] = {
    "approximately": "about",
    "demonstrate": "show",
    "sufficient": "enough",
    "additional": "more",
    "numerous": "many",
    "commence": "start",
    "terminate": "end",
    "endeavour": "try",
    "endeavor": "try",
    "ascertain": "find out",
    "necessitate": "need",
    "subsequent": "next",
    "utilise": "use",
    "utilize": "use",
    "individual": "person",
    "assistance": "help",
    "attempt": "try",
    "ensure": "make sure",
    "obtain": "get",
    "purchase": "buy",
    "require": "need",
    "request": "ask for",
    "provide": "give",
    "indicate": "show",
    "establish": "set up",
    "initiate": "start",
    "participate": "take part",
    "communicate": "talk",
    "immediately": "now",
    "frequently": "often",
    "occasionally": "sometimes",
    "consequently": "so",
    "nevertheless": "but",
    "furthermore": "also",
    "moreover": "also",
    "therefore": "so",
    "however": "but",
    "additionally": "also",
    "alternatively": "or",
    "specifically": "in detail",
    "particularly": "especially",
    "significantly": "a lot",
    "substantially": "a lot",
    "effectively": "in effect",
    "essentially": "in essence",
    "ultimately": "in the end",
    "previously": "before",
    "currently": "now",
    "subsequently": "later",
    "accordingly": "so",
    "regarding": "about",
    "concerning": "about",
    "pertaining": "about",
    "aforementioned": "above",
    "nevertheless": "but",
    "notwithstanding": "even so",
    "aforementioned": "above",
}

NOMINALIZATION_SHORT: Dict[str, str] = {
    "utilization": "use",
    "utilisation": "use",
    "implementation": "build",
    "documentation": "docs",
    "configuration": "config",
    "modification": "change",
    "verification": "check",
    "authentication": "login",
    "notification": "alert",
    "optimization": "speed up",
    "optimisation": "speed up",
    "consideration": "think about",
    "requirement": "need",
    "improvement": "improve",
    "agreement": "agree",
    "assessment": "assess",
    "management": "manage",
    "development": "build",
    "measurement": "measure",
    "adjustment": "change",
    "replacement": "replace",
    "installation": "install",
    "explanation": "explain",
    "definition": "define",
    "description": "describe",
    "addition": "add",
    "reduction": "cut",
    "creation": "create",
    "completion": "finish",
    "selection": "choose",
    "collection": "collect",
    "connection": "connect",
    "protection": "protect",
    "production": "make",
    "introduction": "introduce",
    "conversation": "talk",
    "preparation": "prepare",
    "organization": "organize",
    "organisation": "organize",
    "realization": "realize",
    "recognition": "recognize",
    "calculation": "calculate",
    "estimation": "estimate",
    "evaluation": "evaluate",
    "investigation": "investigate",
    "determination": "decide",
    "recommendation": "recommend",
    "clarification": "clarify",
    "simplification": "simplify",
    "automation": "automate",
    "integration": "connect",
    "migration": "move",
    "deployment": "deploy",
    "maintenance": "keep up",
}

# Nouns that look like nominalizations but are the normal word.
NOMINALIZATION_ALLOW = {
    "question", "mention", "section", "station", "nation", "option",
    "position", "version", "session", "mission", "vision", "region", "union",
    "opinion", "million", "billion", "onion", "companion", "attention",
    "condition", "tradition", "edition", "addition", "definition",
}

# Long words that are normal in technical text.
LONG_ALLOW = {
    "information", "application", "education", "community", "security",
    "activity", "ability", "company", "family", "history", "memory",
    "library", "directory", "category", "delivery", "discovery", "recovery",
    "strategy", "technology", "philosophy", "psychology", "biology",
    "chemistry", "geometry", "algebra", "calculator", "computer",
    "developer", "operator", "elevator", "refrigerator", "temperature",
    "literature", "architecture", "agriculture", "manufacture",
    "infrastructure", "documentation", "configuration", "implementation",
    "authentication", "authorization", "serialization", "deserialization",
    "international", "organization", "communication", "administration",
}

# Adjectives that end in -ed or -en but are not participles.
PASSIVE_STOP = {
    "red", "bed", "need", "feed", "seed", "speed", "hundred", "sacred",
    "wicked", "naked", "kindred", "shed", "sled", "embed", "breed", "greed",
    "creed", "freed", "indeed", "proceed", "exceed", "succeed", "deed",
    "weed", "steed", "tweed", "rugged", "jagged", "ragged", "dogged",
    "learned", "aged", "belted", "golden", "wooden", "woolen", "linen",
    "seven", "eleven", "heaven", "garden", "kitten", "chicken", "maiden",
    "sudden", "open", "often", "token", "women", "children", "burden",
    "citizen", "happen", "listen", "fasten", "gotten", "forgotten",
}

# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------


@dataclass
class Finding:
    file: str
    line: int
    col: int
    rule: str
    message: str
    suggestion: str
    text: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "col": self.col,
            "rule": self.rule,
            "message": self.message,
            "suggestion": self.suggestion,
            "text": self.text,
        }


@dataclass
class Options:
    max_sentence: int = DEFAULT_MAX_SENTENCE
    jargon: Optional[Dict[str, str]] = None


# --------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------


def line_col(text: str, offset: int) -> Tuple[int, int]:
    """Return a 1-based line and column for a character offset."""
    line = text.count("\n", 0, offset) + 1
    last_newline = text.rfind("\n", 0, offset)
    return line, offset - last_newline


def _abbrev_at(text: str, dot: int) -> Tuple[bool, bool]:
    """Say if the dot at `dot` belongs to an abbreviation.

    Returns (is_abbreviation, may_end_sentence).
    """
    window = text[max(0, dot - 24): dot + 1]
    match = re.search(r"([A-Za-z](?:[A-Za-z.]*[A-Za-z])?)\.$", window)
    if not match:
        return False, False
    token = match.group(1)
    lower = token.lower()
    if lower in NEVER_BOUNDARY:
        return True, False
    if lower in MAYBE_BOUNDARY:
        return True, True
    if len(token) == 1 and token.isupper():
        return True, False
    return False, False


def split_sentences(text: str) -> List[Tuple[int, int]]:
    """Split text into sentence spans. Returns (start, end) offsets."""
    spans: List[Tuple[int, int]] = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch not in ".!?":
            i += 1
            continue
        j = i
        while j < n and text[j] in ".!?\"')]":
            j += 1
        k = j
        while k < n and text[k] in " \t\r\n":
            k += 1
        boundary = True
        if ch == ".":
            is_abbrev, may_end = _abbrev_at(text, i)
            if is_abbrev:
                next_is_upper = k >= n or text[k].isupper()
                boundary = may_end and next_is_upper
        if k < n and text[k].islower():
            boundary = False
        if boundary:
            spans.append((start, j))
            start = k
            i = k
            continue
        i = j
    if start < n and text[start:].strip():
        spans.append((start, n))
    return spans


def syllables(word: str) -> int:
    """Count syllables with a vowel-group heuristic."""
    clean = re.sub(r"[^a-z]", "", word.lower())
    if not clean:
        return 0
    groups = re.findall(r"[aeiouy]+", clean)
    count = len(groups)
    if clean.endswith("e") and not clean.endswith(("le", "ee", "ye")) and count > 1:
        count -= 1
    return max(1, count)


def word_count(sentence: str) -> int:
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", sentence))


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------

PASSIVE_RE = re.compile(
    r"\b(am|is|are|was|were|be|been|being|get|gets|got)\s+([A-Za-z]+(?:ed|en))\b",
    re.IGNORECASE,
)
NOMINAL_RE = re.compile(
    r"\b([A-Za-z]{4,}(?:tion|ment|ance|ence|ization|isation))\b", re.IGNORECASE
)
LATIN_RE = re.compile(r"\b(e\.g\.|i\.e\.|etc\.|viz\.|cf\.)", re.IGNORECASE)
THERE_RE = re.compile(r"^\s*There\s+(is|are|was|were)\b", re.IGNORECASE)
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*")


def _jargon_regex(terms: Iterable[str]) -> "re.Pattern[str]":
    ordered = sorted(terms, key=len, reverse=True)
    parts = [re.escape(t).replace(r"\ ", r"\s+") for t in ordered]
    return re.compile(r"\b(" + "|".join(parts) + r")\b", re.IGNORECASE)


def _contraction_regex() -> "re.Pattern[str]":
    keys = sorted(CONTRACTIONS, key=len, reverse=True)
    parts = [re.escape(k).replace("'", "['\u2019]") for k in keys]
    return re.compile(r"\b(" + "|".join(parts) + r")\b", re.IGNORECASE)


CONTRACTION_RE = _contraction_regex()


def _emit(offset: int, rule: str, message: str, suggestion: str = "") -> Tuple[int, str, str, str]:
    return offset, rule, message, suggestion


def check_sentence(sentence: str, opts: Options) -> List[Tuple[int, str, str, str]]:
    """Return (offset, rule, message, suggestion) for one sentence."""
    out: List[Tuple[int, str, str, str]] = []

    # PC001 long sentence
    count = word_count(sentence)
    if count > opts.max_sentence:
        out.append(_emit(
            0, "PC001",
            "sentence too long (%d words, max %d)" % (count, opts.max_sentence),
            "split it into shorter sentences",
        ))

    # PC002 passive voice
    for match in PASSIVE_RE.finditer(sentence):
        verb = match.group(2).lower()
        if len(verb) < 4 or verb in PASSIVE_STOP:
            continue
        out.append(_emit(
            match.start(), "PC002",
            "passive voice: '%s %s'" % (match.group(1), match.group(2)),
            "name the actor and use the active voice",
        ))

    # PC003 nominalization
    for match in NOMINAL_RE.finditer(sentence):
        word = match.group(1).lower()
        if word in NOMINALIZATION_ALLOW:
            continue
        suggestion = NOMINALIZATION_SHORT.get(word, "use the verb form")
        out.append(_emit(
            match.start(), "PC003",
            "nominalization: '%s'" % match.group(1),
            suggestion,
        ))

    # PC004 jargon
    jargon = opts.jargon if opts.jargon is not None else JARGON
    if jargon:
        pattern = _jargon_regex(jargon.keys())
        for match in pattern.finditer(sentence):
            term = re.sub(r"\s+", " ", match.group(1).lower())
            out.append(_emit(
                match.start(), "PC004",
                "jargon: '%s'" % match.group(1),
                jargon.get(term, "use a plain word"),
            ))

    # PC005 contraction
    for match in CONTRACTION_RE.finditer(sentence):
        key = match.group(1).lower().replace("\u2019", "'")
        out.append(_emit(
            match.start(), "PC005",
            "contraction: '%s'" % match.group(1),
            'write "%s"' % CONTRACTIONS.get(key, "the full form"),
        ))

    # PC006 there is / there are
    there = THERE_RE.match(sentence)
    if there:
        out.append(_emit(
            there.start(1), "PC006",
            "'there %s' opener" % there.group(1).lower(),
            "name the thing that exists",
        ))

    # PC007 Latin abbreviation
    for match in LATIN_RE.finditer(sentence):
        key = match.group(1).lower()
        out.append(_emit(
            match.start(), "PC007",
            "Latin abbreviation: '%s'" % match.group(1),
            'write "%s"' % LATIN.get(key, "the plain words"),
        ))

    # PC008 semicolon
    semi = sentence.find(";")
    if semi >= 0:
        out.append(_emit(
            semi, "PC008",
            "semicolon",
            "write two sentences",
        ))

    # PC009 long word
    for match in WORD_RE.finditer(sentence):
        word = match.group(0)
        if word[0].isupper():
            continue
        lower = word.lower()
        if lower in LONG_ALLOW:
            continue
        if syllables(lower) <= 3:
            continue
        out.append(_emit(
            match.start(), "PC009",
            "long word: '%s' (%d syllables)" % (word, syllables(lower)),
            SHORT_WORDS.get(lower, ""),
        ))

    return out


def check_text(name: str, text: str, opts: Options) -> List[Finding]:
    findings: List[Finding] = []
    for start, end in split_sentences(text):
        sentence = text[start:end]
        for offset, rule, message, suggestion in check_sentence(sentence, opts):
            absolute = start + offset
            line, col = line_col(text, absolute)
            findings.append(Finding(
                file=name,
                line=line,
                col=col,
                rule=rule,
                message=message,
                suggestion=suggestion,
                text=sentence.strip()[:120],
            ))
    findings.sort(key=lambda f: (f.file, f.line, f.col, f.rule))
    return findings


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------


def ollama_models(host: str, timeout: float = 1.0) -> set:
    """Return the set of installed model names, or an empty set."""
    url = host.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return set()
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return set()
    return {m.get("name", "") for m in models if isinstance(m, dict) and m.get("name")}


def model_present(models: Iterable[str], name: str) -> bool:
    """True when `name` is installed. A bare name also matches ':latest'."""
    installed = set(models)
    if name in installed:
        return True
    return ":" not in name and (name + ":latest") in installed


THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def strip_thinking(text: str) -> str:
    """Remove a reasoning model's <think> block from its answer."""
    cleaned = THINK_RE.sub("", text)
    lowered = cleaned.lower()
    if "<think>" in lowered:
        cleaned = cleaned[: lowered.find("<think>")]
    return cleaned.strip()


def ollama_generate(prompt: str, model: str, host: str, timeout: float = 120.0) -> Optional[str]:
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
    request = urllib.request.Request(
        host.rstrip("/") + "/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        text = payload.get("response")
        return strip_thinking(text) if isinstance(text, str) else None
    except (urllib.error.URLError, OSError, ValueError, KeyError):
        return None


REWRITE_PROMPT = (
    "Rewrite the text below in plain English.\n"
    "Rules: one idea per sentence. Keep sentences under 20 words. "
    "Use the active voice. Remove jargon. Use simple words. "
    "Keep the meaning and the order of the ideas. "
    "Return only the rewritten text, with no notes.\n\n"
    "TEXT:\n%s\n"
)


# --------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------


def read_clipboard() -> Optional[str]:
    commands = []
    if sys.platform == "darwin":
        commands.append(["pbpaste"])
    elif os.name == "nt":
        commands.append(["powershell", "-NoProfile", "-Command", "Get-Clipboard"])
    else:
        commands.append(["xclip", "-selection", "clipboard", "-o"])
        commands.append(["wl-paste"])
    for command in commands:
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
    return None


def load_jargon(path: str) -> Dict[str, str]:
    terms: Dict[str, str] = {}
    with open(path, "r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                term, _, suggestion = line.partition("=")
                terms[term.strip().lower()] = suggestion.strip()
            else:
                terms[line.lower()] = "use a plain word"
    return terms


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plaincheck",
        description="Check text against plain-English rules. Works offline.",
        epilog="Exit codes: 0 clean, 1 findings with --strict, 2 bad usage.",
    )
    parser.add_argument("files", nargs="*", metavar="FILE",
                        help="text files to check; use - for standard input")
    parser.add_argument("--stdin", action="store_true", help="read standard input")
    parser.add_argument("--clipboard", action="store_true", help="read the clipboard")
    parser.add_argument("--rules-only", action="store_true",
                        help="skip the local model rewrite")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 when there are findings")
    parser.add_argument("--max-sentence", type=int, default=DEFAULT_MAX_SENTENCE,
                        metavar="N", help="longest sentence in words (default 25)")
    parser.add_argument("--jargon-file", metavar="PATH",
                        help="extra jargon terms, one per line, # for comments")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Ollama model name")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Ollama base URL")
    parser.add_argument("--version", action="version", version="plaincheck " + VERSION)
    return parser


def collect_inputs(args: argparse.Namespace) -> List[Tuple[str, str]]:
    inputs: List[Tuple[str, str]] = []
    for path in args.files:
        if path == "-":
            inputs.append(("<stdin>", sys.stdin.read()))
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                inputs.append((path, handle.read()))
        except OSError as exc:
            print("error: cannot read %s: %s" % (path, exc.strerror or exc), file=sys.stderr)
    if args.stdin and not any(name == "<stdin>" for name, _ in inputs):
        inputs.append(("<stdin>", sys.stdin.read()))
    if args.clipboard:
        text = read_clipboard()
        if text is None:
            print("error: no clipboard tool found (pbpaste, xclip or wl-paste)", file=sys.stderr)
            raise SystemExit(2)
        inputs.append(("<clipboard>", text))
    return inputs


def print_human(findings: Sequence[Finding]) -> None:
    for finding in findings:
        line = "%s:%d:%d: %s %s" % (
            finding.file, finding.line, finding.col, finding.rule, finding.message,
        )
        if finding.suggestion:
            line += " -> " + finding.suggestion
        print(line)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_sentence < 1:
        print("error: --max-sentence must be 1 or more", file=sys.stderr)
        return 2

    jargon: Optional[Dict[str, str]] = None
    if args.jargon_file:
        try:
            jargon = dict(JARGON)
            jargon.update(load_jargon(args.jargon_file))
        except OSError as exc:
            print("error: cannot read jargon file: %s" % (exc.strerror or exc), file=sys.stderr)
            return 2

    if not args.files and not args.stdin and not args.clipboard:
        if sys.stdin.isatty():
            parser.print_help(sys.stderr)
            return 2
        args.stdin = True

    inputs = collect_inputs(args)
    if not inputs:
        print("error: no input", file=sys.stderr)
        return 2

    opts = Options(max_sentence=args.max_sentence, jargon=jargon)
    findings: List[Finding] = []
    for name, text in inputs:
        findings.extend(check_text(name, text, opts))

    if args.json:
        print(json.dumps([f.to_dict() for f in findings], indent=2))
    else:
        print_human(findings)
        files = len({f.file for f in findings})
        if findings:
            print("%d finding%s in %d file%s" % (
                len(findings), "" if len(findings) == 1 else "s",
                files, "" if files == 1 else "s",
            ))
        else:
            print("no findings")

    if not args.rules_only:
        models = ollama_models(args.host)
        if not models:
            print("note: no local model found, showing rules only (install: https://ollama.com)")
        elif not model_present(models, args.model):
            print("note: model '%s' is not installed. Run: ollama pull %s" % (
                args.model, args.model))
        else:
            for name, text in inputs:
                if not text.strip():
                    continue
                rewrite = ollama_generate(REWRITE_PROMPT % text, args.model, args.host)
                if rewrite is None:
                    print("note: the local model did not answer, rules only")
                    break
                print("\n--- rewrite: %s ---" % name)
                print(rewrite)

    if args.strict and findings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
