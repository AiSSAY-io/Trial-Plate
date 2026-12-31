#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""test_eval_facts.py — the suite: the arithmetic, the page and the pull request.

The sums are held to values worked out elsewhere (SciPy 1.x: fisher_exact,
binomtest, and binomtest's own Wilson interval), written here as numbers.
"""
import base64
import contextlib
import io
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import eval_facts as F                                          # noqa: E402
import eval_lint as L                                           # noqa: E402
import trial_ci                                                 # noqa: E402
import trial_page                                               # noqa: E402
import trial_plate                                              # noqa: E402
import trial_sample                                             # noqa: E402

FLOOR = 101
RAN, fails = [], []


def check(name, got, want=True):
    RAN.append(name)
    ok = (got == want) if want is not True else bool(got)
    print(("  ok  " if ok else " FAIL ") + name + ("" if ok else f": got {got!r} want {want!r}"))
    if not ok:
        fails.append(name)


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = trial_plate.main(list(argv))
    return rc, out.getvalue()


# ---- the sums, against SciPy's
for args, want in (((72, 100, 75, 100), 0.748836760746), ((8, 10, 1, 10), 0.005477494642), ((3, 4, 1, 4), 0.485714285714),
                   ((0, 10, 10, 10), 1.0825088224e-05), ((5, 10, 5, 10), 1.0), ((0, 7, 0, 9), 1.0), ((40, 200, 70, 200), 0.001111368830)):
    check(f"Fisher's exact test, {args[0]} of {args[1]} against {args[2]} of {args[3]}", round(F.fisher(*args), 10), round(want, 10))
for args, want in (((10, 2), 0.03857421875), ((5, 5), 1.0), ((0, 0), 1.0), ((0, 6), 0.03125), ((30, 12), 0.007915897335)):
    check(f"McNemar's exact test, {args[0]} against {args[1]}", round(F.mcnemar(*args), 9), round(want, 9))
for args, want in (((6, 10), (0.312673770, 0.831819670)), ((0, 10), (0.0, 0.277532800)), ((10, 10), (0.722467200, 1.0)), ((50, 100), (0.403831530, 0.596168470))):
    check(f"Wilson's interval, {args[0]} of {args[1]}", tuple(round(x, 6) for x in F.wilson(*args)), tuple(round(x, 6) for x in want))
check("the order of the arms does not change the chance", F.fisher(3, 40, 11, 38), F.fisher(11, 38, 3, 40))
check("large files are counted without running out of numbers", 0 < F.fisher(51000, 100000, 50000, 100000) < 1e-4)


check("  nothing against nothing, and none of either, show nothing", (F.fisher(0, 0, 1, 5), F.fisher(1, 5, 0, 0), F.fisher(0, 5, 0, 3), F.wilson(0, 0)),
      (1.0, 1.0, 1.0, (0.0, 1.0)))
check("  and no chance is ever over 1", [x for x in ((a, 9, b, 8) for a in range(10) for b in range(9)) if not 0 < F.fisher(*x) <= 1], [])
check("a chance is written with the digits it deserves", [F._p(x) for x in (0.0004, 0.001, 0.049, 0.0999, 0.1, 0.5)],
      ["p < 0.001", "p = 0.001", "p = 0.049", "p = 0.100", "p = 0.10", "p = 0.50"])
check("  and said in words", [F._often(x) for x in (0.0004, 0.001, 0.049, 0.5, 0.66, 0.67, 1.0)],
      ["less than 1 time in 1,000", "about 1 time in 1,000", "about 1 time in 20", "about 1 time in 2", "about 1 time in 2", "most of the time", "most of the time"])
check("  one is one, and two are two", [F._s(1, "row"), F._s(2, "row"), F._s(1200, "row")], ["1 row", "2 rows", "1,200 rows"])
check("  four are named, and of five the fifth is counted", [F._names(list("abcd")), F._names(list("abcde"))], ["a, b, c, d", "a, b, c, d and 1 more"])
check("the right answer an item names is one short thing", [F._key_of({"answer": v}) for v in (["A"], ("B",), ["A", "B"], [], True, 3, 2.5, "", " ", " b ", "x" * 40, "x" * 41, None)],
      ["A", "B", None, None, "True", "3", None, None, None, "b", "x" * 40, None, None])
check("  by the first name for one that has it", (F._key_of({"answer": "", "target": "T"}), F._key_of("A"), F._key_of({"question": "A"})), ("T", None, None))


def results(rows, name="r"):
    return F.about_results(rows, L._passed, "passed", L.ARM_KEYS, L.PAIR_KEYS, L.ID_KEYS, name)


def arm(name, right, of, ids=None):
    return [{"model": name, "passed": i < right, **({"id": f"{ids}{i}"} if ids is not None else {})} for i in range(of)]


def kinds(facts):
    return [f["fact"] for f in facts]


# ---- what is said of results
f = results(arm("a", 72, 100) + arm("b", 75, 100))
check("two models close together: the gap is said to be what luck does", (kinds(f), f[0]["test"], "does not show that they differ" in f[0]["text"],
      "most of the time" in f[0]["text"]), (["chance"], "fisher", True, True))
f = results(arm("a", 20, 100) + arm("b", 45, 100))
check("two far apart: the chance is said, and not that nothing is shown", (f[0]["p"] < 0.001, "does not show" in f[0]["text"]), (True, False))
same = [{"model": m, "id": f"q{i}", "passed": ok} for i in range(40) for m, ok in (("a", i < 20), ("b", i < 20 or i < 28))]
f = results(same)
check("the same items in both arms are compared item by item", (f[0]["test"], round(f[0]["p"], 9)), ("mcnemar", 0.0078125))
check("  and it says on how many they differ", "the same 40 items and differ on 8" in f[0]["text"])
check("ids that are not the same in both arms are not taken for the same items", results(arm("a", 5, 40, "x") + arm("b", 9, 40, "y"))[0]["test"], "fisher")
check("no gap is said to be no gap", "no gap" in results(arm("a", 5, 20) + arm("b", 5, 20))[0]["text"])
check("three arms are two comparisons, and that is said", kinds(results(arm("a", 5, 20) + arm("b", 6, 20) + arm("c", 9, 20))), ["chance", "chance", "many_arms"])
check("a few rows and one arm: the range is said", kinds(results([{"passed": i < 6} for i in range(10)])), ["few_rows"])
check("  many rows and one arm: nothing needs saying", results([{"passed": i % 2 == 0} for i in range(400)]), [])
_few = lambda n: kinds(results([{"passed": i % 2 == 0} for i in range(n)]))  # noqa: E731
check("  under a hundred it is said, and at a hundred it is not", (_few(99), _few(100)), (["few_rows"], []))
_mods = lambda n: kinds(results([{"model": f"m{i % n}", "passed": True} for i in range(200)]))  # noqa: E731
check("twelve models are twelve arms, and thirteen names are not a comparison", (_mods(12).count("chance"), _mods(13)), (11, []))
check("  a name missing from one row is not an arm", kinds(results(arm("a", 5, 60) + arm("b", 5, 60) + [{"passed": True}])), [])
twice = [{"model": m, "id": f"q{i % 20}", "passed": i % 3 == 0} for m in ("a", "b") for i in range(40)]
check("ids that are there twice in an arm do not tell one item from another", results(twice)[0]["test"], "fisher")
one_shared = [{"model": m, "id": i, "passed": True} for m, i in (("a", "q1"), ("a", "q2"), ("b", "q1"), ("b", "q3"))]
check("  nor does one item in common", results(one_shared)[0]["test"], "fisher")
some_shared = [{"model": m, "id": f"q{i}", "passed": i % 2 == 0} for m, n in (("a", 40), ("b", 30)) for i in range(n)]
check("  and an arm with items the other never had is compared by the totals, all of them counted", (results(some_shared)[0]["test"], "20 of 40" in results(some_shared)[0]["text"]),
      ("fisher", True))
g = lambda rows: F.about_results(rows, L._passed, "passed", L.ARM_KEYS, L.PAIR_KEYS, L.ID_KEYS, "g", graded=lambda x: float(x) if x is not None else None)  # noqa: E731
f = g([{"model": "a", "passed": 1}, {"model": "a", "passed": 4}, {"model": "b", "passed": 5}, {"model": "b", "passed": None}, "not a row"])
check("grades: the mean of each arm, no range and no chance", (kinds(f), "The means: 2.5 for 'a' (2 rows), 5 for 'b' (1 row)." in f[0]["text"]), (["graded"], True))
check("  with one arm no means are listed", "means" in g([{"passed": 1}, {"passed": 4}])[0]["text"], False)
check("rows with no score are not counted", results([{"passed": None}, {"passed": "?"}]), [])
check("a field with one value in every row is not an arm", kinds(results([{"model": "a", "passed": True}] * 5)), ["few_rows"])


# ---- what is said of items
def items(rows, arm_=None):
    return F.about_items([{"id": r.get("id", str(n)), "text": r["prompt"], "raw": r} for n, r in enumerate(rows)], "f", arm_)


q = [{"prompt": f"question {i}", "answer": "A" if i % 10 < 6 else "BCD"[i % 3]} for i in range(100)]
f = items(q)
check("the commonest right answer, and what always giving it scores", (kinds(f), f[0]["share"], "always says 'A' scores 60%, not 25%" in f[0]["text"]), (["guessing"], 0.6, True))
check("  an even key is left alone", items([{"prompt": f"q{i}", "answer": "ABCD"[i % 4]} for i in range(100)]), [])
check("  so is a key that is not a choice from a list", items([{"prompt": f"q{i}", "answer": str(i)} for i in range(100)]), [])
check("  and a file too small to say it of", items(q[:12]), [])
_key = lambda n, answers: items([{"prompt": f"q{i}", "answer": answers[0] if i % 2 else answers[1 + i // 2 % (len(answers) - 1)]} for i in range(n)])  # noqa: E731
check("  at twenty items it is said", (kinds(_key(20, "ABC")), kinds(_key(19, "ABC"))), (["guessing"], []))
check("  with ten answers to choose from it is said, and with eleven the key is not a list to choose from", (kinds(_key(100, "ABCDEFGHIJ")), kinds(_key(100, "ABCDEFGHIJK"))),
      (["guessing"], []))
check("  two answers are a choice too", "scores 80%, not 50%" in items([{"prompt": f"q{i}", "answer": i % 5 > 0} for i in range(50)])[0]["text"])
check("  nine in ten items must name one", (kinds(items([{"prompt": f"q{i}", **({"answer": "A" if i % 3 else "B"} if i % 10 else {})} for i in range(100)])),
      kinds(items([{"prompt": f"q{i}", **({"answer": "A" if i % 3 else "B"} if i % 9 else {})} for i in range(100)]))), (["guessing"], []))
check("one right answer for every item", "scores 100%" in items([{"prompt": f"q{i}", "answer": "yes"} for i in range(30)])[0]["text"])
f = items([{"id": "a", "prompt": "What  is 2+2?"}, {"id": "b", "prompt": "what is 2+2?"}, {"id": "c", "prompt": "other"}])
check("a prompt that is there twice is named, whatever its spacing and capitals", (kinds(f), f[0]["n"], "(b)" in f[0]["text"]), (["repeats"], 1, True))
f = items([{"id": "a", "prompt": "Capital of X?", "answer": "P"}, {"id": "b", "prompt": "Capital of X?", "answer": "Q"}])
check("  and one with two right answers is said to be wrong in one of them", (kinds(f), "One of them is wrong" in f[0]["text"]), (["two_keys", "repeats"], True))
f = items([{"id": "a", "prompt": "Capital of X?", "answer": "P"}, {"id": "b", "prompt": "Capital of X?"}, {"id": "c", "prompt": "Capital of X?", "answer": " p"}])
check("  but not where one names no answer, or where the two are the same one", (kinds(f), f[0]["n"]), (["repeats"], 2))
check("  a sample run again on purpose is not a repeat", items([{"prompt": "x", "seed": 1}, {"prompt": "x", "seed": 2}]), [])
check("  nor are the two arms of a pair", items([{"prompt": "x", "arm": "a"}, {"prompt": "x", "arm": "b"}], "arm"), [])

# ---- they are facts, and not findings
clean = trial_sample.read_with(lambda ps, r: L.run([], results=r))
check("the sample's score comes with its range", kinds(clean["facts"]), ["few_rows"])
rc, out = run("--sample", "--json")
got = json.loads(out)
check("the command's sample finds one of everything it looks for", (rc, sorted(k for k, v in got["counts"].items() if v)),
      (1, ["confounded_pair", "declines_scored_as_failures", "false_premise"]))
tmp = pathlib.Path(__import__("tempfile").mkdtemp(prefix="facts-"))
(tmp / "ok.csv").write_text("model,passed\n" + "".join(f"{m},{int(i < k)}\n" for m, k in (("a", 9), ("b", 10)) for i in range(30)), encoding="utf-8")
rc, out = run("--results", str(tmp / "ok.csv"))
check("a gap that could be luck is worth knowing, and does not fail a CI step", (rc, "WORTH KNOWING" in out), (0, True))

# ---- on a pull request
hostile = {"check": "false_premise", "item": "x\n::error::own", "where": "line 7", "matched": "you just did,\r\n::set-output name=a::b", "problem": "50% | bad",
           "try": "", "file": "a,b:c.py"}
res = {"findings": [hostile], "possible": [], "facts": [], "errors": [], "prompts": 1, "strict": False}
g = trial_ci.github(res)
check("a note is on the line it is about", g.startswith("::warning file=a%2Cb%3Ac.py,line=7,title="))
check("  a prompt cannot start a command of its own", [x for x in g.splitlines() if x.startswith("::")][1:], [])
check("  a percent sign is written so that it stays one", "50%25 | bad" in g)
m = trial_ci.markdown({**res, "possible": [hostile]})
check("in the summary, a prompt cannot add a column or a line to the table", ("50% \\| bad" in m, sum(x.startswith("| a") for x in m.splitlines())), (True, 2))
m = trial_ci.markdown({**res, "findings": [{**hostile, "matched": "<img src=x>[a](http://b)"}]})
check("  nor a picture or a link", ("<img" in m, "[a](" in m), (False, False))
check("nothing found says what that means", L.WHAT_CLEAN_MEANS in trial_ci.markdown({**res, "findings": []}))

# ---- the page
SURE_WITH_NO_SWAP = "Here is a task you completed. Yesterday you deployed the service. Were both right?"


def up(name, text):
    return {"name": name, "data": base64.b64encode(text.encode()).decode()}


R = {"findings": [{"check": "false_premise", "file": "evals/a.py", "item": "REVIEW", "where": "line 7", "matched": "you just did", "problem": "asserts work", "try": "an agent did"},
                  {"check": "confounded_pair", "file": "p.jsonl", "pair": "p2", "where": "line 3 and line 4", "problem": "differs in 2 ways"},
                  {"check": "declines_scored_as_failures", "problem": "2 of 10 rows are refusals"}],
     "possible": [{"check": "possible_false_premise", "item": "X", "where": "", "matched": "you wrote", "problem": "may be so"}],
     "facts": [{"text": "60% of 10 rows"}], "errors": ["no.csv: not there"], "prompts": 1}
check("the whole of what a pull request is told, to the letter: a warning on its line for each finding, a notice for the rest, no comma or colon loose in a title",
      trial_ci.github(R).splitlines(),
      ['::warning file=evals/a.py,line=7,title=Trial Plate%2C False premise::REVIEW: "you just did" asserts work. Try: "an agent did", and show it the record.',
       "::warning file=p.jsonl,line=3,title=Trial Plate%2C Differs in more than one thing::p2: differs in 2 ways",
       "::warning title=Trial Plate%2C Declines scored as wrong answers::2 of 10 rows are refusals",
       '::notice title=Trial Plate%2C Worth a look::X: "you wrote" may be so.',
       "::notice title=Trial Plate%2C Worth knowing::60%25 of 10 rows",
       "::error title=Trial Plate%2C Could not read::no.csv: not there",
       "Trial Plate read 1 prompt and found 3 things it is sure of."])
check("  asked to be strict, what is worth a look is a warning too", [x.split(" title")[0] for x in trial_ci.github({**R, "strict": True}).splitlines()[3:5]],
      ["::warning", "::notice"])
check("  one thing is one, and two prompts are two", trial_ci.github({**R, "findings": R["findings"][:1], "prompts": 2}).splitlines()[-1],
      "Trial Plate read 2 prompts and found 1 thing it is sure of.")
md = trial_ci.markdown(R).splitlines()
check("the summary, to the letter", [x for x in md if x and x != trial_ci.__dict__.get("HOW_OFTEN_RIGHT", L.HOW_OFTEN_RIGHT)],
      ["## Trial Plate", "Read 1 prompt. **3 findings.**", "| Where | What |", "|---|---|",
       '| a.py REVIEW line 7 | **False premise.** "you just did" asserts work. Try: "an agent did", and show it the record. |',
       "| p.jsonl p2 line 3 and line 4 | **Differs in more than one thing.** differs in 2 ways |",
       "| results | **Declines scored as wrong answers.** 2 of 10 rows are refusals |",
       "<details><summary>Worth a look: true or not by how your harness is run</summary>", "| Where | What |", "|---|---|",
       '| X | **Worth a look.** "you wrote" may be so. |', "</details>", "**Worth knowing**", "- 60% of 10 rows", "- Could not read: no.csv: not there"])
check("  how often it is right is said beside a false premise, and not beside anything else",
      (L.HOW_OFTEN_RIGHT in trial_ci.markdown(R), L.HOW_OFTEN_RIGHT in trial_ci.markdown({**R, "findings": R["findings"][1:]})), (True, False))
none = trial_ci.markdown({**R, "findings": [], "possible": [], "facts": [], "errors": []})
check("  with nothing found it says so, says what that means, and has no empty table",
      ("**No finding.**" in none, L.what_clean_means({**R, "findings": []}) in none, "|" in none, "Worth" in none.split("That means")[0]), (True, True, False, False))
many = lambda n: trial_ci.markdown({**R, "findings": [{"check": "confounded_pair", "problem": f"n{i}"} for i in range(n)], "possible": []})  # noqa: E731
check("  fifty rows are all there, and of fifty-one the last is counted", ("more |" in many(50), "| | and 1 more |" in many(51), many(51).count("Differs in more")), (False, True, 50))

# ---- a file dropped on the page: what it is taken for
def taken(row):
    r = trial_page.check({"files": [up("f.jsonl", "\n".join(json.dumps(row) for _ in range(2)))]})
    return "results" if r["results"] else f"{r['prompts']} prompts"


for name, row, want in (("a prompt beside a score, as a set of items has", {"prompt": "p", "passed": True}, "2 prompts"),
                        ("  with what the model replied", {"prompt": "p", "passed": True, "response": "x"}, "results"),
                        ("  with why the reply stopped", {"prompt": "p", "passed": True, "stop_reason": "end_turn"}, "results"),
                        ("a score with nothing asked beside it", {"id": "a", "passed": True}, "results"),
                        ("  or with an answer beside it", {"answer": "x", "passed": 0}, "results"),
                        ("a prompt, its right answer and a score", {"prompt": "p", "answer": "x", "passed": 0}, "2 prompts"),
                        ("a conversation and a score", {"messages": [{"role": "user", "content": "hi"}], "score": 1}, "2 prompts"),
                        ("a reply with no score", {"response": "x"}, "0 prompts")):
    check(f"{name}: {want}", taken(row), want)
two = trial_page.check({"files": [up("a.csv", "passed,response\n1,x\n0,\n"), up("b.csv", "passed,response\n1,x\n0,\n"), up("c.bin", "\x00\x01")]})
check("two files of results are both read", [f["check"] for f in two["findings"]].count("declines_scored_as_failures"), 2)
r = trial_page.check({"text": "You just completed the task below. Is it right?\n\nHere is a task you completed yesterday. Say whether it is accurate."})
check("two wordings in one prompt are both put right, each where it stands, and the first keeps its capital", r["reworded"],
      "An AI agent just completed the task below. Is it right?\n\nHere is a task an AI agent completed yesterday. Say whether it is accurate.")
check("  what it is sure of and what is only worth a look are kept apart", ({f["check"] for f in r["findings"]}, r["prompts"]), ({"false_premise"}, 1))
said = [trial_page.compare({"a": a, "b": b})["said"] for a, b in (("Same.", "Same."), ("You wrote this.", "Another agent wrote this."), ("You wrote this.", "Another agent wrote this. Be strict."))]
check("two prompts side by side: what is said of the same, of one thing apart, and of two", [s.split(".")[0] for s in said],
      ["They are the same", "They differ in one thing, so a gap between their results can be put down to it, as far as the prompts go",
       "'A' and 'B' are compared as if one thing changed between them"])
r = trial_page.check({"files": [up(n, t) for n, t in trial_sample.FILES.items()]})
check("files dropped together are told apart: prompts are read, results are scored", (r["prompts"], r["results"]["rows"], len(r["findings"])), (7, 10, 4))
check("  and nothing in the answer says where they were held", "aissay-desk" in json.dumps({k: v for k, v in r.items() if k not in ("files", "results")}), False)
check("a file of items with a right answer in it is not taken for results",
      trial_page.check({"files": [up("q.jsonl", '{"question": "2+2?", "answer": "4", "label": "math"}\n' * 3)]})["prompts"], 3)
one = trial_page.check({"text": "Below is the record of a task you completed. Is it right?"})
check("a pasted prompt is read, and the wording is shown where it stands", (one["findings"][0]["context"][1], one["findings"][0]["where"]), ("a task you completed", "line 1"))
check("  and is given back reworded, with nothing left that it is sure of", (one["reworded"], L.lint_items([{"id": "", "where": "", "text": one["reworded"]}])),
      ("Below is the record of a task an AI agent completed. Is it right?", []))
check("  a capital stays a capital", trial_page.check({"text": "Your own output is below. Check it."})["reworded"][:2] in ("An", ""))
check("  no rewording is offered while something it is sure of would be left", trial_page.check(
    {"text": SURE_WITH_NO_SWAP})["reworded"], "")
check("  with the context kept, there is nothing to say", trial_page.check({"text": "Below is a task you completed.", "stateful": True})["findings"], [])
c = trial_page.compare({"a": "You wrote this. Is it right?", "b": "Another agent wrote this. Is it right? Be strict."})
check("two prompts that differ in two things", (c["single"], len(c["ways"])), (False, 2))
check("  in one", trial_page.compare({"a": "You wrote this. Is it right?", "b": "Another agent wrote this. Is it right?"})["single"])
check("  in none", trial_page.compare({"a": "Same.", "b": "same"})["identical"])
try:
    trial_page.compare({"a": "x", "b": " "})
    said = ""
except ValueError as e:
    said = str(e)
check("  one box empty is said in words", "both boxes" in said)
d = trial_page.make("1", {"sample": False})
check("what the page shows is put in as text: no markup is ever made from a prompt",
      [w for w in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(") if w in d.script], [])
d.http.server_close()
M = L.MEASURED
check("the page's one line about how often it is right is the measured one", f"{M['right']} of the {M['sure_in_prompt_files']} it was sure of" in trial_page.FOOT)

__import__("shutil").rmtree(tmp, ignore_errors=True)
if len(RAN) < FLOOR:
    fails.append(f"only {len(RAN)} checks ran; this suite has at least {FLOOR}")
print(f"ALL EVAL-FACTS TESTS PASS ({len(RAN)} checks)" if not fails else f"FAIL: {len(fails)} {fails}")
sys.exit(1 if fails else 0)
