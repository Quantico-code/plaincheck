# PlainCheck

Find long sentences, passive voice, jargon and other habits that make text hard
to read. Runs offline. Uses a local model to rewrite the text if you have one.

## Quick start

The tool is one file. Copy `plaincheck.py` anywhere and run it:

```bash
python3 plaincheck.py notes.txt
```

To get a `plaincheck` command on your PATH, from the repo folder:

```bash
pipx install .
plaincheck notes.txt
```

No dependencies. Python 3.9 or newer.

## Example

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

## Options

```
plaincheck [FILE ...] [--stdin] [--clipboard] [--rules-only] [--json]
           [--strict] [--max-sentence N] [--jargon-file PATH]
           [--model NAME] [--host URL]
```

- `--strict` exits 1 when there are findings, so you can use it in a check.
- `--json` prints a list of findings with file, line, column and rule.
- `--clipboard` reads the clipboard (`pbpaste`, `xclip` or `wl-paste`).
- `--rules-only` skips the model.

## Built on

- The Python standard library. No other runtime dependency.
- Optional: [Ollama](https://ollama.com) (MIT) for the rewrite, called over
  HTTP on `127.0.0.1:11434`.

No upstream code is copied into this repo.

## How it works

1. The text is split into sentences. A small list of abbreviations (`Dr.`,
   `e.g.`, `etc.`) stops the splitter from cutting a sentence in the wrong place.
2. Nine rules run on each sentence. Each rule is a regular expression plus a
   word list. The rules report a line and a column.
3. If Ollama is running and the model is installed, the text goes to
   `/api/generate` with a prompt that asks for short sentences and the active
   voice. A `<think>` block from a reasoning model is removed from the answer.
4. If Ollama is missing, the tool prints one note line and continues with the
   rules. It never crashes and never waits on a model that is not installed.

## Limits

The rules are heuristics, not a parser. PC002 uses a word list, so it can miss
unusual verbs. PC009 is noisy by design; it skips a list of common technical
words. The rewrite is only as good as the model you run.

## Licence

The No-Selling Licence v1.0. Copyright (c) 2026 Quanti. Free to use, not
free to sell. See `LICENSE`.
Commercial use needs a written licence and the credit terms in section 4.
