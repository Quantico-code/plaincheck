# PlainCheck

Find long sentences, passive voice, jargon and other habits that make text hard
to read. Runs offline. Uses a local model to rewrite the text if you have one.

Plain English is a style, not a talent. The rules are known: short sentences,
active voice, common words. This tool checks a file against those rules and
points at the line and column. A local model can also rewrite the text.

## Contents

- [The problem](#the-problem)
- [Requirements](#requirements)
- [Install](#install)
- [Quick start](#quick-start)
- [Rules](#rules)
- [Examples](#examples)
- [Options](#options)
- [How it works](#how-it-works)
- [Limits](#limits)
- [Troubleshooting](#troubleshooting)
- [Tests](#tests)
- [Project layout](#project-layout)
- [Licence](#licence)
- [Credits](#credits)

## The problem

A document goes out with 40-word sentences and "leverage" in every paragraph.
Readers stop. A style guide does not help, because nobody checks the text
against it.

This tool is the check. It reads a file, applies nine rules, and prints one
line per finding. It works on a laptop with no network, so it can run in a
pre-commit hook or a CI job.

## Requirements

- Python 3.9 or newer. No packages to install.
- Optional: [Ollama](https://ollama.com) with a model, for the rewrite.

## Install

**1. One file, no install.** Copy `plaincheck.py` anywhere and run it:

```bash
curl -fsSL https://raw.githubusercontent.com/Quantico-code/plaincheck/main/plaincheck.py -o plaincheck.py
python3 plaincheck.py notes.txt
```

**2. Clone the repo:**

```bash
git clone https://github.com/Quantico-code/plaincheck
cd plaincheck
python3 plaincheck.py notes.txt
```

**3. Install as a command.** This puts `plaincheck` on your PATH:

```bash
pipx install .
plaincheck notes.txt
```

## Quick start

```bash
python3 plaincheck.py notes.txt
```

With a local model, add a rewrite:

```bash
ollama pull qwen3:4b
python3 plaincheck.py notes.txt --model qwen3:4b
```

## Rules

| Code | Rule | Example |
|---|---|---|
| PC001 | Sentence too long (default 25 words) | `--max-sentence 20` |
| PC002 | Passive voice | "the report was written" |
| PC003 | Nominalization | "implementation" -> "build" |
| PC004 | Jargon | "leverage" -> "use" |
| PC005 | Contraction | "don't" -> "do not" |
| PC006 | "There is" opener | "There is a problem" |
| PC007 | Latin abbreviation | "e.g." -> "for example" |
| PC008 | Semicolon | write two sentences |
| PC009 | Word over 3 syllables | "approximately" -> "about" |

Add your own jargon with `--jargon-file terms.txt`. One term per line. Use
`term = suggestion` to set the replacement. Lines that start with `#` are
comments.

```
# house style
synergy = teamwork
onboarding = first week
```

## Examples

**A file, rules only:**

```bash
python3 plaincheck.py notes.txt --rules-only
```

**Text from another command:**

```bash
cat notes.txt | python3 plaincheck.py --stdin
```

**The clipboard:**

```bash
python3 plaincheck.py --clipboard
```

**A stricter sentence limit:**

```bash
python3 plaincheck.py notes.txt --max-sentence 18
```

**A check that fails the build:**

```bash
python3 plaincheck.py docs/*.md --rules-only --strict
```

`--strict` exits 1 when there is a finding, so a CI job stops.

**JSON, for a tool:**

```bash
python3 plaincheck.py notes.txt --json
```

### Example

`notes.txt`:

```
We will leverage the new configuration going forward.
```

```bash
$ plaincheck --rules-only notes.txt
notes.txt:1:9: PC004 jargon: 'leverage' -> use
notes.txt:1:26: PC003 nominalization: 'configuration' -> config
notes.txt:1:40: PC004 jargon: 'going forward' -> from now on
3 findings in 1 file
```

With a local model installed, it also prints a rewrite:

```bash
$ plaincheck --model qwen3:0.6b notes.txt
...
--- rewrite: notes.txt ---
We will use the new setup for the next steps.
```

## Options

| Flag | Default | Meaning |
|---|---|---|
| `FILE ...` | — | text files to check; `-` reads standard input |
| `--stdin` | off | read standard input |
| `--clipboard` | off | read the clipboard |
| `--rules-only` | off | skip the model rewrite |
| `--json` | off | print JSON |
| `--strict` | off | exit 1 when there are findings |
| `--max-sentence N` | `25` | longest sentence in words |
| `--jargon-file PATH` | — | extra jargon terms |
| `--model NAME` | `qwen3:4b` | Ollama model |
| `--host URL` | `http://127.0.0.1:11434` | Ollama base URL |
| `--version` | — | print the version |

Exit codes: `0` clean, `1` findings with `--strict`, `2` bad usage.

`--clipboard` uses `pbpaste` on macOS, `xclip` or `wl-paste` on Linux.

## How it works

1. The text is split into sentences. A small list of abbreviations (`Dr.`,
   `e.g.`, `etc.`) stops the splitter from cutting a sentence in the wrong
   place.
2. Nine rules run on each sentence. Each rule is a regular expression plus a
   word list. The rules report a line and a column.
3. If Ollama is running and the model is installed, the text goes to
   `/api/generate` with a prompt that asks for short sentences and the active
   voice. A `<think>` block from a reasoning model is removed from the answer.
4. If Ollama is missing, the tool prints one note line and continues with the
   rules. It never crashes and never waits on a model that is not installed.

## Limits

- The rules are heuristics, not a parser. PC002 uses a word list, so it can miss
  unusual verbs.
- PC009 is noisy by design; it skips a list of common technical words.
- PC005 wants "do not" instead of "don't". Some style guides want the opposite.
  Turn a rule off by editing `run_rules()`.
- The rewrite is only as good as the model you run. A small model changes the
  meaning sometimes. Read it before you use it.
- The tool checks English. The word lists are English.

## Troubleshooting

**No findings on text I know is bad.** The rules are pattern matches. A long
sentence with a semicolon is caught; a long sentence with commas may not be.
Lower `--max-sentence` to catch more.

**Too many findings.** PC009 flags every long word. Use `--json` and filter by
code, or edit the rule list.

**`Ollama is not running`** — the tool prints one note and runs the rules. That
is normal. Start Ollama if you want the rewrite.

**The rewrite is missing.** The model was not installed, or the call failed.
The rules still ran.

**`--clipboard` finds nothing.** The clipboard tool is missing. On Linux,
install `xclip` or `wl-clipboard`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

32 tests. No network access is needed.

## Project layout

```
plaincheck/
  plaincheck.py           the whole tool
  tests/test_plaincheck.py
  README.md
  LICENSE
  pyproject.toml
```

## Licence

The No-Selling Licence v1.0. Copyright (c) 2026 Quanti. Founded by Lucas Owen.
Free to use, not free to sell. See `LICENSE`.
Commercial use needs a written licence and the credit terms in section 4.

## Credits

- The Python standard library. No other runtime dependency.
- Optional: [Ollama](https://ollama.com) (MIT) for the rewrite, called over
  HTTP on `127.0.0.1:11434`.

No upstream code is copied into this repo. This tool is not affiliated with
Ollama.
