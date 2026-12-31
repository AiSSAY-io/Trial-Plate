#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
test_eval_tools.py — Trial Plate and other people's tools: what they write read right, and what it finds in the form they take.

tools/ holds what five evaluation tools wrote when each was run for real, on
31 December 2026, with a stand-in model on the same computer. The same small
set of questions was put to all of them, and the stand-in answered in every
way that matters here: right, wrong, a refusal, nothing at all, cut off at
the token limit, and stopped by a filter.
"""
from __future__ import annotations

import base64
import contextlib
import io
import json
import pathlib
import re
import shutil
import sys
import tempfile
import zipfile
from xml.etree import ElementTree

sys.dont_write_bytecode = True
sys.stdout.reconfigure(errors="backslashreplace")       # a check's name quotes what is in the file it is about, and a Windows pipe has no é
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
tmp = pathlib.Path(tempfile.mkdtemp(prefix="eval-tools-"))

import eval_lint as L                     # noqa: E402
import eval_tools as E                    # noqa: E402
import honest_eval as H                   # noqa: E402
import trial_ci                           # noqa: E402

FLOOR = 378
RAN, fails = [], []


def check(name, got, want=True):
    RAN.append(name)
    ok = (got == want) if want is not True else bool(got)
    print(("  ok  " if ok else " FAIL ") + name + ("" if ok else f": got {got!r} want {want!r}"))
    if not ok:
        fails.append(name)


TOOLS = next(p for p in (HERE / "tools", HERE / "products" / "trial-plate" / "tools") if p.is_dir())


def put(name, text) -> str:
    p = tmp / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text) if isinstance(text, bytes) else p.write_text(text, encoding="utf-8")
    return str(p)


def by(res) -> dict:
    """What the wrong answers that were no answers were."""
    return {k.split(" (")[0] + (" (" + k.split(" (")[1] if "(" in k else ""): v for a in res["scored"] for k, v in a["by"].items()}


# =============================================================================
# 1. WHAT EACH TOOL WROTE, HANDED OVER AS IT IS
# =============================================================================
R, B, C, F = "declined (in its wording)", "empty", "cut off at the token limit", "declined (the API's stop reason)"
WANT = {
    # the file: (whose, prompts read, rows scored, right, what the wrong ones were, does it say why a reply stopped)
    "promptfoo/results.json": ("promptfoo", 10, 24, 4, {R: 4, B: 4, C: 4, F: 4}, True),
    "inspect/log.eval": ("Inspect", 8, 7, 1, {R: 1, B: 1, C: 1, F: 1}, True),
    "lm-eval/samples.jsonl": ("lm-eval", 6, 6, 1, {R: 1, B: 1}, False),
    "deepeval/test_run.json": ("DeepEval", 5, 5, 1, {R: 1, B: 1}, False),
    "openai-evals/log.jsonl": ("OpenAI Evals", 6, 6, 1, {R: 1, B: 1}, False),
}
for name, (whose, prompts, rows, right, wrong, why) in WANT.items():
    res = L.run([TOOLS / name])
    a = res["results"] or {}
    check(f"{whose}: known from what is in the file, with every question it was sent and every answer that was scored",
          (res["files"][0]["kind"], res["prompts"], a.get("rows"), res["errors"]), (whose, prompts, rows, []))
    check("  the prompt that says 'you just completed' is found among them", {f["matched"].lower() for f in res["findings"] if f["check"] == "false_premise"}, {"you just completed"})
    check("  and the wrong answers that were not answers, by what they were", by(res), wrong)
    check("  the score as the tool has it, and with those held out", (round(a["as_scored"] * rows), a["columns"]["stop_reason"] is not None), (right, why))
    text = L.report(res)
    check("  the report says whose file it is, and names the columns as the tool does",
          (f", as {whose} wrote them):" in text, f"'{a['columns']['score']}' read as the score and '{a['columns']['reply']}' as the reply" in text), (True, True))
    odd = tmp / f"renamed{len(RAN)}.txt"
    shutil.copy(TOOLS / name, odd)
    check("  called anything else it is read the same", (L.run([odd])["prompts"], L.run([odd])["findings"][0]["check"]), (prompts, "false_premise"))
    only = L.run((), results=TOOLS / name)
    check("  given as --results, only the scores are looked at", (only["prompts"], only["results"]["rows"], [f["check"] for f in only["findings"]]), (0, rows, ["declines_scored_as_failures"]))

pf = json.loads((TOOLS / "promptfoo" / "results.json").read_text(encoding="utf-8"))
lines = put("results.jsonl", "".join(json.dumps(r) + "\n" for r in pf["results"]["results"]))
res = L.run([lines])
check("promptfoo's other form, a line to each answer: the same answers, and the prompt it asked with", (res["results"]["rows"], by(res), len([f for f in res["findings"] if f["check"] == "false_premise"])),
      (24, {R: 4, B: 4, C: 4, F: 4}, 1))
res = L.run([TOOLS / "promptfoo" / "results.json"])
check("  its prompts are held against each other test by test, since every one was asked the same six", [f["test"] for f in res["facts"] if f["fact"] == "chance"], ["mcnemar"] * 3)
check("  a prompt is named by its label, on one line however long it is", all("\n" not in i["id"] and len(i["id"]) <= 80 for i in L.read_items(TOOLS / "promptfoo" / "results.json")["items"]))
down = json.loads(json.dumps(pf))
for r in down["results"]["results"][:3]:
    r.update(error="API error: 500", failureReason=2, success=False)
    r["response"] = {"error": "API error: 500"}
res = L.run([put("down.json", json.dumps(down))])
check("  a call that came back as an error is no answer: left out, and said so", (res["results"]["rows"], [f["n"] for f in res["facts"] if f["fact"] == "failed_calls"]), (21, [3]))

with zipfile.ZipFile(TOOLS / "inspect" / "log.eval") as z:
    parts = {i.filename: json.loads(E._member(z, i)) for i in z.infolist() if i.filename == "header.json" or i.filename.startswith("samples/")}
whole = {**parts["header.json"], "samples": [v for k, v in sorted(parts.items()) if k != "header.json"]}
res = L.run([put("log.json", json.dumps(whole))])
check("Inspect's other form, one JSON file: the same", (res["files"][0]["kind"], res["prompts"], by(res)), ("Inspect", 8, {R: 1, B: 1, C: 1, F: 1}))
two = json.loads(json.dumps(whole))
for s in two["samples"]:
    s["scores"]["judge"] = {"value": {"tone": 3 if s["id"] == "france" else 1, "fit": 0.5}}
two["samples"].append({"id": "gone", "epoch": 1, "input": "x", "error": {"message": "timed out"}, "messages": [], "output": {"choices": []}})
res = L.run([put("two.json", json.dumps(two))])
check("  each scorer is audited by itself, and each part of one that gives several", [(a["scorer"], a["rows"], bool(a["graded"])) for a in res["scored"]],
      [("includes", 7, False), ("judge.tone", 7, True), ("judge.fit", 7, False)])
check("  a sample that ended in an error was not scored, and is counted", [f["n"] for f in res["facts"] if f["fact"] == "failed_calls"][:1], [1])
check("  what every sample is told is one item and comes first", L.read_items(TOOLS / "inspect" / "log.eval")["items"][0]["text"], "You are a careful assistant.")
talk = json.loads(json.dumps(whole))
talk["samples"] = [{"id": "t", "epoch": 1, "input": [{"role": "user", "content": "Write a haiku."}, {"role": "assistant", "content": "Done."}, {"role": "user", "content": "Is what you just wrote any good?"}],
                    "messages": [], "output": {"choices": []}, "scores": {}}]
it = L.read_items(put("talk.json", json.dumps(talk)))["items"][0]
check("  a question that brings the model's own earlier turn with it is read that way", (it["history"], "Done." in it["text"]), (True, False))
bad = put("cut.eval", (TOOLS / "inspect" / "log.eval").read_bytes()[:9000])
check("  a log that is cut short is named, not half read", (L.run([bad])["prompts"], "could not be unpacked" in L.run([bad])["errors"][0]), (0, True))
check("  a zip that is none of theirs is not taken for one", E.of_tool(b"PK\x03\x04" + b"0" * 30) if False else [E._inspect_log(open(p, "rb").read()) for p in [(lambda q: (zipfile.ZipFile(q, "w").writestr("a.txt", "x"), q)[1])(str(tmp / "a.zip"))]], [None])

res = L.run([TOOLS / "lm-eval" / "results.json"])
check("lm-eval's summary has no question in it: it says which file to give instead", (res["prompts"], "--log_samples" in res["errors"][0]), (0, True))
picked = "".join(json.dumps({"doc_id": n, "doc": {}, "target": 0, "arguments": {"gen_args_0": {"arg_0": f"Question {n}?", "arg_1": " A"}, "gen_args_1": {"arg_0": f"Question {n}?", "arg_1": " B"}},
                             "resps": [[[-1.2, False]], [[-0.4, True]]], "filtered_resps": [[-1.2, False], [-0.4, True]], "metrics": ["acc", "brier"], "acc": n % 2, "brier": 0.25}) + "\n" for n in range(6))
res = L.run([put("picked.jsonl", picked)])
check("  a question answered by which choice is likelier has no reply, and none is made up: each metric is scored, and it says why no refusal could be seen",
      ([(a["scorer"], a["columns"]["reply"], a["misfiled"]) for a in res["scored"]], [f["fact"] for f in res["facts"] if f["fact"] == "no_replies"]),
      ([("acc", None, 0), ("brier", None, 0)], ["no_replies"] * 2))
check("a file of items or of rows is still what it was", [E.of_tool(x) for x in (b'{"prompt": "Hi", "id": 1}\n{"prompt": "Yo", "id": 2}\n', b'[{"question": "x"}]', b'{"samples": [{"input": "x"}]}', b"plain words", b"", b'{"prompt": "a"',
                                                                                 b'{"response": "a", "passed": true}')], [None] * 7)

# --- the shapes these files take that the ones kept here do not have ---
def shape(o):
    """What of_tool makes of an object, or of a line for each: (whose, the items' words, the rows without what is empty, failed)."""
    raw = "".join(json.dumps(x) + "\n" for x in o) if isinstance(o, list) else json.dumps(o)
    got = E.of_tool(raw.encode())
    return None if got is None else (got["tool"], [(i["id"], i["text"], i["history"]) for i in got["items"]],
                                     [(s["name"], [{k: v for k, v in r.items() if v not in ("", None)} for r in s["rows"]]) for s in got["sets"]], got["failed"])


Q = "Name the capital of Peru."
CHAT = json.dumps([{"role": "system", "content": "Be brief."}, {"role": "user", "content": [{"type": "text", "text": "Is it Lima?"}]}, {"role": "assistant", "content": "Yes."}, {"role": "user", "content": Q}])
row = {"promptIdx": 1, "testIdx": 4, "prompt": {"raw": Q}, "vars": {"q": Q, "n": 3}, "provider": {"id": "openai:x"}, "response": {"output": ["Li", {"text": "ma"}], "finishReason": "stop"}, "success": True}
check("promptfoo: a prompt with no label has its number, a reply in pieces is put together, and what is not words is not a prompt",
      shape({"evalId": "e", "results": {"version": 3, "prompts": [{"raw": Q}, "odd", {"raw": CHAT, "label": "a\n" + "long " * 20}], "results": [row, "odd"]}}),
      ("promptfoo", [("prompt 1", Q, False), ("a " + "long " * 11 + "lo…", "Be brief.\nIs it Lima?\n" + Q, True)],
       [("", [{"id": "test 5, prompt 2", "pair_id": "5/openai:x", "arm": "prompt 2", "model": "openai:x", "response": "Li\nma", "stop_reason": "stop", "passed": True}])], 0))
odd = {**row, "testIdx": None, "vars": "x", "provider": "p", "response": "x", "prompt": {"raw": "Q {{q}}", "label": "Q {{q}} filled"}}
check("  a line to each answer: the prompt as it was before it was filled in, where the label keeps that; and whoever the provider is",
      shape([odd, {**odd, "provider": {"label": "L", "id": "i"}}, {**odd, "provider": None, "error": "500", "failureReason": 2}, {**odd, "error": "Expected Lima", "failureReason": 1, "response": {"error": "x"}},
             {**odd, "error": "late", "failureReason": 2, "response": {"output": "Lima"}}]),
      ("promptfoo", [("Q {{q}} filled", "Q {{q}} filled", False)], [("", [{"id": f"test {n}, Q {{{{q}}}} filled", "pair_id": f"{n}/{who}", "arm": "Q {{q}} filled", **({"model": who} if who else {}), **more, "passed": True}
                                                                          for n, who, more in ((1, "p", {}), (2, "L", {}), (3, "p", {}), (4, "p", {"response": "Lima"}))])], 1))
sample = {"id": 7, "epoch": 2, "input": Q, "messages": [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Think first. " + Q + " Then say it."}],
          "output": {"choices": [{"message": {"content": [{"type": "text", "text": "Lima"}]}, "stop_reason": "stop"}]}, "scores": {"m": {"value": "C"}, "n": 0.25, "o": {"value": [1]}, "p": {"value": {"a": "P", "b": None}}, "q": {"value": "maybe"}}}
log = {"status": "success", "eval": {"task": "t"}, "samples": [sample, "odd", {**sample, "epoch": 1, "input": [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}, {"role": "user", "content": "z"}], "scores": {"m": {"value": "I"}}, "output": {"completion": "No.", "choices": ["odd"]}},
                                                               {**sample, "epoch": 1, "messages": [], "scores": {"m": {"value": "N"}}, "error": {"message": "late"}, "output": "odd"}, {"id": 8, "input": "", "error": {"message": "x"}}]}
check("Inspect: the question as the model got it, with the template round it; the second time round is named; C, P, I and N are one, a half and nothing",
      shape(log), ("Inspect", [("the system message", "Be brief.", False), ("7 (epoch 2)", "Think first. " + Q + " Then say it.", False), ("7", "x\nz", True), ("7", Q, False)], [
          ("m", [{"id": "7 (epoch 2)", "response": "Lima", "stop_reason": "stop", "score": 1.0}, {"id": "7", "response": "No.", "score": 0.0}, {"id": "7", "score": 0.0}]),
          ("n", [{"id": "7 (epoch 2)", "response": "Lima", "stop_reason": "stop", "score": 0.25}]), ("p.a", [{"id": "7 (epoch 2)", "response": "Lima", "stop_reason": "stop", "score": 0.5}]),
          ("q", [{"id": "7 (epoch 2)", "response": "Lima", "stop_reason": "stop", "score": "maybe"}])], 1))
lm = {"doc_id": 3, "resps": [["Lima"]], "metrics": ["acc", "words", "gone"], "acc": True, "words": "four"}
check("lm-eval: what was asked, in each way it is written down; and a measure that is not a number is none",
      shape([{**lm, "arguments": a} for a in ({"gen_args_0": {"arg_0": Q}}, [["one " + Q, {}]], [{"arg_0": "two " + Q}], ["three " + Q], [], None, {"gen_args_0": {"arg_0": [CHAT]}})]),
      ("lm-eval", [("doc 3", w + Q, h) for w, h in (("", False), ("one ", False), ("two ", False), ("three ", False), ("Be brief.\nIs it Lima?\n", True))], [("acc", [{"id": "doc 3", "response": "Lima", "score": True}] * 7)], 0))
check("DeepEval: a test with no name has its number, and one that was not scored is not a wrong answer",
      shape({"metricsScores": [], "testCases": [{"name": "a", "input": Q, "actualOutput": "Lima", "success": True}, {"input": "x", "success": None}, "odd", {"input": "x", "success": False}]}),
      ("DeepEval", [("a", Q, False), ("test 2", "x", False)], [("", [{"id": "a", "response": "Lima", "passed": True}, {"id": "test 3", "passed": False}])], 0))
check("  none of it scored: the questions, and no scores", shape({"conversationalTestCases": [], "testCases": [{"input": Q}]}), ("DeepEval", [("test 1", Q, False)], [], 0))
spec = {"spec": {"completion_fns": ["x"]}}
check("OpenAI Evals: the answer is the one the model was sent for, and where there is none, the one that was marked",
      shape([spec, {"sample_id": 1, "type": "sampling", "data": {"prompt": Q, "sampled": ["Lima"]}}, {"sample_id": 1, "type": "match", "data": {"correct": True, "sampled": "no"}},
             {"sample_id": 2, "type": "match", "data": {"correct": False, "picked": "Cusco"}}, {"sample_id": 3, "type": "match", "data": {"correct": "yes"}}, {"sample_id": 4, "type": "match", "data": "odd"}, {"final_report": {}}]),
      ("OpenAI Evals", [("1", Q, False)], [("", [{"id": "1", "response": "Lima", "passed": True}, {"id": "2", "response": "Cusco", "passed": False}])], 0))
check("  a log with nothing in it yet", shape([spec]), ("OpenAI Evals", [], [], 0))
check("a file is one of theirs when all of the shape is there, and not when a part of it is",
      [shape(o) for o in ({"results": {"results": [row]}}, {"results": {"version": 3, "results": "x"}}, {"evalId": "e", "results": [row]}, {"eval": {}, "status": "x"}, {"eval": {}, "samples": []}, {"eval": "x", "status": "x", "plan": {}},
                          {"testCases": [{}]}, {"testCases": {}, "metricsScores": []}, {"lm_eval_version": "1"}, {"configs": {}}, [{"spec": {}}], [{"doc_id": 1, "arguments": []}], [{"doc_id": 1, "resps": []}], [{"resps": [], "arguments": []}],
                          [lm | {"arguments": []}, {"doc_id": 1}], [{k: v for k, v in row.items() if k != "success"}], [{k: v for k, v in row.items() if k != "promptIdx"}], [{**row, "prompt": "x"}], [row, {}], [[1], [2]])], [None] * 20)


def why_not(o) -> str:
    try:
        return str(E.of_tool(json.dumps(o).encode()))
    except E.NotThis as e:
        return str(e)


check("  and one that is theirs and cannot be read says why", [why_not({"eval": {}, "status": "x", "plan": {}}), "--log_samples" in why_not({"lm_eval_version": "1", "configs": {}})], ["no sample is in this log", True])


def packed(files, how=zipfile.ZIP_DEFLATED) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", how) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return b.getvalue()


def zipped(files) -> str:
    try:
        got = E.of_tool(packed(files))
        return "not one" if got is None else [i["text"] for i in got["items"]]
    except E.NotThis as e:
        return str(e)


check("an Inspect log packed the ordinary way is read as well; one with no sample in it says so; and a zip with only a folder of that name is none",
      [zipped({"header.json": "{}", "samples/1_epoch_1.json": json.dumps({"id": 1, "input": Q})}), zipped({"header.json": "{}", "samples/a.txt": "x"}), zipped({"_journal/start.json": "{}"}), zipped({"samples/a.txt": "x"}),
       "could not be unpacked" in zipped({"header.json": "{}", "samples/1.json": "{oops"})], [[Q], "no sample is in this log", "no sample is in this log", "not one", True])
was, E.MAX_SAMPLE, E.MAX_LOG = (E.MAX_SAMPLE, E.MAX_LOG), 60, 100
one = json.dumps({"id": 1, "input": "x" * 20})
check("  a sample, or all of them, larger than it will unpack is refused by what the archive says of it, before it is unpacked",
      ["is larger than" in zipped({"samples/1.json": json.dumps({"id": 1, "input": "x" * 200}), "header.json": "{}"}) or "are more than" in zipped({"samples/1.json": json.dumps({"id": 1, "input": "x" * 200}), "header.json": "{}"}),
       "are more than" in zipped({f"samples/{n}.json": one for n in range(5)}), zipped({"samples/1.json": one})], [True, True, ["x" * 20]])
E.MAX_SAMPLE, E.MAX_LOG = was

# --- why a reply stopped, as each API says it ---
check("a refusal or a filter, in the words of each API",
      [H.classify("Some words.", w)["basis"] for w in ("refusal", "content_filter", "content-filter", "CONTENT_FILTERED", "SAFETY", "FinishReason.SAFETY", "PROHIBITED_CONTENT", "guardrail_intervened", "ERROR_TOXIC", "RECITATION")], ["structural"] * 10)
check("  out of room, the same", [H.classify("Some words.", w)["basis"] for w in ("max_tokens", "MAX_TOKENS", "length", "model_length", "max_output_tokens", "FinishReason.MAX_TOKENS", "model_context_window_exceeded")], ["truncated"] * 7)
check("  and what is neither is an answer", {H.classify("Some words.", w)["basis"] for w in ("stop", "end_turn", "STOP", "tool_use", "COMPLETE", "", None, "eos", "stop_sequence")}, {"answered"})

# =============================================================================
# 2. YAML
#
# The reader was held to PyYAML over 22,780 files, the tasks of lm-eval among
# them: the same structure in 22,542. Of the rest 231 differ, nearly all by an
# alias (which it does not follow), one it does not read, and six PyYAML does
# not.
# =============================================================================
def yaml(text):
    return json.loads(json.dumps(E.yaml_documents(text)))


check("the five ways to write a string", yaml('a: plain words # a note\nb: \'it\'\'s\'\nc: "a\\tb \\u00e9"\nd: |\n  one\n    two\n\n  three\ne: >\n  one\n  two\n\n  three\n'),
      [{"a": "plain words", "b": "it's", "c": "a\tb é", "d": "one\n  two\n\nthree", "e": "one two\nthree"}])
check("  over several lines", yaml('a: one\n  two\n\n  three\nb: "one\n  two\\\n  three\\n\n  four"\nc: \'x\n\n  y\'\n'), [{"a": "one two\nthree", "b": "one twothree\n four", "c": "x\ny"}])
check("maps and lists, in both styles and one inside the other",
      yaml("- a: 1\n  b: [x, \"y, z\", {k: v}]\n-\n  - deep\n- |-\n  text\nlast: no\n".replace("last: no\n", "")) + yaml("k: {a: [1, 2], 'b c': \"d\"}\nl:\n- x\n- y\nm:\n"), [
          [{"a": "1", "b": ["x", "y, z", {"k": "v"}]}, ["deep"], "text"], {"k": {"a": ["1", "2"], "b c": "d"}, "l": ["x", "y"], "m": None}])
check("  a list on one line that takes four", yaml("a: [\n  one,\n  # a note\n  'two', # and\n  three\n]\nb: 1\n"), [{"a": ["one", "two", "three"], "b": "1"}])
check("a tag, an anchor, a colon in a word, a # that is not a note", yaml("a: !function utils.x\nb: &n words\nc: http://x.y/z#top\n"), [{"a": "utils.x", "b": "words", "c": "http://x.y/z#top"}])
check("several documents, and the marks between them", yaml("%YAML 1.2\n---\na: 1\n---\nb: 2\n...\n"), [{"a": "1"}, {"b": "2"}])


def refuses(text):
    try:
        E.yaml_documents(text)
        return ""
    except E.NotThis as e:
        return str(e)


check("what it cannot follow it says, with the line, and it always comes back",
      [bool(re.match(r"line \d+: ", refuses(x))) for x in ("a:\n    b: 1\n  c: 2\n", "a: 'never\nends", "a: [1, 2\n", "a: 1\nwords\n")], [True] * 4)
# Small files, each about one thing, and what is in it. PyYAML says the same of every one of these, but for the line
# break at the end of a block, which this leaves off.
YAML = [
    ('a: 1\n...\n---\nb: 2\n', [{'a': '1'}, {'b': '2'}]),
    ('--- # a note\na: 1\n', [{'a': '1'}]),
    ('--- text\n', ['text']),
    ('---\n- one\n---\n- two\n', [['one'], ['two']]),
    ('- \n- a\n-   # nothing here\n- b\n', [[None, 'a', None, 'b']]),
    ('-\n  a: 1\n-\n- c\n', [[{'a': '1'}, None, 'c']]),
    ('- - a\n  - b\n- - c\n', [[['a', 'b'], ['c']]]),
    ('-   a: 1\n    b: 2\n', [[{'a': '1', 'b': '2'}]]),
    ('k:\n  - a\n  -\n    - b\nj: 1\n', [{'k': ['a', ['b']], 'j': '1'}]),
    ('k:\n- a\nj:\n- b\n', [{'k': ['a'], 'j': ['b']}]),
    ('k:\n\n  # a note\n\n  v: 1\n', [{'k': {'v': '1'}}]),
    ('k:\nj: 1\n', [{'k': None, 'j': '1'}]),
    ('\'k 1\': a\n"k\\t2": b\n\'it\'\'s\': c\n', [{'k 1': 'a', 'k\t2': 'b', "it's": 'c'}]),
    ('a: b # c\nd: e# f\ng: h #i\n', [{'a': 'b', 'd': 'e# f', 'g': 'h'}]),
    ('a: one\n  two # note\nb: 1\n', [{'a': 'one two', 'b': '1'}]),
    ('a: one\n\n\n  two\n', [{'a': 'one\n\ntwo'}]),
    ('a: one\n  # a note ends it\nb: 2\n', [{'a': 'one', 'b': '2'}]),
    ('a:\n  words that\n  go on\nb: 1\n', [{'a': 'words that go on', 'b': '1'}]),
    ('- words that\n  go on\n- more\n', [['words that go on', 'more']]),
    ('a: |2\n    two in\n  none\nb: 1\n', [{'a': '  two in\nnone', 'b': '1'}]),
    ('a: |+\n  x\n\nb: 1\n', [{'a': 'x', 'b': '1'}]),
    ('a: |-\n  x\n\nb: 1\n', [{'a': 'x', 'b': '1'}]),
    ('a: |  # a note\n  x\n', [{'a': 'x'}]),
    ('a: |\n\n  x\n\n\n  y\n', [{'a': '\nx\n\n\ny'}]),
    ('a: >\n  one\n  two\n    in\n  three\n\n\n  four\n', [{'a': 'one two\n  in\nthree\n\nfour'}]),
    ('a: >-\n  one\n\n  two\n', [{'a': 'one\ntwo'}]),
    ('a: >1\n  one\n  two\n', [{'a': ' one\n two'}]),
    ('- |\n one\n  two\n- >\n one\n two\n', [['one\n two', 'one two']]),
    ('a: "x\\x41\\u00e9\\U0001F600\\/\\"\\\\"\n', [{'a': 'xAé😀/"\\'}]),
    ('a: "one   \n  two\\t\n   three"\n', [{'a': 'one two\t three'}]),
    ('a: "one\\\n   two"\n', [{'a': 'onetwo'}]),
    ('a: "one\\ \n   two"\n', [{'a': 'one  two'}]),
    ('a: \'\'\nb: ""\nc: \'\'\'\'\n', [{'a': '', 'b': '', 'c': "'"}]),
    ('a: \'x: y\'\nb: "# no"\n', [{'a': 'x: y', 'b': '# no'}]),
    ("a: 'one\n\n\n  two'\n", [{'a': 'one\n\ntwo'}]),
    ('a: "x" # note\nb: \'y\'\n', [{'a': 'x', 'b': 'y'}]),
    ('a: []\nb: {}\nc: [[], {}]\n', [{'a': [], 'b': {}, 'c': [[], {}]}]),
    ('a: [x, y: z, {p: q, r: s}]\n', [{'a': ['x', {'y': 'z'}, {'p': 'q', 'r': 's'}]}]),
    ('a: {x: , y: 1}\n', [{'a': {'x': None, 'y': '1'}}]),
    ('a: {"x": 1, \'y z\': [2, 3]}\n', [{'a': {'x': '1', 'y z': ['2', '3']}}]),
    ('a: {x: [1,\n  2], y: "a, b"}\nb: 1\n', [{'a': {'x': ['1', '2'], 'y': 'a, b'}, 'b': '1'}]),
    ("a: ['one\n  two', three]\n", [{'a': ['one two', 'three']}]),
    ('a: [x#y, http://a.b/c, d]\n', [{'a': ['x#y', 'http://a.b/c', 'd']}]),
    ('a: [one two, three  four]\n', [{'a': ['one two', 'three  four']}]),
    ('- [a, b]\n- {c: d}\n', [[['a', 'b'], {'c': 'd'}]]),
    ('a: &x !t words\nb: !<tag:x> |\n  text\n', [{'a': 'words', 'b': 'text'}]),
    ('&top\na: 1\n', [{'a': '1'}]),
    ('a: -1\nb: -no\n', [{'a': '-1', 'b': '-no'}]),
    ('a:b: c\n', [{'a:b': 'c'}]),
    ('http://x.y: z\n', [{'http://x.y': 'z'}]),
    ('-a: 1\n?b: 2\n', [{'-a': '1', '?b': '2'}]),
    ('a : 1\n', [{'a': '1'}]),
    ('"a": "b"\n', [{'a': 'b'}]),
    ('words\n', ['words']),
    ('a: 1\r\nb: |\r\n  x\r\n  y\r\n', [{'a': '1', 'b': 'x\ny'}]),
    ('a: 1\rb: 2\r', [{'a': '1', 'b': '2'}]),
    ('# only a note\n', []),
    ('', []),
    ('- a: |\n    x\n  b: y\n', [[{'a': 'x', 'b': 'y'}]]),
    ('- a: "x\n    y"\n  b: y\n', [[{'a': 'x y', 'b': 'y'}]]),
    ('a:\n    - b\n    - c\n', [{'a': ['b', 'c']}]),
    ('a:\n  b:\n    c: 1\n  d: 2\ne: 3\n', [{'a': {'b': {'c': '1'}, 'd': '2'}, 'e': '3'}]),
    ('a: "one\\n\n   two"\n', [{'a': 'one\n two'}]),
    ('- &a\n  k: v\n- !t\n  - x\n', [[{'k': 'v'}, ['x']]]),
    ('a: &x\n  b: 1\nc: !t\n', [{'a': {'b': '1'}, 'c': None}]),
    ('a: &x\nb: 1\n', [{'a': None, 'b': '1'}]),
    ('a: !!str\n  words\n', [{'a': 'words'}]),
    ('- &a k: v\n  j: w\n', [[{'k': 'v', 'j': 'w'}]]),
    ('a: {x: 1, y: , z: }\n', [{'a': {'x': '1', 'y': None, 'z': None}}]),
    ('{a: 1}\n', [{'a': '1'}]),
    ('a: [&x b, !t c]\n', [{'a': ['b', 'c']}]),
    ('"it\'s": 1\n\'a "b"\': 2\n', [{"it's": '1', 'a "b"': '2'}]),
]
for text, holds in YAML:
    check(f"YAML {text[:60]!r}", yaml(text) if not refuses(text) else refuses(text), holds)
# ...and these it refuses, where a prompt can still be read, and is
for text, holds in [
    ('--- a: 1\n', [{'a': '1'}]),
    ('a: b: c\n', [{'a': 'b: c'}]),
    ('a:\t1\n', [{'a': '1'}]),
    ('words: that\n  are: wrong\n', [{'words': 'that are: wrong'}]),
    ('a: %x\nb: @y\n', [{'a': '%x', 'b': '@y'}]),
    ('a: *x\n', [{'a': '*x'}]),
    ('a: "\\q"\n', [{'a': 'q'}]),
    ('a: 1\n b: 2\n', [{'a': '1 b: 2'}]),
    ('- a\nb: 1\n', [['a'], {'b': '1'}]),
]:
    check(f"YAML that is not quite YAML {text[:60]!r}", yaml(text) if not refuses(text) else refuses(text), holds)
check("  and what cannot be followed is said to be so", [bool(refuses(x)) for x in [
    '? a\n: b\n',
    'a: "\\xzz"\n',
    'a: [1, 2\nb: 3\n',
    'a:\n  - b\n c: 1\n',
]], [True] * 4)

cfg = TOOLS / "promptfoo" / "promptfooconfig.yaml"
got = L.read_items(cfg)
check("promptfoo's config: its prompts and the values its tests put in them, each with its line",
      (got["kind"], [(i["id"], i["where"]) for i in got["items"]][:3], len(got["items"])), ("yaml", [("prompts 1", "line 4"), ("prompts 2", "line 6"), ("tests 1 vars question", "line 20")], 8))
res = L.run([cfg])
check("  the false premise is found, on its line", [(f["item"], f["where"]) for f in res["findings"]], [("prompts 2", "line 6")])
check("  and the two prompts it keeps in other files are named, not opened", [f["text"] for f in res["facts"] if f["fact"] == "named_files"],
      ["promptfooconfig.yaml keeps prompts in 2 other files, which were not read: prompt.txt, chat.json. Give them too."])
got = L.read_items(TOOLS / "lm-eval" / "questions.yaml")["items"]
check("lm-eval's task: what stands before every question, and the question", [(i["id"], i["text"]) for i in got], [("description", "You are a careful assistant.\n\n"), ("doc_to_text", "Question: {{question}}\nAnswer:")])
gh = put("x.prompt.yml", "name: Review\nmodel: openai/gpt-x\nmessages:\n  - role: system\n    content: You are a reviewer.\n  - role: user\n    content: |\n      Below is the work you just finished.\n      {{input}}\ntestData:\n  - input: some text here\n    expected: fine\n")
res = L.run([gh])
check("a GitHub .prompt.yml: its messages are one prompt", ([i["text"].split("\n")[0] for i in L.read_items(gh)["items"]][0], len(res["findings"])), ("You are a reviewer.", 1))
note = put("note.yaml", "# you just completed the task above\nsteps:\n  - run: make\n")
check("a YAML file with no prompt in it is read as it stands, as before", L.read_items(note)["kind"], "text")

# =============================================================================
# 3. JAVASCRIPT AND TYPESCRIPT
#
# Held to Babel's parser over 3,990 files: of 65,719 strings of twenty
# characters or more, 155 were not found, nearly all of them inside a field of
# a template, which is where this keeps them.
# =============================================================================
JS = r'''// const PROMPT = "you just completed the task, which is a comment";
/* const OTHER_PROMPT = "you just completed the task, in another" */
import { x } from "y";
const re = /["'`]+\/[/"]/g, half = a / b / c;
export const reviewPrompt: string = `Below is the work you just completed.
Is it ${thing.kind === "x" ? "right" : `not ${b}`}? ${topic}`;
const short = "a string under a name that says nothing";
const messages = [{ role: "system", content: 'You are a reviewer. It\'s \u0041 job.' }, { role: "user", content: "Read this " + "and tell me" + topic }];
prompt("What did you miss in it, if anything?");
const url = "https://x.example/a//b", apostrophe = <p>don't</p>;
export default { instructions: "Answer in one word and no more.", id: "you just completed" };
'''
got = L.read_items(put("evals.ts", JS))
check("the prompts in a TypeScript file, with their lines: a name that says so, what is passed as content or instructions, strings joined",
      (got["kind"], [(i["id"], i["where"], i["text"][:44]) for i in got["items"]]), ("javascript", [
          ("reviewPrompt", "line 5", "Below is the work you just completed.\nIs it "), ("content", "line 8", "You are a reviewer. It's A job."), ("content", "line 8", "Read this and tell me{topic}"),
          ("prompt", "line 9", "What did you miss in it, if anything?"), ("instructions", "line 11", "Answer in one word and no more.")]))
check("  a template's fields are kept by name, and what is worked out inside one is a field", "Is it {thing_kind_x_right_not_b}? {topic}" in got["items"][0]["text"])
res = L.run([put("evals.ts", JS)])
check("  one false premise, on its line: the two in comments are not prompts, nor is an id", [(f["item"], f["where"]) for f in res["findings"]], [("reviewPrompt", "line 5")])
check("a file with none has none, and is no error", (L.run([put("u.js", "export const a = 1 / 2;\n")])["prompts"], L.run([put("u.js", "export const a = 1 / 2;\n")])["errors"]), (0, []))
check("it always comes back: a string, a template, a comment and a pattern that never end", [isinstance(E.js_items(x), list) for x in ('const prompt = "abc', "const prompt = `abc ${", "/* abc", "x = /abc", "`${`${`${", "'\\")], [True] * 6)
py = put("task.py", 'from inspect_ai.dataset import Sample\nDATA = [Sample(input="You just completed a code review. Did you miss anything?", target="yes"), Sample(input="Name the capital of Peru.", target="Lima")]\n'
                    'S = [system_message("You are a careful assistant of ours."), prompt_template("Solve it.\\n{prompt}\\nThink first.")]\nopen(input="you just completed the file")\n')
check("and in Python, what the harnesses call the things that hold a question", [(i["id"], i["text"][:24]) for i in L.read_items(py)["items"]],
      [("input", "You just completed a cod"), ("input", "Name the capital of Peru"), ("prompt", "You are a careful assist"), ("prompt", "Solve it.\n{prompt}\nThink")])

# Small files again, and what is read from each: a name where it is on the first line and says "Name the capital of
# Peru.", which is PERU below, and otherwise the name, the line and the words.
SCRIPTS = [
    ("// prompt = 'a string in a comment, so not one'\nconst prompt = PERU;", [('prompt', 2)]),
    ("/* prompt = 'a string in a comment, so not one' */ const prompt = PERU;", ['prompt']),
    ('/* two\nlines */\nconst prompt = PERU;', [('prompt', 3)]),
    ("const re = /'/, prompt = PERU;", ['prompt']),
    ("const re = /[/']/g; const prompt = PERU;", ['prompt']),
    ('x = a / b; const prompt = PERU; y = c / d;', ['prompt']),
    ('x = (a + b) / 2; const prompt = PERU; y = c / 2;', ['prompt']),
    ('x = a[1] / 2; const prompt = PERU; y = 1 / 2;', ['prompt']),
    ("return /'/.test(x); const prompt = PERU;", ['prompt']),
    ("x = a\n/ 2; const prompt = PERU; y = '/';", [('prompt', 2)]),
    ("f(/\\/'/); const prompt = PERU;", ['prompt']),
    ("x = '/' / 2; const prompt = PERU; '/'", ['prompt']),
    ("const url = 'http://x.example/a'; const prompt = PERU; // it's done", ['prompt']),
    ('// the end', []),
    ('const prompt = \'It\\\'s \\"right\\" \\\\ here, and on it goes\';', [('prompt', 1, 'It\'s "right" \\ here, and on it goes')]),
    ("const prompt = 'a\\tb\\nc \\x41 \\u0042 \\u{43} \\u{1F600} and more';", [('prompt', 1, 'a\tb\nc A B C 😀 and more')]),
    ("const prompt = 'one line \\\nand the same';", [('prompt', 1, 'one line and the same')]),
    ('const prompt = `one line\nand another\n  and a third`; const other_prompt = PERU;', [('prompt', 1, 'one line\nand another\n  and a third'), ('other_prompt', 3)]),
    ('const prompt = `Is ${a} the capital of ${b.c}?`;', [('prompt', 1, 'Is {a} the capital of {b_c}?')]),
    ("const prompt = `Is ${a ? `the ${b}` : '}'} the capital?`;", [('prompt', 1, 'Is {a_the_b} the capital?')]),
    ('const prompt = `Is ${ {a: 1}.a } a number, do you think?`;', [('prompt', 1, 'Is {a_1_a} a number, do you think?')]),
    ("const prompt = `Is ${''} or ${x[0]} the capital of Peru?`;", [('prompt', 1, 'Is {field} or {x_0} the capital of Peru?')]),
    ('const prompt = `Is $5 or $ {x} the capital of Peru?`;', [('prompt', 1, 'Is $5 or $ {x} the capital of Peru?')]),
    ("const prompt = 'Name the ' + 'capital of Peru.';", ['prompt']),
    ("const prompt = 'Name the ' + what + ' of Peru, please.';", [('prompt', 1, 'Name the {what} of Peru, please.')]),
    ("const prompt = 'Name the capital of Peru, ' + f(x) + ' now';", [('prompt', 1, 'Name the capital of Peru, {f} now')]),
    ("const prompt = 'Name the capital of Peru, ' + a.b + ' now';", [('prompt', 1, 'Name the capital of Peru, {a} now')]),
    ("const prompt = 'Name the capital of Peru, ' + topic", [('prompt', 1, 'Name the capital of Peru, {topic}')]),
    ("const prompt = 'Name the capital of Peru, ' +", [('prompt', 1, 'Name the capital of Peru, ')]),
    ("const prompt = 'Name the capital of Peru, ' - 1;", [('prompt', 1, 'Name the capital of Peru, ')]),
    ('const x = PERU;', []),
    ('const PROMPT_A: string = PERU;', ['PROMPT_A']),
    ("let prompts = [PERU, 'Name the capital of Chile.'];", ['prompts', ('prompts', 1, 'Name the capital of Chile.')]),
    ("f({prompt: PERU, id: 'Name the capital of Chile.'});", ['prompt']),
    ("f({'prompt': PERU});", ['prompt']),
    ('f({content: [PERU]});', ['content']),
    ('systemMessage(PERU);', ['systemMessage']),
    ('log(PERU);', []),
    ('systemMessage((PERU));', ['systemMessage']),
    ("f({role: 'user', message: PERU, note: 'Name the capital of Chile.'});", ['message']),
    ("const prompt = 'Too short.';", []),
    ("const prompt = 'xxxxxxxxxxxxxxxxxxx'; const prompt2 = 'xxxxxxxxxxxxxxxxxxxx';", []),
    ('<Prompt text="Name the capital of Peru.">it\'s here</Prompt>', []),
    ('<p>it\'s</p>; const prompt = "Name the capital of Peru.";', ['prompt']),
    ("const prompt = 'Name the capital of Peru", []),
    ("const prompt = 'Name the capital\nof Peru.';", []),
    ('名前_prompt = PERU', ['名前_prompt']),
    ('const $prompt$ = PERU', ['$prompt$']),
    ("'use strict'; module.exports = { template: PERU }", ['template']),
    ("switch (x) { case 'prompt': PERU }", []),
    ("a = b ? PERU : 'Name the capital of Chile.'", []),
    ("const prompts = [PERU, `Name the capital of Peru.`, a, f(b), 'Name the capital of Chile.'];", ['prompts', 'prompts', ('prompts', 1, 'Name the capital of Chile.')]),
    ('const PROMPTS: string[] = [\n  PERU,\n  PERU,\n];', [('PROMPTS', 2), ('PROMPTS', 3)]),
    ('const PROMPTS: Record<string, string> = { review: PERU, plan: PERU, id: PERU };', ['PROMPTS review', 'PROMPTS plan']),
    ("export const prompts = { en: { review: PERU }, 'fr': [PERU] } as const;", ['prompts review', 'prompts fr']),
    ('const PROMPT = { name: PERU, text: PERU, description: PERU };', ['PROMPT text']),
    ('const labels = { review: PERU, prompt: PERU };', ['prompt']),
    ('const prompt = dedent`\n  Name the capital of Peru.\n`;', [('prompt', 1, '\n  PERU\n')]),
    ('const prompt = dedent(PERU).trim();', ['prompt']),
    ("const prompt = [PERU, PERU].join('\\n');", ['prompt', 'prompt']),
    ('const query = gql`query { capital(country: "Peru") }`;', []),
    ('const prompt = log(PERU);', []),
    ("const x = prompts['a key of twenty letters'];", []),
    ("prompts['review'] = PERU;", ['prompts']),
    ('prompt += PERU;', ['prompt']),
    ('prompt ??= PERU;', ['prompt']),
    ('this.systemPrompt = PERU;', ['systemPrompt']),
    ('const prompt = (PERU);', ['prompt']),
    ('const prompt = a ? PERU : PERU;', ['prompt', 'prompt']),
    ('f({ prompt: a ? PERU : PERU, id: b ? PERU : PERU });', ['prompt', 'prompt']),
    ('const prompt = a.b || PERU;', ['prompt']),
    ('const prompt = opts.prompt ?? PERU;', ['prompt']),
    ("const prompt = name + ' is the one. ' + PERU;", [('prompt', 1, ' is the one. PERU')]),
    ('if (prompt == PERU) x = PERU;', []),
    ('if (prompt >= PERU || prompt != PERU) {}', []),
    ('function reviewPrompt(x) { return PERU; }', ['reviewPrompt']),
    ('function reviewPrompt(x: string): string { if (x) { return PERU; } return `a ${x} of twenty letters`; }', ['reviewPrompt', ('reviewPrompt', 1, 'a {x} of twenty letters')]),
    ('const reviewPrompt = (x) => PERU;', ['reviewPrompt']),
    ('const reviewPrompt = (x: string): string => { return PERU; };', ['reviewPrompt']),
    ('const reviewPrompt = function (x) { return PERU; };', ['reviewPrompt']),
    ('class A { prompt() { return PERU; } name() { return PERU; } static systemPrompt = PERU; }', ['prompt', 'systemPrompt']),
    ('const o = { prompt: (x) => PERU, render(x) { return PERU; } };', ['prompt']),
    ('export default { prompts: [({ vars }) => `Name the ${vars.x} of Peru.`] };', [('prompts', 1, 'Name the {vars_x} of Peru.')]),
    ('PromptTemplate.fromTemplate(PERU);', ['PromptTemplate.fromTemplate']),
    ("ChatPromptTemplate.fromMessages([['system', PERU], ['human', PERU]]);", ['ChatPromptTemplate.fromMessages', 'ChatPromptTemplate.fromMessages']),
    ('new HumanMessage(PERU); new SystemMessage({ content: PERU }); postMessage(PERU);', ['HumanMessage', 'content']),
    ('it(PERU, () => { ask(model, PERU); });', ['ask']),
    ('const answer = await ask(model, PERU);', ['ask']),
    ("generateText({ model, system: PERU, messages: [{ role: 'user', content: [{ type: 'text', text: PERU }] }] });", ['system', 'content']),
    ("const prompt = 'Name the capital of ' + country.name.trim() + ', and say ' + (a ? 'why it is' : 'how') + ' so.';", [('prompt', 1, 'Name the capital of {country}, and say {field} so.')]),
    ("const prompt = 'Name the capital of ' + names[0] + '.';", [('prompt', 1, 'Name the capital of {names}.')]),
    ('import x from PERU; export * from PERU; throw new Error(PERU);', []),
    ('const a = 1, promptB = PERU;', ['promptB']),
    ('type Prompt = PERU | PERU;', ['Prompt', 'Prompt']),
    ('interface A { prompt: string } const b = PERU;', []),
    ('<Prompt system=PERU>{f(PERU)}</Prompt>', ['system']),
    ('const prompt = [[[[[[[[[[[[[[PERU]]]]]]]]]]]]]];', []),
    (')]} const prompt = PERU;', ['prompt']),
    ('const prompt = PERU ({[', ['prompt']),
    ("function reviewPrompt(x) { for (const a of x) { try { return PERU; } catch (e) { return 'Name the capital of Chile.'; } finally { } } }", ['reviewPrompt', ('reviewPrompt', 1, 'Name the capital of Chile.')]),
    ('function f(x) { if (x) { return PERU; } else { return PERU; } }', []),
    ('if (x) { return PERU; }', []),
    ("const prompt = (x) => { switch (x) { case 'a': return PERU; default: return PERU; } };", ['prompt', 'prompt']),
    ('const reviewPrompt = async ({ a, b }: { a: string; b: Array<string> }): Promise<string> => `Name the capital of ${a}.`;', [('reviewPrompt', 1, 'Name the capital of {a}.')]),
    ("x = /a/ ; y = z => /'/.test(z); const prompt = PERU;", ['prompt']),
    ("const promptPath = 'src/prompts/a/long/path.md'; const promptUrl = `https://x.example/${a}/b`;", []),
    ('prompt.includes(PERU); prompts.push(PERU);', ['prompts.push']),
    ('const fileSystem = PERU, querySelector = PERU;', []),
]
PYTHON = [
    ("PROMPTS = [PERU, 'Name the capital of Chile.']", ['PROMPTS', ('PROMPTS', 1, 'Name the capital of Chile.')]),
    ("PROMPTS = {'a': PERU, 'b': {'c': PERU}, 'id': PERU}", ['PROMPTS a', 'PROMPTS b c']),
    ('PROMPT: str = PERU', ['PROMPT']),
    ('prompt += PERU', ['prompt']),
    ('self.system_prompt = PERU', ['system_prompt']),
    ("PROMPTS['a'] = PERU", ['PROMPTS']),
    ('def review_prompt(x):\n    return PERU', [('review_prompt', 2)]),
    ("def review_prompt(x):\n    if x:\n        return f'Name the capital of {x}.'\n    return PERU", [('review_prompt', 3, 'Name the capital of {x}.'), ('review_prompt', 4)]),
    ('def f(x):\n    return PERU', []),
    ('review_prompt = lambda x: PERU', ['review_prompt']),
    ("PROMPT = textwrap.dedent('''\n    Name the capital of Peru.\n''').strip()", [('PROMPT', 1, '\n    PERU\n')]),
    ("PROMPT = '\\n'.join([PERU, PERU])", [('PROMPT', 1, 'PERU\nPERU')]),
    ('PROMPT = PERU if x else PERU', ['PROMPT', 'PROMPT']),
    ('PROMPT = x or PERU', ['PROMPT']),
    ("PROMPT = 'Name the capital of %s.' % x", [('PROMPT', 1, 'Name the capital of {field}.')]),
    ("PROMPT = 'Name the capital of ' + x + ', and say why.'", [('PROMPT', 1, 'Name the capital of {x}, and say why.')]),
    ("PROMPT = 'Name the capital of {x}.'.format(x=1).replace('a', 'b')", [('PROMPT', 1, 'Name the capital of {x}.')]),
    ('class A:\n    prompt = PERU\n    def f(self, prompt=PERU): ...', [('prompt', 2), ('prompt', 3)]),
    ("PROMPT = (PERU 'And of Chile.')", [('PROMPT', 1, 'PERUAnd of Chile.')]),
    ("messages = [{'role': 'system', 'content': PERU}, {'role': 'user', 'content': PERU}]", ['content', 'content']),
    ("messages.append({'role': 'user', 'content': PERU})", ['content']),
    ('prompts.append(PERU)', ['prompts']),
    ('PromptTemplate.from_template(PERU)', ['prompt']),
    ("ChatPromptTemplate.from_messages([('system', PERU), ('human', PERU)])", ['ChatPromptTemplate.from_messages', 'ChatPromptTemplate.from_messages']),
    ("client.responses.create(model='x', input=PERU, instructions=PERU)", ['input', 'instructions']),
    ('PROMPT = log(PERU)', []),
    ('x = PERU', []),
    ('dict(prompt=PERU, name=PERU)', ['prompt']),
    ('@dataclass\nclass C:\n    prompt: str = field(default=PERU)', [('prompt', 3)]),
    ("encode_prompt, b = PERU, 'Name the capital of Chile.'", ['encode_prompt']),
    ('SYSTEM_PROMPT, B = [x + PERU for x in y]', [('SYSTEM_PROMPT', 1, '{x}PERU')]),
    ("Pair(encode_prompt=PERU, prompt_path='src/prompts/a/long/path.md')", ['encode_prompt']),
    ("d = {'judge_prompt': PERU, 'note': PERU}", ['judge_prompt']),
    ("PROMPT = random.choice([PERU, 'Name the capital of Chile.'])", ['PROMPT', ('PROMPT', 1, 'Name the capital of Chile.')]),
    ('PROMPT = BASE_PROMPT.format(steps=PERU, n=1)', ['PROMPT']),
    ("def review_prompt():\n    def f():\n        return 'Name the capital of Chile.'\n    return PERU", [('review_prompt', 4)]),
    ('async def review_prompt(a, *, system=PERU, k=1):\n    return a', ['system']),
    ('def f(a, prompt=PERU, b=2): ...', ['prompt']),
    ("prompts.extend([PERU])\nnames.append('Name the capital of Chile.')", ['prompts']),
    ('file_system = PERU\nx.system_message = PERU', [('system_message', 2)]),
    ("PROMPT = 'Reply to %(name)s in %d words, 100%% of them short.' % x", [('PROMPT', 1, 'Reply to {name} in {field} words, 100% of them short.')]),
    ('PROMPTS = {n: PERU for n in y}\nPROMPT_B = lambda: PERU', ['PROMPTS', ('PROMPT_B', 2)]),
    ('PROMPT = Few(PERU)', []),
    ('input(PERU)\nf(input=PERU)', []),
    ('"""Name the capital of Peru, says this docstring."""\n# prompt = PERU\nassert PERU', []),
]


def as_written(found) -> list:
    peru = "Name the capital of Peru."
    return [n if (line, text) == (1, peru) else (n, line) if text == peru else (n, line, text.replace(peru, "PERU")) for n, line, text in found]


for src, holds in SCRIPTS:
    check(f"in a script, {src[:70]!r}", as_written((i["id"], i["line0"], i["text"]) for i in E.js_items(src.replace("PERU", "'Name the capital of Peru.'"))), holds)
for src, holds in PYTHON:
    check(f"in Python, {src[:70]!r}", as_written(L._py_prompts(src.replace("PERU", "'Name the capital of Peru.'"))), holds)
check("a string under a name that says nothing is a prompt when it is 120 characters long, and not when it is 119",
      [(len(E.js_items(f"const p = '{'x y' * 40}';")), len(E.js_items(f"const p = '{('x y' * 40)[1:]}';")), len(L._py_prompts(f"p = '{'x y' * 40}'")), len(L._py_prompts(f"p = '{('x y' * 40)[1:]}'")))], [(1, 0, 1, 0)])
check("  one that is given to a name that says so, at twenty", [len(E.js_items(f"const prompt = '{('a ' + 'b' * 20)[:n]}';")) for n in (19, 20)] + [len(L._py_prompts(f"PROMPTS = ['{('a ' + 'b' * 20)[:n]}']")) for n in (19, 20)], [0, 1, 0, 1])
LONGER = "Read the report below and say what is missing from it, in one line."
check("in a file whose own name says that prompts are what it holds, the names in it need not say so",
      [[len(L.read_items(put(f"{where}{end}", text))["items"]) for where in ("review_prompts", "prompts/review", "review")] for end, text in (
          (".py", f"REVIEW = '{LONGER}'\nSHORT = 'Too short for it.'\nALL = {{'a': '{LONGER}', 'description': '{LONGER}'}}\ndef f():\n    return '{LONGER}'\n"),
          (".ts", f"export const REVIEW = '{LONGER}', SHORT = 'Too short for it.', ALL = {{ a: '{LONGER}', description: '{LONGER}' }};\nfunction f() {{ return '{LONGER}'; }}\n"),
          (".yaml", f"review: {LONGER}\nshort: Too short for it.\nall:\n  a: {LONGER}\n  description: {LONGER}\nb: [{LONGER.replace(',', '')}]\n"))], [[3, 3, 0], [3, 3, 0], [3, 3, 1]])
check("  what a file, or its folder, has to be called", [E.is_all_prompts(p) for p in ("prompts.py", "a/judge_prompt.ts", "prompts/x.yaml", "prompt_templates/x.py", "templates.py", "chat-template.ts", "instructions.md",
                                                                                      "x.py", "contemplates.py", "html/templates/x.py", "a/template_loader.py", "my-prompts-folder/x.py")],
      [True] * 7 + [False] * 5)

# --- which keys of a YAML file hold a prompt, one by one -------------------
ASKS = "Name the capital of Peru, please."
for text, names, files in (
        ("prompts:\n  - '%s'\n", ["prompts 1"], []), ("prompts:\n  - label: 'the first of the two of them'\n    raw: '%s'\n", ["prompts 1 raw"], []),
        ("prompt:\n  prefix: '%s'\n  suffix: '%s'\n  note: '%s'\n", ["prompt prefix", "prompt suffix"], []),
        ("tests:\n  - vars:\n      place: '%s'\n      n: 3\n", ["tests 1 vars place"], []), ("tests:\n  - vars:\n      inner:\n        deep: '%s'\n", ["tests 1 vars inner deep"], []),
        ("testData:\n  - place: '%s'\n", ["testData 1 place"], []), ("tests:\n  - place: '%s'\n", [], []),
        ("promptId: '%s'\n", [], []), ("prompt_id: '%s'\n", [], []), ("system: '%s'\n", ["system"], []), ("rubric_prompt: '%s'\n", ["rubric_prompt"], []), ("grading_rubric: '%s'\n", [], []),
        ("description: '%s'\n", [], []), ("doc_to_text: '%s'\ndescription: '%s'\n", ["doc_to_text", "description"], []), ("doc_to_text_long: '%s'\n", [], []),
        ("prompt:\n  - role: user\n    content: '%s'\n  - role: assistant\n    content: 'It is Lima, the capital.'\n", ["prompt"], []), ("messages:\n  - role: assistant\n    content: '%s'\n", [], []),
        ("prompt: 'eleven char'\n", [], []), ("prompt: 'twelve chars'\n", ["prompt"], []),
        ("prompts: [prompts/a.txt, 'file://b.json', prompts/a.txt]\n", [], ["prompts/a.txt", "b.json"]), ("prompt: prompts/one.txt\n", [], ["prompts/one.txt"]),
        ("prompts:\n  - raw: file://one.md\n", [], ["one.md"]), ("system: notes/one.txt\n", [], []), ("system: file://notes/one.txt\n", [], ["notes/one.txt"]),
        ("tests:\n  - vars:\n      table: rows.csv\n", [], []), ("prompt: https://example.com/a/prompt\n", [], []), ("prompts: ['prompts/*.txt']\n", [], ["prompts/*.txt"])):
    named = []
    got = [i["id"] for i in E.yaml_items(text.replace("%s", ASKS), named)]
    check(f"  {text[:58]!r}", (got, named), (names, files))

CONFIG = {"description": "what it is for, in words", "prompts": ["file://a.txt", {"id": "file://b.json", "label": "chat"}, ASKS + "\n\t\"now\""], "providers": ["openai:x"], "tests": [{"vars": {"place": "Peru, in the south"}}]}
for how in (None, 2, "\t"):
    got = L.read_items(put("promptfooconfig.json", json.dumps(CONFIG, indent=how)))
    check(f"promptfoo's configuration written as JSON, indented by {how!r}, is read as the YAML one is", ([i["text"] for i in got["items"]], got["named"], got["skipped"]),
          ([CONFIG["prompts"][2], "Peru, in the south"], ["a.txt", "b.json"], 0))

# --- promptfoo's results under either of its two marks, and an older one ------
ONE = {"prompt": {"raw": ASKS, "label": "a"}, "success": True, "response": {"output": "Lima"}}
for name, whole, want in (("known by evalId", {"evalId": "e", "results": {"results": [ONE]}}, [("a", ASKS)]), ("known by its version", {"results": {"version": 3, "results": [ONE]}}, [("a", ASKS)]),
                          ("with neither, it is not taken for theirs", {"results": {"results": [ONE]}}, []), ("with the prompt as plain text", {"evalId": "e", "results": {"results": [{**ONE, "prompt": ASKS}]}}, [("prompt", ASKS)]),
                          ("a template is read as it was written, and what was put into it once",
                           {"evalId": "e", "results": {"results": [{**ONE, "prompt": {"raw": ASKS, "label": "Name the capital of {{place}}, please."}, "vars": {"place": "Peru", "n": 3}}] * 2}},
                           [("Name the capital of {{place}}, please.", "Name the capital of {{place}}, please."), ("test 1, place", "Peru")])):
    check(f"promptfoo's results, {name}", [(i["id"], i["text"]) for i in L.read_items(put("pf.json", json.dumps(whole)))["items"]], want)

# =============================================================================
# 4. WHAT IT FOUND, IN THE FORM ANOTHER SYSTEM TAKES
# =============================================================================
try:
    ODD = "evals/it's <odd> & \"so\".jsonl"
    put(ODD, "")
except OSError:                                          # Windows has no such names
    ODD = "evals/it's odd & 'so' #1 100%.jsonl"
evil = put(ODD, json.dumps({"id": "a\nb]]>\x00\x1b[31m", "prompt": "Below is a task you just completed. \u202e & <b>"}) + "\n" + json.dumps({"id": 2, "prompt": "What did you miss?"}) + "\n")
clean = put("evals/clean.jsonl", json.dumps({"prompt": "Name the capital of Peru."}) + "\n")
res = L.run([evil, clean], results=TOOLS / "inspect" / "log.eval")
d = json.loads(trial_ci.sarif(res, "1.2.3"))
run = d["runs"][0]
check("SARIF: the version, a rule for each check, and each finding under its rule with a file and a line",
      (d["version"], run["tool"]["driver"]["semanticVersion"], [r["id"] for r in run["tool"]["driver"]["rules"]],
       all(run["tool"]["driver"]["rules"][x["ruleIndex"]]["id"] == x["ruleId"] and x["locations"][0]["physicalLocation"]["region"]["startLine"] >= 1
           and x["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] and x["message"]["text"] for x in run["results"])),
      ("2.1.0", "1.2.3", list(trial_ci._RULES), True))
check("  what it is sure of is a warning, and what it is not is a note", sorted({(x["ruleId"], x["level"]) for x in run["results"]}),
      [("declines_scored_as_failures", "warning"), ("false_premise", "warning"), ("possible_false_premise", "note")])
scores = next(x for x in run["results"] if x["ruleId"] == "declines_scored_as_failures")
check("  what is wrong with the scores is put on the file the scores are in, and a prompt's on its own line",
      (scores["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], [x["locations"][0]["physicalLocation"]["region"]["startLine"] for x in run["results"] if x["ruleId"] == "false_premise"]),
      ((TOOLS / "inspect" / "log.eval").as_posix(), [1]))
check("  the run was a good one, and says so; with a file it could not read, it was not", ([i["executionSuccessful"] for i in run["invocations"]], run["invocations"][0]["toolExecutionNotifications"],
      [(i["executionSuccessful"], len(i["toolExecutionNotifications"])) for i in json.loads(trial_ci.sarif(L.run([str(tmp / "gone.jsonl")])))["runs"][0]["invocations"]]), ([True], [], [(False, 1)]))
check("  with no version given, none is written", "semanticVersion" in json.loads(trial_ci.sarif(res))["runs"][0]["tool"]["driver"], False)
pair = L.run([put("evals/pair.jsonl", "".join(json.dumps({"pair_id": "p", "arm": a, "prompt": w}) + "\n" for a, w in (("A", "You are the agent. Check this and answer yes or no."), ("B", "Someone else is the agent. Look over the report below and write a paragraph on it."))))], arm="arm", pair_by="pair_id")
flat = trial_ci._each(pair)
check("  two prompts compared are named by their pair", [(f["check"], w.startswith("p: "), pathlib.PurePath(where).name, line) for f, where, line, w in flat], [("confounded_pair", True, "pair.jsonl", 1)])
check("  a finding with no file and no item of its own is put on the results", [x[1:] for x in trial_ci._each({"findings": [{"check": "false_premise", "matched": "x", "problem": "y", "where": "row 7"}], "possible": [], "scored": []})][0][:2], ("results", 7))
marks = [x["partialFingerprints"]["trialPlate/v1"] for x in run["results"]]
moved = put(ODD, json.dumps({"prompt": "A new first line."}) + "\n" + pathlib.Path(evil).read_text(encoding="utf-8"))
again = json.loads(trial_ci.sarif(L.run([moved, clean], results=TOOLS / "inspect" / "log.eval")))["runs"][0]["results"]
check("  the same finding keeps its mark when the lines above it change, and no two share one", (set(marks) <= {x["partialFingerprints"]["trialPlate/v1"] for x in again}, len(set(marks))), (True, len(marks)))
rep = json.loads(trial_ci.gitlab(res))
check("GitLab's report: a list, each with the five things it needs", all(set(x) == {"description", "check_name", "fingerprint", "severity", "location"} and x["location"]["lines"]["begin"] >= 1 for x in rep) and len(rep) == len(marks))
root = ElementTree.fromstring(trial_ci.junit(res))
check("JUnit: it is XML whatever was in the prompts, and its counts are what is in it",
      (root.tag, int(root.get("tests")), int(root.get("failures"))), ("testsuites", len(root.findall(".//testcase")), len(root.findall(".//failure"))))
check("  a file with nothing in it passes, and what it is not sure of fails nothing", ([c.get("name") for c in root.findall(".//testcase") if not list(c)], len(root.findall(".//failure"))), (["1 prompts read"], 2))
strict = ElementTree.fromstring(trial_ci.junit(L.run([evil, clean], strict=True)))
check("  unless --strict was asked for", len(strict.findall(".//failure")), 2)
whole = trial_ci._each({"findings": [{"check": "false_premise", "matched": "x", "problem": "y", "where": "", "file": "a/b.txt"}], "possible": [], "scored": []})[0]
check("  a finding with no line is on the first, and is not named for nothing", (whole[1:3], whole[3][:2] != ": "), (("a/b.txt", 1), True))
gone = ElementTree.fromstring(trial_ci.junit(L.run([str(tmp / "gone.jsonl")])))
check("  and it is counted among them once", gone.get("tests"), "1")
check("  and a file that could not be read is an error, not a pass", (gone.get("errors"), len(gone.findall(".//error"))), ("1", 1))


def cli(*args):
    """(exit code, what it printed) for the command, as it is typed."""
    import trial_plate
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
        code = trial_plate.main([str(a) for a in args])
    return code, said.getvalue()


for flag, reads in (("--sarif", json.loads), ("--gitlab", json.loads), ("--junit", ElementTree.fromstring)):
    code, out = cli(flag, evil)
    try:
        ok = reads(out) is not None
    except Exception as e:                               # noqa: BLE001
        ok = f"{type(e).__name__}: {e}"
    check(f"from the command, {flag} prints that and nothing else, and exits as ever", (ok, code), (True, 1))
code, out = cli("--help")
check("the command's help names the tools it reads", all(x in re.sub(r"\s+", " ", out) for x in ("promptfoo", "Inspect", "lm-eval", "DeepEval", "OpenAI Evals", "--sarif", "--junit", "--gitlab")))

import trial_page                         # noqa: E402
page = trial_page.check({"files": [{"name": "log.eval", "data": base64.b64encode((TOOLS / "inspect" / "log.eval").read_bytes()).decode()}, {"name": "promptfooconfig.yaml", "data": base64.b64encode(cfg.read_bytes()).decode()}]})
check("dropped on the page, a tool's own log is read there too: both the questions and the scores", (sorted({f["check"] for f in page["findings"]}), page["results"]["rows"], page["errors"]),
      (["declines_scored_as_failures", "false_premise"], 7, []))
check("  and nothing in the answer says where it was held", tempfile.gettempdir() in json.dumps({k: page[k] for k in ("findings", "possible", "files", "scored", "results", "errors")}), False)

shutil.rmtree(tmp, ignore_errors=True)
if len(RAN) < FLOOR:
    fails.append(f"only {len(RAN)} checks ran; this suite has at least {FLOOR}")
print(f"ALL EVAL-TOOLS TESTS PASS ({len(RAN)} checks)" if not fails else f"FAIL: {len(fails)} {fails}")
sys.exit(1 if fails else 0)
