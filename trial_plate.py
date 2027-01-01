#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
trial_plate.py — the command: an evaluation read for three ways of being wrong before a model is asked.

A trial plate is the piece of metal of known quality that an assay office
keeps, to test its own tests against. This one is for evaluations of AI
models. Before you trust what a test says about a model, test the test.

It reads the evaluation's own files and looks for three things:

  a false premise        a prompt that tells a fresh call about work "you
                         just completed". The call did nothing. A model
                         that plays along is scored, and one that says so
                         is marked as having failed.
  a confounded pair      two prompts compared as if one thing changed
                         between them, where more than one did.
  declines as failures   a refusal, an "I don't know", an empty reply or a
                         reply cut short, scored as a wrong answer.

    python3 trial_plate.py prompts.py                      # the prompts in your code
    python3 trial_plate.py bench.jsonl                     # a file of items
    python3 trial_plate.py results.json                    # what promptfoo, Inspect, lm-eval, DeepEval or OpenAI Evals wrote
    python3 trial_plate.py prompts.py bench.jsonl tasks.csv   # several files, of any kind it reads
    python3 trial_plate.py --compare self.txt other.txt    # two prompts meant to differ in one thing
    python3 trial_plate.py --results results.jsonl         # what was scored as a wrong answer
    python3 trial_plate.py bench.jsonl --json              # the whole result as data
    python3 trial_plate.py --open                          # a page to drop files on, in your browser
    python3 trial_plate.py --sample                        # a made-up evaluation, to see what it does
    python3 trial_plate.py --add chatgpt                   # put it into an app you talk to, and ask there (tools_apps.py)
    python3 trial_plate.py --mcp                           # what such an app starts (trial_connect.py)

And it does the arithmetic on the scores (eval_facts.py): whether a gap
between two arms could be luck, how wide the range round a small score is,
what is in the file twice, and what guessing would score.

Options:
  FILE ...           evaluation files: .jsonl, .json, .csv, .yaml, .py, .js, .ts, or
                     any text file; and what an evaluation tool wrote when it
                     ran, which holds the prompts and the scores (eval_tools.py)
  --stateful         your harness keeps the model's context between the work
                     and the question, so "you just completed" is true
  --strict           count the wordings shown as WORTH A LOOK as findings
  --compare A B      two prompt files meant to differ in one thing
  --values V ...     what the compared thing is in each arm (You, "Another agent")
  --pair-by FIELD    the field two paired items share, when it is not found by name
  --arm FIELD        the field that says which arm an item is
  --results FILE     a results file: the reply, the score and the stop reason
  --expect KEY ...   a field a readable answer must contain
  --json             print the result as JSON instead of the report
  --markdown         print it as a page of Markdown (a GitHub job's summary)
  --github           print it as notes on the lines of a pull request
  --sarif            print it as SARIF 2.1.0, for code scanning or an editor
  --junit            print it as JUnit's XML, for Jenkins, GitLab, CircleCI
  --gitlab           print it as GitLab's Code Quality report
  --open             a page in your browser, served by this computer to itself (desk.py)
  --sample           read a small made-up evaluation instead of yours
  --apps             which programs on this computer have an assistant that
                     can ask Trial Plate, and which it was added to
  --add PROGRAM      put Trial Plate into one: chatgpt, codex, claude,
                     claude-code, gemini, copilot, grok, qwen, droid,
                     opencode, kilo, cline, or other for what to tell any
                     other program
  --remove PROGRAM   take it out again
  --version          which Trial Plate this is

It exits 0 when it found nothing it is sure of, 1 when it found something,
and 2 when it could not read what it was asked to.

IT READS AND DOES NOTHING ELSE. It opens the files you name and prints a
report. A Python file is parsed for its strings and never run. It keeps
nothing (the sample, and a file dropped on the page, are held in a
temporary folder while they are read), sends nothing, needs no account and
no key, and uses only Python's standard library. Run as a command it does
not leave Python's own bytecode cache behind either. The one exception is
yours to ask for: --add, or the button on the page that does the same, puts
a copy of Trial Plate into the .aissay folder in your home folder and runs
the other program's own command for adding a helper.

WHAT A FINDING IS WORTH. It is something to read, not a verdict. The reader
was run cold three times over public evaluations it had never seen, 21
repositories and about 537,000 prompts, and every finding was read by hand.
In files of prompts 8 of 11 were right, 2 were right or wrong by how the
harness is run, and 1 was wrong. In files of data (exam questions,
dialogues) it was sure 18 times and wrong 18 times, so a false premise in
fewer than two in a hundred of a file's items is now shown as worth a look
and not counted. A clean result means none of the wordings it knows was
there: of 19 real cases a hand search found in those files, it had been
sure of 8 and had shown nothing at all for 6. README.md has the whole
measure, and what it does not read yet.

WHAT IT CANNOT KNOW. Whether your harness keeps the model's context. If the
same conversation asked for the work first, "you just completed" is true:
say so with --stateful. It takes a harness that calls the model fresh for
each prompt unless told otherwise, and says so at the top of every report.
"""
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True       # a command that says it writes nothing leaves no cache behind (D214)

import pathlib
import shutil
import textwrap

import eval_lint

__all__ = ["main", "version", "wrapped", "terminal_width"]
HERE = pathlib.Path(__file__).resolve().parent


def version() -> str:
    """The folder's VERSION, or the installed package's, or nothing."""
    try:
        return (HERE / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    try:                                 # installed as a package: the package's own
        from importlib import metadata
        return metadata.version("aissay-trial-plate")
    except Exception:                    # noqa: BLE001
        return ""


def wrapped(text: str, width: int) -> str:
    """The report folded to `width`, each continuation set in two places
    past the line it continues."""
    out = []
    for line in text.split("\n"):
        if len(line) <= width:
            out.append(line)
            continue
        pad = " " * (len(line) - len(line.lstrip(" ")) + 2)
        out += textwrap.wrap(line, width=width, subsequent_indent=pad, break_long_words=False,
                             break_on_hyphens=False) or [line]
    return "\n".join(out)


def terminal_width(stream) -> int:
    """How wide the terminal is when `stream` is one, and 0 when it is a
    file or a pipe: a report that is being kept or searched is left one
    finding to a line."""
    try:
        if not stream.isatty():
            return 0
    except (AttributeError, ValueError):
        return 0
    return shutil.get_terminal_size((80, 24)).columns


MORE = (("--open", "a page in your browser to drop files on"),
        ("--apps", "alone: which programs on this computer have an assistant that can ask Trial Plate, and which it was added to"),
        ("--add", "alone, with the name of a program: put Trial Plate into it (chatgpt, codex, claude, claude-code, gemini and seven more)"),
        ("--remove", "alone, with the name of a program: take it out again"),
        ("--mcp", "alone: speak MCP on standard input and output, for a program with an assistant in it"),
        ("--sample", "read a small made-up evaluation instead of yours"),
        ("--markdown", "print the result as Markdown, for a GitHub job's summary"),
        ("--github", "print the result as notes on the lines of a pull request"),
        ("--sarif", "print the result as SARIF 2.1.0, for code scanning, Azure DevOps or an editor"),
        ("--junit", "print the result as JUnit's XML, for Jenkins, GitLab, CircleCI or Buildkite"),
        ("--gitlab", "print the result as GitLab's Code Quality report"))


def _for_this_terminal(text: str) -> str:
    width = terminal_width(sys.stdout)
    return wrapped(text, width - 1) if width >= 40 else text


def main(argv=None) -> int:
    """The checker, under the product's name. A terminal that cannot print
    a character gets an escape in its place and not a traceback: the
    prompts being read are other people's, in any language. A report going
    to a terminal is folded to it; --json never is."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--mcp"]:
        import trial_connect
        return trial_connect.serve()
    if argv == ["--apps"] or len(argv) == 2 and argv[0] in ("--add", "--remove"):
        import tools_apps
        return tools_apps.typed("trial-plate", version(), argv[0][2:], *argv[1:])
    mine = {flag for flag, _ in MORE if flag in argv}
    rest = [a for a in argv if a not in mine]
    if "--open" in mine:
        import trial_page
        if [a for a in rest if not a.startswith("-")]:
            print("--open starts with an empty page; drop the files on it.", file=sys.stderr)
        return trial_page.make(version(), {"sample": "--sample" in mine}).run()
    say = None
    form = next((f for f in ("--markdown", "--github", "--sarif", "--junit", "--gitlab") if f in mine), "")
    if form:
        import trial_ci
        say = getattr(trial_ci, form[2:])
        if form in ("--sarif", "--junit", "--gitlab"):
            shape = say

            def say(res):
                return shape(res, version()).rstrip("\n")

    def go(args):
        return eval_lint.main(args, prog="trial_plate.py", version=f"Trial Plate {version()}".strip(),
                              fold=_for_this_terminal, say=say, more=MORE)
    if "--sample" in mine:
        import trial_sample
        return trial_sample.read_with(lambda prompts, results: go(
            [str(p) for p in prompts] + ["--results", str(results)] + rest))
    return go(rest)


if __name__ == "__main__":
    sys.exit(main())
