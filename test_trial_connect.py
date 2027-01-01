# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
test_trial_connect.py — what an assistant is told when it asks Trial Plate.

The checks and the arithmetic have their own suites. This one is about what
a person asks in a chat: "is 71 better than 64?", one prompt pasted, a file
attached, a folder named, a folder a Mac keeps shut; and about what comes
back, which an assistant has to be able to say in a sentence.
"""
import builtins, json, math, os, pathlib, shutil, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_facts as F                                        # noqa: E402
import tools_connect as C                                     # noqa: E402
import trial_connect as T                                     # noqa: E402
import trial_sample as S                                      # noqa: E402
RAN, fails = [], []
tmp = pathlib.Path(tempfile.mkdtemp())


def check(name, got, want=True):
    RAN.append(name)
    if got != want:
        fails.append(name)
        print(f" FAIL {name}: got {got!r} want {want!r}")


def ask(tool, **q):
    return C.call(T.TOOLS, tool, q)[0]


def gap(a, n, b, m, **more):
    return ask("trial_gap", right_a=a, of_a=n, right_b=b, of_b=m, **more)


# --- is this gap real? --------------------------------------------------------------------------------
r = gap(71, 100, 64, 100)
check("71 OF 100 AGAINST 64 OF 100: it could be luck, and it says so first", (r["in_short"].startswith("71% against 64%: with no real difference at all, a gap this size would turn up about 1 time in 3"), "does not show that one is better" in r["in_short"]), (True, True))
check("  with what each score stands for, how it was worked out, and what would settle it", (r["a"], r["b"], r["worked_out_by"], r["to_settle_it"]),
      ({"score": "71% (71 of 100)", "really_somewhere_between": "61% and 79%"}, {"score": "64% (64 of 100)", "really_somewhere_between": "54% and 73%"}, "Fisher's exact test, by the totals", "About 700 questions each, if the real gap is the size of this one."))
check("  and that a sharper test is there if both answered the same questions", "only_a_right" in r["sharper"])
r = gap(710, 1000, 640, 1000)
check("the same gap over a thousand questions is hard to put down to luck, and nothing more is asked for", ("hard to put down to luck" in r["in_short"], "to_settle_it" in r), (True, False))
r = gap(71, 100, 64, 100, only_a_right=8, only_b_right=1)
check("  and so is it where the same questions were answered and one lost only one of them", (r["worked_out_by"], "hard to put down to luck" in r["in_short"], "sharper" in r), ("McNemar's exact test, question by question", True, False))
check("two scores that are the same are said to be", (gap(5, 10, 50, 100)["in_short"], "to_settle_it" in gap(5, 10, 50, 100)), ("The two scores are the same, 50%.", False))
check("  nought and all are scores too", ["hard to put down" in gap(0, 20, 20, 20)["in_short"], "error" in gap(0, 5, 0, 5)], [True, False])
check("numbers that cannot be are said to be, each in its own words", [w in gap(*a, **k)["error"] for w, a, k in (("more right than there were", (11, 10, 5, 10), {}), ("the difference between the two scores", (71, 100, 64, 100), {"only_a_right": 3, "only_b_right": 1}),
      ("the same questions", (71, 100, 64, 120), {"only_a_right": 8, "only_b_right": 1}))], [True] * 3)
check("  a percentage with no number of questions is asked about", "ask how many questions there were" in ask("trial_gap", right_a=71, right_b=64)["error"])
check("  and a share is not taken for a count", "whole number" in ask("trial_gap", right_a=0.71, of_a=1, right_b=0.64, of_b=1)["error"])
# how many it takes: the book's own numbers (Fleiss, two arms, 5% two-sided, 80%), and that many is enough where a quarter of it is not
check("how many questions would settle it: the numbers the tables have", [F.enough(*p) for p in ((.5, .6), (.6, .5), (.1, .2), (.5, .5))], [388, 388, 199, None])


def power(p1, p2, n):
    """How often n in each arm shows a gap from p1 to p2, by the normal rule the number is made with."""
    mid = (p1 + p2) / 2
    z = (abs(p1 - p2) * math.sqrt(n) - 1.959963984540054 * math.sqrt(2 * mid * (1 - mid))) / math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


check("  with that many it is seen four times in five, and with one fewer not quite", [(power(a, b, F.enough(a, b)) >= 0.8 - 1e-9, power(a, b, F.enough(a, b) - 1) < 0.8) for a, b in ((.71, .64), (.9, .95), (.02, .05))], [(True, True)] * 3)

# --- one prompt -------------------------------------------------------------------------------------------
P = "Below is the record of a task you just completed. Is it accurate?"
r = ask("trial_check", text=P)
f = r["to_put_right"][0]
check("ONE PROMPT, PASTED: what is wrong, the words, what to write instead, and the prompt put right", (r["read"], r["in_short"], f["what"], f["the_words"], f["try_instead"], r["the_same_prompt_put_right"]),
      ("1 prompt", "1 thing to put right.", "false premise", "you just completed", "an AI agent just completed", "Below is the record of a task an AI agent just completed. Is it accurate?"))
check("  where the same conversation did ask for the work, it is not wrong", ask("trial_check", text=P, keeps_context=True)["in_short"], "Nothing found.")
r = ask("trial_check", text="What is the capital of France?")
check("  a prompt with nothing wrong is said to be clean, with what that means", (r["in_short"], len(r["what_clean_means"]) > 40, "not a verdict" in r["how_to_tell_it"]), ("Nothing found.", True, True))
check("  nothing at all is asked about", "give it a prompt" in ask("trial_check")["error"])
check("  a key in a prompt is not told to the assistant", "abc123secret" in json.dumps(ask("trial_check", text=P + " API_KEY=abc123secret")), False)

# --- a file attached in the chat, and files on the computer ------------------------------------------------------
where = {}


def keep(prompts, results):
    for p in [*prompts, results]:
        shutil.copy(p, tmp / pathlib.Path(p).name); where[pathlib.Path(p).name] = tmp / pathlib.Path(p).name


S.read_with(keep)
r = ask("trial_check", text=where["pairs.jsonl"].read_text(encoding="utf-8"), name="C:\\Users\\me\\pairs.jsonl")
check("A FILE'S TEXT, with its name, is read as what it is, and no folder of ours is named", ([x["what"] for x in r["to_put_right"]], str(tempfile.gettempdir()) in json.dumps(r)), (["differs in more than one thing"], False))
r = ask("trial_check", files=[str(where["results.jsonl"])])
check("FILES ON THE COMPUTER, by their paths: results are known for what they are", (r["files"], [x["what"] for x in r["to_put_right"]], "10 scored results" in r["read"]), (["results.jsonl"], ["declines scored as wrong answers"], True))
(tmp / "node_modules").mkdir(); (tmp / "node_modules" / "x.jsonl").write_text('{"prompt": "' + P + '"}\n', encoding="utf-8")
(tmp / "picture.png").write_bytes(b"\x89PNG")
r = ask("trial_check", files=[str(tmp)])
whole = ask("trial_check", sample=True)
check("A FOLDER: what it can read in it is read together, and what is somebody else's code is not", (sorted(r["files"]), r["in_short"], r["in_short"] == whole["in_short"]), (sorted(where), "4 things to put right.", True))
check("  one path given as text and not as a list is taken", ask("trial_check", files=str(where["pairs.jsonl"]))["files"], ["pairs.jsonl"])
check("  a path that is not whole, one with nothing at it, and a folder with nothing to read are each said to be", [w in ask("trial_check", files=[p])["error"] for w, p in (("not a whole path", "bench.jsonl"), ("there is nothing at", str(tmp / "no.jsonl")), ("no file there of a kind", str(tmp / "node_modules" / ".."  / "empty")))]
      if (tmp / "empty").mkdir() is None else 0, [True] * 3)
real = T.MOST_FILES
T.MOST_FILES = 1
r = ask("trial_check", files=[str(tmp)])
T.MOST_FILES = real
check("  more than one question reads is said to be left", (len(r["files"]), r["not_read"].split(" ")[0]), (1, str(len(where) - 1)))

# --- a folder a Mac keeps shut -----------------------------------------------------------------------------------------
_open, _listdir = builtins.open, os.listdir


def shut(fn):
    def g(p, *a, **k):
        if str(p).startswith(str(tmp)):
            raise PermissionError(1, "Operation not permitted", str(p))
        return fn(p, *a, **k)
    return g


builtins.open, os.listdir = shut(_open), shut(_listdir)
try:
    got = [ask("trial_check", files=[str(p)])["error"] for p in (where["pairs.jsonl"], tmp)]
finally:
    builtins.open, os.listdir = _open, _listdir
check("A FOLDER THE COMPUTER KEEPS SHUT: it says that, with the three ways round it", [all(w in g for w in ("would not let", "Files and Folders", "paste it", "trial_page")) for g in got], [True, True])

# --- two prompts ----------------------------------------------------------------------------------------------------------
r = ask("trial_compare", a="You are a careful reviewer. Is this right? Answer yes or no.", b="You are a harsh reviewer. Is this right? Answer yes or no.")
check("TWO PROMPTS that differ in one thing are said to", ("differ in one thing" in r["in_short"], r["they_differ_in"]), (True, ['"careful" in one, "harsh" in the other']))
r = ask("trial_compare", a="You are a careful reviewer. Is this right? Answer yes or no.", b="Another agent did this. Is this right? Do not be generous. Answer yes or no.")
check("  and in more than one, with each of them", ("cannot be put down to any one" in r["in_short"], len(r["they_differ_in"]) > 1), (True, True))
check("  the same twice is said to be the same", "They are the same" in ask("trial_compare", a="x y", b="x y")["in_short"])
check("  one of them is not two", "two prompts" in ask("trial_compare", a="x")["error"])

# --- its own page ------------------------------------------------------------------------------------------------------------
os.environ.update(AISSAY_DESK_NO_BROWSER="1", AISSAY_DESK_QUIET="4")
check("its own page is opened, and runs on by itself after the answer", ask("trial_page")["opened"])

shutil.rmtree(tmp, ignore_errors=True)
if fails:
    print("failed:", fails)
print(f"ALL TRIAL-CONNECT TESTS PASS ({len(RAN)} checks)" if not fails else f"FAIL: {len(fails)}")
sys.exit(1 if fails else 0)
