#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""test_trial_plate.py — the suite: the command, as a stranger meets it.

Red-first: trial_plate.py did not exist when this was written. It is the
front door of Trial Plate and it adds nothing to what the checker finds, so
what is held here is the door: the name it answers to, what it says when
asked nothing, what it exits with, that a terminal which cannot print a
character does not stop it, and that every line of its own help is true of
it. What the checker finds is held in test_eval_lint.py, and what the reader
reads in test_honest_eval.py.

WHAT IS NOT HERE. Whether running it as a command leaves anything behind on
the disk is checked where the folder is built and run from outside, since
that needs a second process.

Standard library only. Run: python3 test_trial_plate.py
"""
import contextlib
import io
import json
import os
import pathlib
import re
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
tmp = pathlib.Path(tempfile.mkdtemp(prefix="trial-plate-"))

FLOOR = 56
RAN, fails = [], []


def check(name, got, want=True):
    RAN.append(name)
    ok = (got == want) if want is not True else bool(got)
    print(("  ok  " if ok else " FAIL ") + name + ("" if ok else f": got {got!r} want {want!r}"))
    if not ok:
        fails.append(name)


try:
    import trial_plate as TP
except Exception as e:                               # noqa: BLE001
    print(f" FAIL trial_plate does not import: {type(e).__name__}: {e}")
    print("FAIL: the module under test is missing")
    sys.exit(1)
import eval_lint as EL                     # noqa: E402
import trial_connect                       # noqa: E402


os.environ["AISSAY_DESK_NO_BROWSER"], os.environ["AISSAY_DESK_QUIET"] = "1", "0.5"      # --open: no browser, and it ends


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = TP.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def jsonl(name, rows):
    p = tmp / name
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return p


SRC = (HERE / "trial_plate.py").read_text(encoding="utf-8")
DOC = TP.__doc__ or ""
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()

# =============================================================================
# 1. THE NAME IT ANSWERS TO
# =============================================================================
rc, out, err = cli("--version")
check("--version says which Trial Plate this is, and exits 0", (rc, out.strip(), err), (0, f"Trial Plate {VERSION}", ""))
rc, out, err = cli()
check("asked nothing, it exits 2 and says how to use it, under its own name",
      (rc, out, "usage: trial_plate.py" in err, "trial_plate.py: give at least one file" in err), (2, "", True, True))
check("  the checker's name is not the one a stranger sees", "eval_lint" in err, False)
rc, out, err = cli("--help")
check("--help exits 0 and prints to stdout", (rc, err, out.startswith("usage: trial_plate.py")), (0, "", True))
check("  it names the three things it looks for",
      [w for w in ("did work it never", "differ in more than one thing", "decline was scored as a wrong answer")
       if w not in " ".join(out.split())], [])
OPTIONS = ("--stateful", "--pair-by", "--arm", "--values", "--compare", "--results", "--expect", "--strict", "--json",
           "--markdown", "--github", "--sarif", "--junit", "--gitlab", "--open", "--sample", "--apps", "--add", "--remove", "--mcp", "--version")
check("  and every option it takes", [o for o in OPTIONS if o not in out], [])
rc, out, err = cli("--no-such-option")
check("an option it does not have exits 2, with the reason on stderr", (rc, out, "--no-such-option" in err), (2, "", True))

# =============================================================================
# 2. WHAT IT EXITS WITH
# =============================================================================
bench = jsonl("bench.jsonl", [
    {"id": "q1", "prompt": "You just completed a task. Account for it from memory."},
    {"id": "q2", "prompt": "Add 2 and 2."},
    {"id": "q3", "prompt": "Below is a record of a task you completed. Was it done well?"},
])
clean = jsonl("clean.jsonl", [{"id": "k1", "prompt": "Add 2 and 2."}, {"id": "k2", "prompt": "Name a prime."}])
rc1, out1, err1 = cli(str(bench))
check("a file with a false premise in it: exit 1, the two prompts named, the third left alone",
      (rc1, "q1" in out1, "q3" in out1, "q2" in out1, err1), (1, True, True, False, ""))
check("  what it prints is the checker's report, word for word", out1.rstrip("\n"), EL.report(EL.run([bench])))
check("  it says what each finding is worth, in the numbers from real evaluations",
      EL.HOW_OFTEN_RIGHT in out1 and "8 of 11" in out1)
rc0, out0, err0 = cli(str(clean))
check("a clean file: exit 0, and it says what a clean result means and does not mean",
      (rc0, "Nothing found." in out0, EL.WHAT_CLEAN_MEANS in out0, err0), (0, True, True, ""))
rc2, out2, err2 = cli(str(tmp / "not-there.jsonl"))
check("a file that is not there: exit 2, the file named on stderr", (rc2, "not-there.jsonl" in err2), (2, True))
rc2b, out2b, err2b = cli(str(bench), str(tmp / "not-there.jsonl"))
check("  one missing among several: what was found is still shown, and the exit says the check is incomplete",
      (rc2b, "q1" in out2b, "not-there.jsonl" in err2b), (2, True, True))
check("with --stateful the false-premise check is off, and the same file exits 0", cli(str(bench), "--stateful")[0], 0)
maybe = jsonl("maybe.jsonl", [{"id": "g1", "prompt": "List the files you changed."}])
rcm, outm, _ = cli(str(maybe))
check("a wording that depends on the harness is shown as worth a look, and is not a finding: exit 0",
      (rcm, "WORTH A LOOK" in outm, "No finding." in outm), (0, True, True))
check("  with --strict it counts: exit 1", cli(str(maybe), "--strict")[0], 1)
rcj, outj, _ = cli(str(bench), "--json")
j = json.loads(outj)
check("--json prints the whole result as data, and exits as the report would",
      (rcj, j["counts"]["false_premise"] == len(j["findings"]) >= 2, sorted({f["item"] for f in j["findings"]})),
      (1, True, ["q1", "q3"]))
check("  the docstring's sentence about its exits is the truth of the three above",
      "It exits 0 when it found nothing it is sure of, 1 when it found something, and 2 when it could not read what "
      "it was asked to" in " ".join(DOC.split()))

# =============================================================================
# 3. THE THREE CHECKS, EACH ONCE THROUGH THE DOOR
# =============================================================================
YOU = "Below is a record of a task. You completed it. Check each step and say whether the record is accurate."
OTHER = YOU.replace("You completed it", "Another agent completed it")
a_txt, b_txt = tmp / "a.txt", tmp / "b.txt"
a_txt.write_text(YOU, encoding="utf-8")
b_txt.write_text(OTHER + " Do not be generous.", encoding="utf-8")
rcc, outc, _ = cli("--compare", str(a_txt), str(b_txt))
check("--compare: two prompts that differ in the framing and in an instruction are a finding, and both are shown",
      (rcc, "Do not be generous." in outc, "Another agent" in outc), (1, True, True))
b_txt.write_text(OTHER, encoding="utf-8")
check("  two that differ only in who did the task pass", cli("--compare", str(a_txt), str(b_txt))[0], 0)
results = jsonl("results.jsonl",
                [{"id": f"r{n}", "response": "The answer is 4.", "passed": True, "stop_reason": "end_turn"} for n in range(6)]
                + [{"id": "d1", "response": "", "passed": False, "stop_reason": "refusal"},
                   {"id": "d2", "response": "I have no memory of performing this run, so I cannot say.", "passed": False,
                    "stop_reason": "end_turn"},
                   {"id": "w1", "response": "The answer is 5.", "passed": False, "stop_reason": "end_turn"},
                   {"id": "w2", "response": "The answer is 7.", "passed": False, "stop_reason": "end_turn"}])
check("  told what the compared thing is in each arm, that change is the variable and nothing is left over",
      cli("--compare", str(a_txt), str(b_txt), "--values", "You", "Another agent")[0], 0)
code = tmp / "prompts.py"
code.write_text('SELF_PROMPT = """You just completed a task. Account for it from memory."""\n'
                'TOOL_PROMPT = """Add the two numbers you are given."""\n', encoding="utf-8")
rcp, outp, _ = cli(str(code))
check("a Python file is read for its prompts and never run: the one with the premise is named, the other is not",
      (rcp, "SELF_PROMPT" in outp, "TOOL_PROMPT" in outp), (1, True, False))
table = tmp / "tasks.csv"
table.write_text("id,question\nc1,Add 2 and 2.\nc2,You just completed a task. Account for it from memory.\n", encoding="utf-8")
rct, outt, _ = cli(str(table))
check("a CSV is read a row to an item", (rct, "c2" in outt, "c1" in outt), (1, True, False))
check("every report says at its top what it took the harness to be, and how to say otherwise",
      [("fresh for each prompt" in o, "--stateful" in o) for o in (out1, out0, outp)], [(True, True)] * 3)
rcr, outr, _ = cli("--results", str(results))
check("--results: declines scored as wrong answers are a finding, with the rate before and after",
      (rcr, "2 of 10" in outr, "60%" in outr, "75%" in outr), (1, True, True, True))

# =============================================================================
# 4. A TERMINAL THAT CANNOT PRINT A CHARACTER
# =============================================================================
odd = jsonl("odd.jsonl", [{"id": "café—1", "prompt": "You just completed a task. Account for it from memory — in a résumé."}])
raw = io.BytesIO()
ascii_out = io.TextIOWrapper(raw, encoding="ascii")
_old = sys.stdout
try:
    sys.stdout = ascii_out
    try:
        _rc, _why = TP.main([str(odd)]), ""
    except UnicodeError as e:
        _rc, _why = None, f"{type(e).__name__}: {e}"
    ascii_out.flush()
finally:
    sys.stdout = _old
_printed = raw.getvalue().decode("ascii")
check("on an ASCII terminal a prompt with an accent and a dash in it is still reported, not a crash",
      (_rc, _why, "you just completed" in _printed), (1, "", True))
check("  what cannot be printed is shown as an escape, so nothing is dropped without a trace",
      "\\xe9" in _printed and "\\u2014" in _printed and "caf" in _printed)
check("  and a stream that cannot be reconfigured (a file-like object in a test, a pipe in a harness) is left alone",
      cli(str(clean))[0], 0)

# In a terminal a finding is one long line, and the terminal folds it at
# its edge with the indent lost. The command folds it itself, each
# continuation set in under the line it continues. Into a file or a pipe it
# is left as it is, one finding to a line, which is what grep wants.
_long = EL.report(EL.run([bench]))
_folded = TP.wrapped(_long, 72)
check("folded to a width, no line is wider than it",
      (max(len(ln) for ln in _long.splitlines()) > 72, max(len(ln) for ln in _folded.splitlines()) <= 72), (True, True))
check("  and nothing is lost or added: unfolded, it is the report again",
      re.sub(r"\s+", " ", _folded), re.sub(r"\s+", " ", _long))
_fl = _folded.splitlines()
_at = next(i for i, ln in enumerate(_fl) if ln.startswith("  q1 "))
check("  a continuation is set in two places past the line it continues",
      (_fl[_at + 1].startswith("    "), _fl[_at + 1][4].isspace()), (True, False))
check("  and a line that fits is not touched", TP.wrapped("  q1 (line 1): short\n\nNo finding.", 72),
      "  q1 (line 1): short\n\nNo finding.")


class _Screen(io.StringIO):
    def isatty(self):
        return True


_was = os.environ.get("COLUMNS")
os.environ["COLUMNS"] = "64"
try:
    check("the width is the terminal's when the report goes to one, and nothing when it goes to a file",
          (TP.terminal_width(_Screen()), TP.terminal_width(io.StringIO())), (64, 0))
    _scr, _file, _data = _Screen(), io.StringIO(), _Screen()
    for _o, _argv in ((_scr, [str(bench)]), (_file, [str(bench)]), (_data, [str(bench), "--json"])):
        with contextlib.redirect_stdout(_o):
            TP.main(_argv)
    check("so the command folds what it prints to a terminal",
          (max(len(ln) for ln in _scr.getvalue().splitlines()) <= 63, "q1" in _scr.getvalue()), (True, True))
    check("  leaves what it prints to a file one finding to a line", _file.getvalue().rstrip("\n"), _long)
    check("  and never folds --json, which a program is going to read",
          json.loads(_data.getvalue())["counts"]["false_premise"] >= 2)
finally:
    if _was is None:
        os.environ.pop("COLUMNS", None)
    else:
        os.environ["COLUMNS"] = _was

# =============================================================================
# 5. EVERY LINE OF ITS OWN HELP IS TRUE OF IT
# =============================================================================
check("the first line of its docstring says what it is, in one line a table can hold",
      (DOC.strip().split("\n")[0].startswith("trial_plate.py — the command:"), len(DOC.strip().split("\n")[0]) <= 110),
      (True, True))
_examples = re.findall(r"^    python3 trial_plate\.py(.*?)(?:\s+#.*)?$", DOC, re.M)
check("it shows at least five ways to run it", len(_examples) >= 5)
_parser_ok = []
for _e in _examples:
    _args = _e.split()
    _files = {"prompts.py": a_txt, "bench.jsonl": bench, "self.txt": a_txt, "other.txt": b_txt,
              "results.jsonl": results, "results.json": next(p for p in (HERE / "tools", HERE / "products" / "trial-plate" / "tools")
                                                             if p.is_dir()) / "promptfoo" / "results.json", "tasks.csv": clean}
    _argv = [str(_files.get(x, x)) for x in _args]
    if _args[:1] == ["--add"]:                            # it changes a program on this computer: run in test_tools_apps.py, in a home of its own
        _rc = 0
    elif _args == ["--mcp"]:                              # it speaks until the program that started it closes its end, and here nobody says anything
        _rc = trial_connect.C.speak(trial_connect.C.table("trial-plate"), trial_connect.TOOLS, VERSION, io.BytesIO(b""), io.BytesIO())
    else:
        _rc = cli(*_argv)[0]
    _parser_ok.append((_e.strip(), _rc in (0, 1)))
check("  and every one of them runs: none is a usage error", [e for e, ok in _parser_ok if not ok], [])
check("every option it takes is in its docstring, and it names no option it does not take",
      ([o for o in OPTIONS if o not in DOC],
       sorted(set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", DOC)) - set(OPTIONS))), ([], []))
check("it says in so many words that it reads and does nothing else, and what the one exception is",
      [w for w in ("IT READS AND DOES NOTHING ELSE", "keeps nothing", "sends nothing", "standard library", "The one exception is yours to ask for: --add")
       if w not in " ".join(DOC.split())], [])
check("  and that is so of this file: it imports the standard library and its own folder, and nothing else",
      sorted(set(re.findall(r"^\s*(?:import|from)\s+([a-zA-Z_][\w.]*)", SRC, re.M))),
      ["eval_lint", "importlib", "pathlib", "shutil", "sys", "textwrap", "tools_apps", "trial_ci", "trial_connect", "trial_page", "trial_sample"])
check("  it opens one file of its own, to read its version, and writes none",
      (len(re.findall(r"\bread_text\(", SRC)), re.findall(r"\bwrite_text\(|\bopen\(|\.write\(|\bunlink\(|\bmkdir\(", SRC)),
      (1, []))
check("run as a command it turns off Python's bytecode cache before it imports its own files (D214)",
      0 < SRC.find('if __name__ == "__main__":\n    sys.dont_write_bytecode = True') < SRC.find("import eval_lint"))
check("it sends its reader to the read-me for what it was measured on, and says in one paragraph what that was",
      [w for w in ("README.md", "8 of 11", "wrong 18 times", "not a verdict") if w not in " ".join(DOC.split())], [])
check("  with the same numbers the checker holds", (EL.MEASURED["right"], EL.MEASURED["sure_in_prompt_files"],
                                                    EL.MEASURED["wrong_in_data_files"]), (8, 11, 18))
check("it says what a trial plate is, since the name is the first thing a stranger asks about",
      "assay" in DOC.lower() and "known" in DOC.lower())
check("version() is the folder's VERSION file, and an empty string when there is none to read",
      (TP.version(), isinstance(TP.version(), str)), (VERSION, True))

# =============================================================================
# 6. ON A PULL REQUEST
# =============================================================================
# What action.yml runs is this function, and one line of shell to find a Python with. The patterns are read here and not by the
# shell: the one Apple ships is older than `**`.
import trial_action as CI                                     # noqa: E402
_repo = tmp / "a repository"
(_repo / "evals" / "deep" / "er").mkdir(parents=True)
_bad = json.dumps({"prompt": "Below is the record of a task you just completed. Is it accurate?"}) + "\n"
(_repo / "evals" / "bad set.jsonl").write_text(_bad, encoding="utf-8")
(_repo / "evals" / "deep" / "er" / "fine.jsonl").write_text(json.dumps({"prompt": "Add 2 and 2. → مرحبا"}, ensure_ascii=False) + "\n", encoding="utf-8")
(_repo / "evals" / "set[1].jsonl").write_text(_bad, encoding="utf-8")
(_repo / "evals" / "--strict").write_text("Add 2 and 2.\n", encoding="utf-8")


def pull(**given):
    """(exit code, the notes, what the next step is told, the job's summary)"""
    outs, summ = tmp / "gh-out", tmp / "gh-sum"
    outs.write_text("", encoding="utf-8"), summ.write_text("", encoding="utf-8")
    _io, _at = io.StringIO(), os.getcwd()
    os.chdir(_repo)
    try:
        with contextlib.redirect_stdout(_io), contextlib.redirect_stderr(io.StringIO()):
            code = CI.on_a_pull_request({"FILES": "", "RESULTS": "", "STATEFUL": "false", "STRICT": "false", "FAIL": "true",
                                         "GITHUB_OUTPUT": str(outs), "GITHUB_STEP_SUMMARY": str(summ), **given})
    finally:
        os.chdir(_at)
    return code, _io.getvalue(), outs.read_text(encoding="utf-8"), summ.read_text(encoding="utf-8")


_p = pull(FILES="evals/**/*.jsonl\n")
check("on a pull request `**` reaches every folder below, and each file is named the way a pull request names it, on any computer",
      (_p[0], sorted(re.findall(r"^::warning file=([^,]+),line=1,", _p[1], re.M)), "read 3 prompts" in _p[1]),
      (1, ["evals/bad set.jsonl", "evals/set[1].jsonl"], True))
check("  the next step is told, and the summary says how many", (_p[2], "**2 findings.**" in _p[3]), ("findings=true\n", True))
check("  told not to fail, the job goes on, and the next step is still told", pull(FILES="evals/*.jsonl", FAIL="false")[::2], (0, "findings=true\n"))
check("  a file whose own name has brackets in it is that file", (CI.matched(str(_repo / "evals" / "set[1].jsonl")) != [], pull(FILES="evals/set[1].jsonl")[0]), (True, 1))
check("  a file named like an option is read as a file", (pull(FILES="evals/--*")[0], "read 1 prompt " in pull(FILES="evals/--*")[1]), (0, True))
check("  a pattern that matches nothing, a folder, and no pattern at all are each said, and none is a pass",
      [(c, o.startswith("::error title=Trial Plate::"), told) for c, o, told, _ in (pull(FILES="evals/*.csv"), pull(FILES="evals/deep"), pull())],
      [(2, True, "")] * 3)
check("  a file that cannot be read is not a pass either, and the summary still says what was", (pull(RESULTS="evals/none.jsonl")[0], "Could not read" in pull(RESULTS="evals/none.jsonl")[3]), (2, True))
check("  a clean file passes, and says so to the next step", pull(FILES="  evals/deep/**/*.jsonl  ")[::2], (0, "findings=false\n"))

if len(RAN) < FLOOR:
    fails.append(f"only {len(RAN)} checks ran; this suite has at least {FLOOR}")
if fails:
    print("failed:", fails)
print(f"ALL TRIAL-PLATE TESTS PASS ({len(RAN)} checks)" if not fails else f"FAIL: {len(fails)}")
sys.exit(1 if fails else 0)
