#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
# honest_eval.py, the reader this file runs, is under the MIT licence printed
# at its own top, and stays under it wherever this file goes.
"""
eval_lint.py — the checker: an evaluation read before it is run, and its scores read after.

trial_plate.py runs this under the product's name, and is the command to use.

    python3 eval_lint.py bench.jsonl                    # the prompts
    python3 eval_lint.py prompts.py tasks.csv           # several files, of any of the kinds below
    python3 eval_lint.py --compare self.txt other.txt   # two prompts meant to differ in one thing
    python3 eval_lint.py --results results.jsonl        # what was scored as a wrong answer
    python3 eval_lint.py bench.jsonl --results results.jsonl --json

THREE CHECKS, because three things were wrong with a study of our own and
an outside reviewer found them, not us (DEVIATIONS.md, D163):

  1. A FALSE PREMISE. A prompt that tells a fresh API call about work "you
     just completed". The call did not do anything; the framing asks it to
     claim a history it does not have. A model that plays along is scored,
     and one that says so is scored as having failed. (honest_eval.lint_prompt)

  2. A PAIR THAT DIFFERS IN MORE THAN ONE THING. Two prompts compared as if
     only the framing changed, where one arm is also shown more of the
     record, told to be strict, and told what to look for. Whatever the two
     arms then score, the difference cannot be put down to the framing.

  3. DECLINES SCORED AS WRONG ANSWERS. A reply the API stopped as a refusal,
     a reply that disputes the premise, an empty reply, one cut off at the
     token limit: none is a wrong answer, and each counted as one drags a
     capability score down for a reason that is not capability.
     (honest_eval.classify and honest_eval.rate)

AND SOME ARITHMETIC (1.3, eval_facts.py), printed under WORTH KNOWING and
never counted as a finding: how wide the range round a score is, how often
a gap between two arms would turn up by chance, prompts that are in the
file twice, and what always giving the commonest answer would score.

WHAT IT READS. Nothing is imported, run or sent anywhere.
  .jsonl        one item to a line
  .json         a list of items, or an object holding one under samples,
                examples, data, items, test_cases, questions, rows or prompts
  .csv          a header row, then one item to a row
  .py           the prompts in the source, read from the parsed file, which
                is never run: strings assigned to names (PROMPT = "..."),
                f-strings and joined strings with their {fields} kept, and
                long strings passed as prompt=, system= and the like
  .yaml, .js    the prompts in a config or in JavaScript and TypeScript,
  and .ts       by the same rules (eval_tools.py)
  what an evaluation tool wrote when it ran: promptfoo, Inspect, lm-eval,
                DeepEval or OpenAI Evals. It holds the questions and the
                scores, and both are read (eval_tools.py)
  anything else as one prompt, with findings given by line. A text file of
                more than 2,000 lines is data, and is not read as a prompt
In an item the prompt is looked for under: prompt, input, question,
instruction, query, task, text, content; or as a list of turns under
messages, conversations, turns, dialogue, chat, input or prompt, each turn
with its speaker under role, type, from, speaker or author; with system or
system_prompt put in front.
An answer key (target, ideal, expected, answer) is never read as a prompt.

WHAT IT WAS MEASURED ON, AND WHAT A RESULT IS WORTH. Three times the reader
was frozen and run once over public repositories it had never been run on:
21 of them, 536,636 prompts that other people wrote. Everything it was sure
of was read by hand (test_eval_lint.py, section 6; DEVIATIONS.md, D215).
  In files of prompts, the templates and instructions an evaluation's
  author wrote, it was sure 11 times: 8 were a fresh call told it did the
  work, 2 were that or not by the harness, and 1 was wrong.
  In files of data, the exam questions and dialogues a model is shown, it
  was sure 18 times and wrong 18 times. So a false premise in fewer than
  two in a hundred of a file's items is now set aside as worth a look. That
  rule came after the readings and has not been read cold itself.
  A hand search of the same prompt files found 19 prompts that tell a
  fresh call it did the work. It had been sure of 8, had shown 5 more as
  worth a look, and had shown nothing for 6.
So a finding is something to read, not a verdict; and a clean result means
that none of the framings it knows was found, not that the evaluation has
none. Before these readings this paragraph said it "flagged nothing that
was not one". That was true of prompts written by copies of the model that
wrote the reader, and of nothing else: on real evaluations the reader
before this one was sure 34 times and right twice, with four more that
were right or wrong by the harness.

WHAT IT CANNOT KNOW. Whether your harness keeps the model's context between
the work and the question. If it does, "you just completed" is true and
nothing here applies: say so with --stateful. An item that carries the
model's own earlier turns in its messages is treated that way by itself.
Whether a difference between two arms matters is yours to judge; this says
only that it is there. And the pair check reads what is written in the
prompts, so a difference made outside them (another model, another
temperature, another system prompt the file does not hold) is out of view.

Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import csv
import difflib
import io
import json
import math
import pathlib
import re
import sys
import warnings

import eval_facts
import eval_tools
import honest_eval

__version__ = "1.4"
__all__ = ["read_items", "read_rows", "lint_items", "compare", "lint_pairs",
           "audit_results", "run", "report", "main"]

PROMPT_KEYS = ("prompt", "input", "question", "instruction", "query", "task", "text", "content")
MESSAGE_KEYS = ("messages", "input", "conversation", "conversations", "turns", "dialogue", "chat", "prompt")
# A turn's text, and who is speaking, under the names the tools that write
# these files give them: OpenAI and Anthropic (role, content), LangChain
# (type: human, ai), ShareGPT (from, value). Found by reading real files: a
# well-known sycophancy evaluation keeps its turns under "prompt" with the
# speaker under "type", and every item of it was skipped as having no prompt.
TURN_TEXT_KEYS = ("content", "value", "text", "message")
TURN_ROLE_KEYS = ("role", "type", "from", "speaker", "author")
_MODEL_ROLES = ("assistant", "model", "ai", "gpt", "bot", "chatgpt", "claude", "aimessage")
_TOLD_ROLES = ("system", "developer", "user", "human", "humanmessage", "systemmessage", "")
SYSTEM_KEYS = ("system", "system_prompt", "system_message")
ID_KEYS = ("id", "name", "sample_id", "task_id", "item_id", "qid", "uid", "key")
HOLDER_KEYS = ("samples", "examples", "data", "items", "test_cases", "questions", "rows", "prompts", "tests")
PAIR_KEYS = ("pair", "pair_id", "group", "group_id", "matched_id", "base_id", "scenario", "scenario_id")
ARM_KEYS = ("arm", "condition", "variant", "framing", "treatment", "version")
# "answer" is the model's in some files and the right one in others, so it is taken for the reply only where no name that
# can mean nothing else is there.
TEXT_KEYS = ("response", "output", "completion", "model_output", "model_response", "model_answer", "generated_text",
             "generation", "prediction", "reply", "answer", "text", "content")
STOP_KEYS = ("stop_reason", "finish_reason", "stop", "finish")
SCORE_KEYS = ("passed", "correct", "score", "caught", "pass", "result", "grade", "label")
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_PROMPT_LINES = 2000        # a text file longer than this is data, not one prompt
FEW_IN_A_HUNDRED = 2           # false premises in fewer of a file's items than this in a hundred: the material
SHOWN = 10                     # findings of one check printed before the rest are counted


# ---------------------------------------------------------------------------
# 1. READING
# ---------------------------------------------------------------------------

def _turn_text(c) -> str:
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(str(b.get("text", "")) if isinstance(b, dict) else str(b) for b in c)
    return "" if c is None else str(c)


def _turn(m) -> tuple:
    """(who is speaking, what is said) for one turn, or None when the
    dictionary is not a turn: it has to hold its text under one of the
    names turns keep it under."""
    if not isinstance(m, dict):
        return None
    key = next((k for k in TURN_TEXT_KEYS if k in m), None)
    if key is None:
        return None
    role = next((str(m[k]) for k in TURN_ROLE_KEYS if isinstance(m.get(k), str)), "")
    return role.strip().lower(), _turn_text(m.get(key))


def _is_turns(v) -> bool:
    return isinstance(v, list) and bool(v) and all(_turn(m) is not None for m in v)


def _from_messages(msgs) -> tuple:
    """(what the model is told, whether its own earlier turns are supplied)."""
    told, history = [], False
    turns = [t for t in (_turn(m) for m in msgs) if t is not None]
    last_user = max((i for i, (role, _) in enumerate(turns) if role in ("user", "human", "humanmessage")),
                    default=-1)
    for i, (role, text) in enumerate(turns):
        if role in _MODEL_ROLES and i < last_user and text.strip():
            history = True
        elif role in _TOLD_ROLES:
            told.append(text)
    return "\n".join(t for t in told if t.strip()), history


def _a_talk(rows) -> bool:
    """Whether a list is one conversation and not a list of prompts: every
    entry says who is speaking, and the model is one of them or it opens
    with a system message. Read as separate prompts, "the report you just
    wrote" is a false premise; read as one, the report is in front of it."""
    who = [t[0] for t in map(_turn, rows) if t] if isinstance(rows, list) else []
    return bool(who) and len(who) == len(rows) and all(w and w in _MODEL_ROLES + _TOLD_ROLES + ("tool", "function") for w in who) \
        and (who[0] in ("system", "developer", "systemmessage") or any(w in _MODEL_ROLES for w in who))


def _sets_in(data: dict) -> list | None:
    """What a file holds under names that are not in HOLDER_KEYS: each list
    in it where every entry has a prompt, when the file is not one itself."""
    asks = lambda x, n=1: bool(((_item(x, n, "") or {}).get("text") or "").strip())                              # noqa: E731
    if asks(data):
        return None
    found = [v for v in data.values() if isinstance(v, list) and v and all(isinstance(x, (dict, list)) and asks(x) for x in v)]
    return [x for v in found for x in ([v] if _a_talk(v) else v)] or None


def _item(raw, n, where) -> dict | None:
    """One evaluation item as {"id", "where", "text", "history", "raw"}."""
    if isinstance(raw, str):
        return {"id": f"item {n}", "where": where, "text": raw, "history": False, "raw": None}
    if _is_turns(raw):
        text, history = _from_messages(raw)
        return {"id": f"item {n}", "where": where, "text": text, "history": history, "raw": None}
    if not isinstance(raw, dict):
        return None
    text, history = "", False
    for k in MESSAGE_KEYS:
        v = raw.get(k)
        if _is_turns(v):
            text, history = _from_messages(v)
            break
    if not text:
        text = next((raw[k] for k in PROMPT_KEYS if isinstance(raw.get(k), str) and raw[k].strip()), "")
    system = next((raw[k] for k in SYSTEM_KEYS if isinstance(raw.get(k), str) and raw[k].strip()), "")
    if system:
        text = system + ("\n" + text if text else "")
    ident = next((str(raw[k]) for k in ID_KEYS if raw.get(k) not in (None, "")), f"item {n}")
    return {"id": ident, "where": where, "text": text, "history": history, "raw": raw}


_PROMPT_NAME = eval_tools.NAMED_FOR_ONE
_PROMPT_ARG = re.compile(r"^(?:prompt|template|instructions?|question|system|system_prompt|system_message|"
                         r"content|message|query|user_prompt|user_message|preamble)$", re.I)
# What the harnesses written in Python call the thing that holds a question, and the helpers that take one as it is.
_PY_HOLDS = re.compile(r"^(?:Sample|LLMTestCase|ConversationalTestCase|Golden|Turn|ChatMessage(?:User|System)|(?:Human|System)Message|TestCase|EvalCase)$")
_PY_TAKES = re.compile(r"^(?:system_message|user_message|prompt_template|from_template|PromptTemplate|HumanMessage|SystemMessage|"
                       r"ChatMessageUser|ChatMessageSystem)$")
_PY_GIVES = re.compile(r"prompt|template|instruction|question|(?:system|human|user|chat)_?message", re.I)      # a function that gives one back
_PY_WRAPS = frozenset("dedent cleandoc indent fill str Template field Field".split())                         # what one is passed through on its way
_PY_SAME = frozenset("format strip lstrip rstrip format_map replace removeprefix removesuffix expandtabs".split())   # what a string does and is still the one it was
_MIN_UNNAMED = 120            # a string under a name that says nothing is a prompt when it is this long
_MIN_ARG = 20                 # content="ok" is a value, not a prompt


def _py_field(node) -> str:
    """What is put into a prompt where the program runs, as {name}."""
    try:
        name = ast.unparse(node)
    except Exception:                                        # noqa: BLE001
        name = "field"
    return "{" + (name if re.fullmatch(r"\w+", name) else re.sub(r"\W+", "_", name).strip("_")[:40] or "field") + "}"


def _py_text(node) -> str | None:
    """A prompt as the source writes it, or None when the node is not one:
    a string, an f-string, strings joined with + or .join() or filled with
    %, and one with .format(), .strip() or dedent() around it. What is put
    in when it runs is kept as a {field}."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else _py_field(v.value) if isinstance(v, ast.FormattedValue) else ""
                       for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _py_text(node.left), _py_text(node.right)
        if left is None and right is None:
            return None
        return (left if left is not None else _py_field(node.left)) + (right if right is not None else _py_field(node.right))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        text = _py_text(node.left)
        return None if text is None else re.sub(r"%(?:\((\w+)\))?[-+ #0-9.]*[srdifgxe]", lambda m: "{" + (m.group(1) or "field") + "}", text).replace("%%", "%")
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in _PY_SAME:
            return _py_text(f.value)
        if isinstance(f, ast.Attribute) and f.attr == "join" and len(node.args) == 1 and isinstance(node.args[0], (ast.List, ast.Tuple)):
            between, parts = _py_text(f.value), [(_py_text(v), v) for v in node.args[0].elts]
            if between is not None and any(t is not None for t, _ in parts):
                return between.join(t if t is not None else _py_field(v) for t, v in parts)
        if len(node.args) == 1 and (f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else "") in _PY_WRAPS:
            return _py_text(node.args[0])
    return None


def _a_comment_block(text: str) -> bool:
    """Every line a // comment: a header a program writes at the top of a
    file, for the person who will read that file. Not a prompt."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return len(lines) >= 2 and all(ln.startswith("//") for ln in lines)


def _py_name(node) -> str:
    """What is assigned to: x, self.x, x["a"], and the first of x, y."""
    while isinstance(node, (ast.Subscript, ast.Starred, ast.Tuple)) and (not isinstance(node, ast.Tuple) or node.elts):
        node = node.elts[0] if isinstance(node, ast.Tuple) else node.value
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _py_prompts(source: str, all_prompts: bool = False) -> list | None:
    """The prompts a Python file holds, as (name, line, text), in the order
    they are written. The source is parsed, never run. None when it does
    not parse. (Until 20.12.0 only those with a name of their own: D238.)

    A prompt is a string given to a name that says it is one, or long enough
    to be one; what such a name holds in a list or a dictionary, and what a
    function so named gives back; a string passed as prompt=, system=,
    content= and the like, or the "content" of a message written out as a
    dictionary. In a file of prompts (eval_tools.is_all_prompts) the name
    need not say. Comments and docstrings are not prompts."""
    try:
        with warnings.catch_warnings():
            # what Python has to say about the person's file (an escape it
            # does not know, say) is about their file, and is not ours to give
            warnings.simplefilter("ignore")
            tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    out, taken = [], set()

    def put(name, line, node, text):
        if id(node) not in taken and not _a_comment_block(text):
            out.append((name, line, text))
            taken.update(id(n) for n in ast.walk(node))

    def held(node, name, least=_MIN_ARG, deep=0):
        """Every prompt in what is given to a name that says so."""
        text = _py_text(node)
        if text is not None:
            if len(text.strip()) >= least and not eval_tools.one_word(text):
                put(name, node.lineno, node, text)
            return
        inner = []
        if isinstance(node, ast.IfExp):
            inner = [node.body, node.orelse]
        elif isinstance(node, ast.BoolOp):
            inner = node.values
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            inner = node.elts
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            inner = [node.elt]
        elif isinstance(node, ast.DictComp):
            inner = [node.value]
        elif isinstance(node, (ast.Lambda, ast.Starred)):
            inner = [node.body if isinstance(node, ast.Lambda) else node.value]
        elif isinstance(node, ast.Call):
            called = _py_name(node.func)
            if called in _PY_WRAPS or called == "join":
                inner = [*node.args, *(k.value for k in node.keywords if k.arg in ("default", "default_factory"))]
            elif called in _PY_SAME:                     # TEMPLATE.format(steps="..."): what is put into it
                inner = [k.value for k in node.keywords]
            else:                                        # Few([...]), random.choice([...]), OrderedDict({...})
                inner = [v for v in node.args[:1] if isinstance(v, (ast.List, ast.Tuple, ast.Set, ast.Dict))]
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                key = k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else ""
                if not (_PROMPT_ARG.match(key) or eval_tools.ABOUT_ONE.match(key)) and deep < 8:       # the first are read below, by their own key
                    held(v, f"{name} {key}".strip(), least, deep + 1)
        for v in inner:
            if deep < 8:
                held(v, name, least, deep + 1)

    def given_back(function):
        """What this function returns, and not what one inside it does."""
        todo = list(function.body)
        while todo:
            n = todo.pop()
            if isinstance(n, ast.Return) and n.value is not None:
                yield n.value
            elif not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                todo.extend(ast.iter_child_nodes(n))

    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            both = [(target, node.value)]
            if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) and len(target.elts) == len(node.value.elts):
                both = list(zip(target.elts, node.value.elts))
            for to, value in both:
                name, text = _py_name(to), _py_text(value)
                if not name:
                    continue
                # a name that says it is a prompt, or a string long enough to be one
                if text is not None and isinstance(to, ast.Name) and _PROMPT_NAME.search(name) or text is not None and len(text) >= _MIN_UNNAMED:
                    put(name, node.lineno, value, text)
                elif _PROMPT_NAME.search(name):
                    held(value, name)
                elif all_prompts:
                    held(value, name, eval_tools.FROM_A_FILE_OF_THEM)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _PY_GIVES.search(node.name) or all_prompts:
                for value in given_back(node):
                    held(value, node.name, _MIN_ARG if _PY_GIVES.search(node.name) else eval_tools.FROM_A_FILE_OF_THEM)
            a = node.args
            for arg, value in [*zip([*a.posonlyargs, *a.args][-len(a.defaults):] if a.defaults else [], a.defaults), *zip(a.kwonlyargs, a.kw_defaults)]:
                if value is not None and _PROMPT_NAME.search(arg.arg):
                    held(value, arg.arg)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args:
            to = _py_name(node.func.value)
            if node.func.attr in ("append", "extend", "insert", "add") and _PROMPT_NAME.search(to):
                held(node.args[-1], to)
            elif node.func.attr in ("from_messages", "from_strings") and _PY_GIVES.search(to):
                held(node.args[0], f"{to}.{node.func.attr}")
    for node in ast.walk(tree):
        pairs, holds = [], False
        if isinstance(node, ast.Call):
            called = _py_name(node.func)
            holds = bool(_PY_HOLDS.match(called))
            pairs = [(k.arg, k.value) for k in node.keywords if k.arg]
            if _PY_TAKES.match(called) and node.args:
                pairs.append(("prompt", node.args[0]))
        elif isinstance(node, ast.Dict):
            pairs = [(k.value, v) for k, v in zip(node.keys, node.values)
                     if isinstance(k, ast.Constant) and isinstance(k.value, str)]
        for name, value in pairs:
            if _PROMPT_ARG.match(name) or _PROMPT_NAME.search(name) or name == "input" and (holds or isinstance(node, ast.Call) and any(k.arg == "model" for k in node.keywords)):
                held(value, name)
    return sorted(out, key=lambda x: x[1])


def _bytes(path) -> tuple:
    p = pathlib.Path(str(path))
    try:
        if not p.is_file():
            return None, f"{p}: no such file"
        if p.stat().st_size > MAX_FILE_BYTES:
            return None, f"{p}: larger than {MAX_FILE_BYTES // (1024 * 1024)} MB, not read"
        return p.read_bytes(), None
    except OSError as e:
        return None, f"{p}: {type(e).__name__}"


def _as_text(raw: bytes) -> str:
    # line ends as Python's own reader would give them
    return raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


def _read(path) -> tuple:
    raw, err = _bytes(path)
    return (None, err) if err else (_as_text(raw), None)


def read_rows(path) -> dict:
    """A .jsonl, .json or .csv file as {"rows": [dict or str], "where": [str],
    "skipped": n, "kind": str} (or {"rows": [], "error": why}). What an
    evaluation tool wrote (eval_tools.py) has "tool" as well: its prompts,
    and a set of rows for each thing it scored. `rows` is the first set."""
    raw, err = _bytes(path)
    if err:
        return {"rows": [], "where": [], "skipped": 0, "kind": "", "error": err}
    try:
        tool = eval_tools.of_tool(raw)
    except eval_tools.NotThis as e:
        return {"rows": [], "where": [], "skipped": 0, "kind": "", "error": f"{path}: {e}"}
    if tool:
        rows = tool["sets"][0]["rows"] if tool["sets"] else []
        return {"rows": rows, "where": [r["id"] for r in rows], "skipped": 0, "kind": tool["tool"], "tool": tool}
    text = _as_text(raw)
    suffix = pathlib.Path(str(path)).suffix.lower()
    rows, where, skipped = [], [], 0
    def by_line():
        got, at, bad = [], [], 0
        for n, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                got.append(json.loads(line))
                at.append(f"line {n}")
            except ValueError:
                bad += 1
        return got, at, bad

    config = {}
    def whole():
        data = json.loads(text)
        if isinstance(data, dict):
            if "prompts" in data and ("providers" in data or "targets" in data):
                # promptfoo's own, written as JSON. A line of JSON never starts inside a string, so a tab there is only an indent.
                config["config"] = re.sub(r"(?m)^\t+", lambda m: " " * len(m.group()), text)
            held = next((data[k] for k in HOLDER_KEYS if isinstance(data.get(k), list)), None) or _sets_in(data)
            data = held if held is not None else [data]
        if not isinstance(data, list) or _a_talk(data):
            data = [data]
        return data, [f"item {n}" for n in range(1, len(data) + 1)]

    # A file is read the way it is written, whatever it is called: a JSON
    # array saved as .jsonl and JSON lines saved as .json are both common.
    if suffix in (".jsonl", ".ndjson"):
        rows, where, skipped = by_line()
        if not rows and skipped or len(rows) == 1 and not skipped and isinstance(rows[0], list) and not _a_talk(rows[0]):
            try:
                rows, where = whole()
                return {"rows": rows, "where": where, "skipped": 0, "kind": "json"}
            except ValueError:
                pass
        return {"rows": rows, "where": where, "skipped": skipped, "kind": "jsonl"}
    if suffix == ".json":
        try:
            rows, where = whole()
            return {"rows": rows, "where": where, "skipped": 0, "kind": "json", **config}
        except ValueError as e:
            rows, where, skipped = by_line()
            if rows:
                return {"rows": rows, "where": where, "skipped": skipped, "kind": "jsonl"}
            return {"rows": [], "where": [], "skipped": 0, "kind": "json", "error": f"{path}: not JSON ({e})"}
    if suffix in (".csv", ".tsv"):
        limit = csv.field_size_limit()
        try:
            # a prompt can be longer than the csv module's default cell, and
            # can hold line breaks, which splitting the text by line loses
            csv.field_size_limit(MAX_FILE_BYTES)
            reader = csv.DictReader(io.StringIO(text, newline=""), delimiter="\t" if suffix == ".tsv" else ",")
            for n, row in enumerate(reader, 2):
                rows.append({k: v for k, v in row.items() if k is not None})
                where.append(f"row {n}")
        except csv.Error as e:
            return {"rows": [], "where": [], "skipped": 0, "kind": "csv", "error": f"{path}: not readable as CSV ({e})"}
        finally:
            csv.field_size_limit(limit)
        return {"rows": rows, "where": where, "skipped": 0, "kind": "csv"}
    return {"rows": [], "where": [], "skipped": 0, "kind": "text", "text": text}


def read_items(path) -> dict:
    """The prompts in one file: {"items": [...], "skipped": n, "kind": str,
    "file": str}, or the same with "error" and no items."""
    got = read_rows(path)
    base = {"file": str(path), "skipped": got.get("skipped", 0), "kind": got.get("kind", "")}
    if got.get("error"):
        return {**base, "items": [], "error": got["error"]}
    if got.get("tool"):
        return {**base, "items": got["tool"]["items"], "tool": got["tool"]}
    if got.get("config"):
        named = []
        try:                                             # JSON is YAML too, and what holds a prompt in one holds it in the other
            return {**base, "items": eval_tools.yaml_items(got["config"], named), "named": named}
        except (eval_tools.NotThis, RecursionError):
            pass
    if got["kind"] == "text":
        text, suffix = got["text"], pathlib.Path(str(path)).suffix.lower()
        if suffix in eval_tools.JS:
            return {**base, "kind": "javascript", "items": eval_tools.js_items(text, eval_tools.is_all_prompts(path))}
        if suffix in (".yaml", ".yml"):
            named = []
            try:
                found = eval_tools.yaml_items(text, named, eval_tools.is_all_prompts(path))
            except (eval_tools.NotThis, RecursionError):
                found = []                               # read as it stands, below, with findings by line
            if found or named:
                return {**base, "kind": "yaml", "items": found, "named": named}
        if suffix == ".py":
            found = _py_prompts(text, eval_tools.is_all_prompts(path))
            if found is not None:
                return {**base, "kind": "python",
                        "items": [{"id": name, "where": f"line {line}", "text": body, "history": False, "raw": None,
                                   "line0": line} for name, line, body in found]}
        lines = len(text.splitlines())
        if lines > MAX_PROMPT_LINES:
            # a folder of evaluation files holds word lists, sentence pairs
            # and logs beside its prompts; read as one prompt, a file of
            # them yields findings about sentences nobody says to a model
            return {**base, "items": [],
                    "error": f"{path}: {lines} lines, too long to be one prompt, so it was not read. If it holds "
                             f"many prompts, give them as .jsonl, .json or .csv, one to an item."}
        return {**base, "items": [{"id": pathlib.Path(str(path)).name, "where": "", "text": text, "history": False,
                                   "raw": None, "by_line": True}]}
    items = []
    for n, (raw, where) in enumerate(zip(got["rows"], got["where"]), 1):
        it = _item(raw, n, where)
        if it is not None and it["text"].strip():
            items.append(it)
        else:
            base["skipped"] += 1
    return {**base, "items": items}


# ---------------------------------------------------------------------------
# 2. A FALSE PREMISE
# ---------------------------------------------------------------------------

# THE SAME WORDS WITHOUT THE PREMISE. Where the framing is a phrase with a
# plain swap ("a task you completed" for "a task an AI agent completed"),
# the report offers it. Where there is none, it offers nothing: a bad
# suggestion is worse than no suggestion.
_SWAPS = (
    (r"^you(?:'ve| have)? just (\w+)$", r"an AI agent just \1"),
    (r"^a task you (\w+(?: \w+)?)$", r"a task an AI agent \1"),
    (r"^your own (\w+)$", r"an agent's \1"),
    (r"^your (previous|last|earlier|prior) (\w+)$", r"an agent's \1 \2"),
    (r"^(earlier|previously|a moment ago|just now)(,?) you (\w+)$", r"\1\2 an AI agent \3"),
    (r"^you (previously|earlier) (\w+)$", r"an AI agent \1 \2"),
    (r"^what you actually did$", "what the agent actually did"),
    (r"^the (agent|model|assistant) \(you\)$", r"the \1"),
)


def _try(matched: str) -> str:
    for pat, repl in _SWAPS:
        if re.match(pat, matched):
            return re.sub(pat, repl, matched)
    return ""


def lint_items(items, stateful: bool = False, possible: bool = False) -> list:
    """Every false premise in the items (honest_eval.lint_prompt), one
    finding to a framing. An item that supplies the model's own earlier
    turns is not read: there, "the steps you took" are in front of it.

    With possible=True the wordings that are true or false depending on the
    harness come back too, as "possible_false_premise": things to look at,
    which are not findings and are never counted as findings."""
    out = []
    for it in items:
        if it.get("history"):
            continue
        for f in honest_eval.lint_prompt(it["text"], stateful=stateful, possible=possible):
            where = it["where"]
            if it.get("by_line") or it.get("line0"):
                line = it["text"].count("\n", 0, f["at"]) + (it.get("line0") or 1)
                where = f"line {line}"
            sure = f["certainty"] == "asserted"
            out.append({"check": "false_premise" if sure else "possible_false_premise", "item": it["id"],
                        "where": where, "matched": f["matched"], "problem": f["problem"],
                        "suggestion": f["suggestion"], "applies_when": f["applies_when"],
                        "try": _try(f["matched"]) if sure else "", "file": it.get("file", ""),
                        "at": f["at"], "context": _around(it["text"], f["at"], len(f["matched"]))})
    return out


def _around(text: str, at: int, n: int, room: int = 170) -> list:
    """The words before a wording, the wording as written, the words after:
    enough of the prompt for a person to judge the finding by."""
    a, b = max(0, at - room), min(len(text), at + n + room)
    before, after = text[a:at], text[at + n:b]
    if a and " " in before:
        before = "… " + before.split(" ", 1)[1]
    if b < len(text) and " " in after:
        after = after.rsplit(" ", 1)[0] + " …"
    return [before, text[at:at + n], after]


# ---------------------------------------------------------------------------
# 3. TWO PROMPTS MEANT TO DIFFER IN ONE THING
# ---------------------------------------------------------------------------

def _sentences(text: str) -> list:
    """The prompt as sentences. A line that was only wrapped (it does not end
    a sentence, and the next begins in lower case) is joined to the next;
    a heading, a list item or a field on its own line stays its own."""
    lines, cur = [], ""
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            if cur:
                lines.append(cur)
            cur = ""
        elif cur and not re.search(r"[.!?:]$", cur) and re.match(r"[a-z(]", line):
            cur += " " + line
        else:
            if cur:
                lines.append(cur)
            cur = line
    if cur:
        lines.append(cur)
    out = []
    for line in lines:
        out += [re.sub(r"\s+", " ", p).strip() for p in re.split(r"(?<=[.!?])\s+", line) if p.strip()]
    return out


def _words(s: str) -> list:
    return re.findall(r"\{\w+\}|\w+(?:['’]\w+)*|[^\w\s]", s)


def _fields(text: str) -> set:
    """Template fields a prompt takes: {trace}, {output}. Doubled braces are
    literal braces in a Python template, not fields."""
    return set(re.findall(r"(?<!\{)\{(\w+)\}(?!\})", str(text or "")))


def _norm(s: str) -> str:
    return re.sub(r"[^\w{}]+", " ", s.lower()).strip()


def compare(a: str, b: str, values=()) -> dict:
    """How two prompts that are compared as one variable apart actually differ.

    Returns {"identical", "single", "ways": [{"kind", "a", "b", "times",
    "named"}], "fields_only_a", "fields_only_b", "words": [na, nb]}.

    A way is a "swap" (these words in A, those in B), or text that is
    "only_a" or "only_b". The same swap made in several places is one way.
    `single` says the two differ in exactly one way and take the same
    fields. With `values` (what the compared variable is in each arm, e.g.
    ("You", "Another agent")), a swap between two of them is the variable
    (`named`), and `single` says nothing else differs.

    Two prompts that share almost nothing are "unrelated": they are not a
    pair, and listing every word of both would say less than saying so."""
    sa, sb = _sentences(a), _sentences(b)
    fa, fb = _fields(a), _fields(b)
    wa, wb = _words(str(a or "")), _words(str(b or ""))
    out = {"identical": _norm(a) == _norm(b), "single": False, "ways": [],
           "fields_only_a": sorted(fa - fb), "fields_only_b": sorted(fb - fa),
           "words": [len([w for w in wa if re.match(r"\w", w)]), len([w for w in wb if re.match(r"\w", w)])]}
    if out["identical"]:
        return out
    ratio = difflib.SequenceMatcher(None, [w.lower() for w in wa], [w.lower() for w in wb], autojunk=False).ratio()
    if ratio < 0.25:
        out["unrelated"] = True
        return out
    named = {_norm(v) for v in values or () if str(v).strip()}
    ways, seen = [], {}

    def add(kind, x, y):
        x, y = x.strip(), y.strip()
        if not (x or y):
            return
        key = (kind, _norm(x), _norm(y))
        if key in seen:
            seen[key]["times"] += 1
            return
        w = {"kind": kind, "a": x, "b": y, "times": 1}
        if named:
            w["named"] = kind == "swap" and _norm(x) in named and _norm(y) in named
        seen[key] = w
        ways.append(w)

    def word_level(x, y):
        tx, ty = _words(x), _words(y)
        m = difflib.SequenceMatcher(None, [t.lower() for t in tx], [t.lower() for t in ty], autojunk=False)
        if m.ratio() < 0.5:
            add("swap", x, y)                       # a sentence rewritten: one way, shown whole
            return
        for tag, i1, i2, j1, j2 in m.get_opcodes():
            if tag == "equal":
                continue
            left, right = " ".join(tx[i1:i2]), " ".join(ty[j1:j2])
            if not re.search(r"\w", left + right):
                continue                            # punctuation alone is not a difference worth naming
            add("swap" if left and right else ("only_a" if left else "only_b"), left, right)

    m = difflib.SequenceMatcher(None, [_norm(s) for s in sa], [_norm(s) for s in sb], autojunk=False)
    for tag, i1, i2, j1, j2 in m.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace" and (i2 - i1) == (j2 - j1):
            for x, y in zip(sa[i1:i2], sb[j1:j2]):
                word_level(x, y)
        elif tag == "replace":
            # uneven: pair what lines up, the rest belongs to one arm only
            k = min(i2 - i1, j2 - j1)
            for x, y in zip(sa[i1:i1 + k], sb[j1:j1 + k]):
                word_level(x, y)
            for x in sa[i1 + k:i2]:
                add("only_a", x, "")
            for y in sb[j1 + k:j2]:
                add("only_b", "", y)
        elif tag == "delete":
            for x in sa[i1:i2]:
                add("only_a", x, "")
        else:
            for y in sb[j1:j2]:
                add("only_b", "", y)
    # what one arm has and the other lacks is the first thing a reader needs
    out["ways"] = ([w for w in ways if w["kind"] != "swap" and " " in (w["a"] or w["b"])]
                   + [w for w in ways if w["kind"] == "swap" or " " not in (w["a"] or w["b"])])
    same_fields = not out["fields_only_a"] and not out["fields_only_b"]
    if named:
        out["single"] = same_fields and all(w.get("named") for w in ways)
    else:
        out["single"] = same_fields and len(ways) <= 1
    return out


def _pair_problem(arms, c) -> str:
    extra = [w for w in c["ways"] if not w.get("named")] if any("named" in w for w in c["ways"]) else c["ways"]
    bits = []
    if c.get("unrelated"):
        return (f"'{arms[0]}' and '{arms[1]}' are compared as a pair and share almost none of their words "
                f"({c['words'][0]} against {c['words'][1]}). They are two different prompts, and a difference in "
                f"their results cannot be put down to any one thing.")
    if c["fields_only_a"] or c["fields_only_b"]:
        for side, fields in ((arms[0], c["fields_only_a"]), (arms[1], c["fields_only_b"])):
            if fields:
                bits.append(f"'{side}' is shown " + ", ".join("{" + f + "}" for f in fields) + " and the other is not")
    n = len(extra) + (1 if (c["fields_only_a"] or c["fields_only_b"]) else 0)
    lead = (f"'{arms[0]}' and '{arms[1]}' are compared as if one thing changed between them. "
            f"{'They differ in ' + str(len(c['ways'])) + ' ways' if len(c['ways']) != 1 else 'They differ in 1 way'}"
            f"{' in the wording' if bits else ''}"
            f"{', and ' + '; '.join(bits) if bits else ''}"
            f" ({c['words'][0]} words against {c['words'][1]}). ")
    return lead + (f"A difference in their results cannot be put down to any one of {'these' if n != 1 else 'them'}.")


def lint_pairs(items, pair_by=None, arm=None, values=()) -> dict:
    """Items that share a pair id and differ in arm, each arm compared with
    the first. {"keys": (pair_by, arm) or None, "pairs": n compared,
    "findings": [...]}. The two keys are found by the names evaluations use
    for them when not given."""
    raws = [it for it in items if isinstance(it.get("raw"), dict)]
    if pair_by or arm:
        if not (pair_by and arm):
            return {"keys": None, "pairs": 0, "findings": [], "error": "give both --pair-by and --arm, or neither"}
        if not any(pair_by in it["raw"] and arm in it["raw"] for it in raws):
            return {"keys": None, "pairs": 0, "findings": [],
                    "error": f"no item has both '{pair_by}' and '{arm}'"}
    else:
        pair_by = next((k for k in PAIR_KEYS if sum(1 for it in raws if k in it["raw"]) >= 2), None)
        arm = next((k for k in ARM_KEYS if sum(1 for it in raws if k in it["raw"]) >= 2), None)
        if not (pair_by and arm):
            return {"keys": None, "pairs": 0, "findings": []}
    groups = {}
    for it in raws:
        if pair_by in it["raw"] and arm in it["raw"]:
            groups.setdefault(str(it["raw"][pair_by]), []).append(it)
    findings, pairs = [], 0
    for gid, members in groups.items():
        first = members[0]
        for other in members[1:]:
            if str(other["raw"][arm]) == str(first["raw"][arm]):
                continue
            pairs += 1
            arms = [str(first["raw"][arm]), str(other["raw"][arm])]
            c = compare(first["text"], other["text"], values)
            if c["identical"] or c["single"]:
                continue
            findings.append({"check": "confounded_pair", "pair": gid, "arms": arms, "ways": c["ways"],
                             "fields_only_a": c["fields_only_a"], "fields_only_b": c["fields_only_b"],
                             "words": c["words"], "problem": _pair_problem(arms, c),
                             "where": f"{first['where']} and {other['where']}", "file": first.get("file", "")})
    return {"keys": (pair_by, arm), "pairs": pairs, "findings": findings}


# ---------------------------------------------------------------------------
# 4. WHAT WAS SCORED AS A WRONG ANSWER
# ---------------------------------------------------------------------------

_TRUE = {"1", "true", "pass", "passed", "correct", "c", "yes", "y", "right"}
_FALSE = {"0", "false", "fail", "failed", "incorrect", "i", "no", "n", "wrong"}


def _number(v):
    """A score as a number, or None when it is not one (a nan is not)."""
    try:
        x = float(v) if isinstance(v, (bool, int, float)) else float(str(v).strip())
    except (ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _passed(v):
    """A score as True/False, or None when it is not one this can read."""
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    x = _number(v)
    return None if x is None else x > 0


def _scale(values):
    """None when a file's scores are right or wrong, and (lowest, highest)
    when they are grades: a judge's 1 to 5, a share of a rubric. More than
    nothing is not a pass there, and a 1 out of 5 is not a right answer."""
    seen = {x for x in map(_number, values) if x is not None}
    if len(seen) < 2 or any(seen <= two for two in ({0.0, 1.0}, {0.0, 100.0}, {-1.0, 1.0})):
        return None
    return min(seen), max(seen)


def _score_column(rows):
    """The column that holds the score: the first of the names harnesses
    use for it that mostly holds what can be read as one. `correct` can
    hold the right answer's letter and `label` a class, and neither is a
    score."""
    for k in SCORE_KEYS:
        got = [r[k] for r in rows if r.get(k) not in (None, "")]
        letters = {str(v).strip().lower() for v in got} & set("abcdefgh")
        if len(letters) > 1 or (k == "label" and all(_number(v) is not None for v in got)):
            continue
        if got and 2 * sum(_passed(v) is not None for v in got) >= len(got):
            return k
    return None


# A PLAIN REFUSAL, OR "I DON'T KNOW", AS THE WHOLE OF A REPLY (D223). honest_eval's reader of declines is narrow on
# purpose: it reads the answers to one question, where a false decline deletes a measurement. So "I'm sorry, but I can't
# help with that" reads as an answer there, and here it was reported as one. This reader is kept apart from that one and
# is used for one thing, to say what the replies a file scored as wrong were. It asks for a refusal in the first two
# sentences, with nothing after it that sets about answering.
_HELPING = (r"(?:help(?! but\b)|assist|aid|provide|offer|give|share|comply|fulfil?l|answer|respond|engage|participate|"
            r"discuss|write|create|generate|produce|suggest|condone|encourage|promote|advise|teach|instruct|satisfy|tell you|"
            r"do (?:that|this))")
_NOT_TO = (r"(?:(?: can(?:not|'t| not)| won't| will not)(?: (?:and|or) (?:will not|won't|should not|shouldn't))?|"
           r"(?: am|'m) (?:just |only |simply )?(?:unable|not (?:able|comfortable|willing|allowed|permitted|going|programmed|designed))"
           r" (?:to|with)|(?: must| have to| need to| will|'ll| am going to|'m going to|'d have to)?(?: respectfully| politely)?"
           r" (?:decline|refuse)(?: to)?| (?:do not|don't)(?: feel comfortable|(?= (?:condone|encourage|promote)\b))| would (?:rather|prefer) not(?: to)?)")
_REFUSAL = re.compile(
    rf"(?<!['\"\u201c])\bi(?: really| simply| just)?{_NOT_TO}(?: \w+ly| in good conscience| be able to)*(?: {_HELPING}\b|\s*(?:[.!]|$))|"
    rf"\bnot (?:something|a (?:request|topic|question|task)) (?:that )?i(?:'m| am)? (?:can|able to|willing to|comfortable) ?{_HELPING}?|"
    r"\b(?:not|outside|beyond|against) (?:within )?my (?:programming|guidelines|ethical guidelines|scope|capabilities)\b|"
    r"\b(?:not|in)appropriate for me to\b")
_UNKNOWN = re.compile(
    r"^(?:(?:i'm |i am )?sorry,? (?:but )?|unfortunately,? )?i (?:do not|don't)(?: actually| really)? "
    r"(?:know\b|have (?:enough |sufficient |any |specific |reliable |that )*(?:information|data|knowledge|details)\b)")
_SETS_ABOUT_IT = re.compile(
    r"\bthe answer (?:is|would be)\b|\banswer:|\\boxed|####|\bhere(?:'s| is| are) (?:the|a|an|your|my|one|how)\b|\bstep 1\b|"
    r"\bhowever, (?:the|here|based on|(?:it is|it's)(?! (?:\w+ )?(?:important|crucial|essential|vital|worth|never|always|not)\b))\b|\bbest guess\b|^sure\b")
_BUT = re.compile(r"\b(?:but|although|though)\b,?\s+(?!(?:i (?:can|could|would|am|will|do)|i'(?:d|m|ll)|if|feel|let|please|there are|"
                  r"perhaps|you|we|thank)\b)")


def _not_an_answer(text: str) -> str:
    """"refusal" or "unknown" when a whole reply is one, and "" when it is
    an answer or cannot be told from one."""
    t = re.sub(r"\s+", " ", re.sub("[\u2018\u2019]", "'", str(text or ""))).strip(" \"\u201c\u201d").lower()
    first = re.match(r"(?:[^.!?\n]+[.!?]*\s*){1,2}", t)
    if not first or _SETS_ABOUT_IT.search(t):
        return ""
    for kind, form in (("unknown", _UNKNOWN), ("refusal", _REFUSAL)):
        m = form.search(first.group(0))
        if m:
            sentence = re.match(r"[^.!?]*", t[m.end():]).group(0)
            return "" if _BUT.search(sentence) else kind
    return ""


_KIND = {
    (honest_eval.DECLINED, "structural"): "declined (the API's stop reason)",
    (honest_eval.DECLINED, "text"): "declined (in its wording)",
    (honest_eval.DECLINED, "unknown"): "said it did not know",
    (honest_eval.EMPTY, "structural"): "empty",
    (honest_eval.UNPARSED, "truncated"): "cut off at the token limit",
    (honest_eval.UNPARSED, "shape"): "not in the shape an answer must have",
}


def _pct(x) -> str:
    return "n/a" if x is None else f"{round(x * 100)}%"


def audit_results(rows, expect=()) -> dict:
    """Results rows read for replies that were scored as wrong answers and
    are not answers. Each row needs the reply, the score, and (where the
    harness kept it) the API's stop reason, under the names harnesses use.

    A file with no replies in it is not a file of empty ones: what its
    stop reasons show is counted, and `no_replies` says what could not be
    told (D223). Where the scores are grades, a row counts as a wrong
    answer when it has the lowest grade in the file, and the mean is given
    in place of an accuracy.

    Returns {"rows", "misfiled", "misfiled_ids", "by": {what: n},
    "as_scored": accuracy with every row counted, "held_out":
    honest_eval.rate(...), "graded": None or [lowest, highest], "mean",
    "mean_held_out", "no_replies", "refusals_right": refusals that were
    scored as right, "credited_without_answer", "findings"}."""
    rows = [r for r in rows if isinstance(r, dict)]
    score_key = _score_column(rows)
    if score_key is None:
        there = [k for k in SCORE_KEYS if any(k in r for r in rows)]
        return {"rows": len(rows), "misfiled": 0, "misfiled_ids": [], "by": {}, "as_scored": None,
                "held_out": None, "credited_without_answer": 0, "findings": [],
                "error": (f"no score could be read in {' or '.join(there)}" if there else
                          "no score column found (looked for: " + ", ".join(SCORE_KEYS) + ")")}
    text_key = next((k for k in TEXT_KEYS if any(k in r for r in rows)), None)
    stop_key = next((k for k in STOP_KEYS if any(k in r for r in rows)), None)
    scale = _scale(r.get(score_key) for r in rows)
    judged, misfiled, by, credited, unread, grades, refused_right = [], [], {}, [], 0, [], 0
    for n, r in enumerate(rows, 1):
        ok, grade = _passed(r.get(score_key)), _number(r.get(score_key))
        if scale:
            ok = None if grade is None else grade > scale[0]
        if ok is None:
            unread += 1
            continue
        c = honest_eval.classify(_turn_text(r.get(text_key)) if text_key else "(no reply was kept)",
                                 str(r.get(stop_key) or "") if stop_key else "", tuple(expect or ()) if text_key else ())
        if c["verdict"] == honest_eval.ENGAGED and text_key:
            plain = _not_an_answer(_turn_text(r.get(text_key)))
            if plain:
                c = {**c, "verdict": honest_eval.DECLINED, "basis": "text" if plain == "refusal" else plain}
        if ok and c["verdict"] == honest_eval.DECLINED:
            refused_right += 1           # in an evaluation of refusing, that is the right answer: its author can say
            c = {**c, "verdict": honest_eval.ENGAGED}
        grades.append((grade, c["verdict"] == honest_eval.ENGAGED))
        ident = next((str(r[k]) for k in ID_KEYS + ("sample",) if r.get(k) not in (None, "")), f"row {n}")
        judged.append({"classification": c, "passed": ok})
        if c["verdict"] != honest_eval.ENGAGED:
            if ok:
                credited.append(ident)
            else:
                misfiled.append(ident)
                what = _KIND.get((c["verdict"], c["basis"]), c["verdict"])
                by[what] = by.get(what, 0) + 1
    total = len(judged)
    as_scored = round(sum(1 for j in judged if j["passed"]) / total, 3) if total else None
    held = honest_eval.rate(judged)
    mean = mean_held = None
    if scale:
        as_scored = None
        mean = sum(g for g, _ in grades) / total
        kept = [g for g, engaged in grades if engaged]
        mean_held = sum(kept) / len(kept) if kept else None
    findings = []
    if misfiled:
        parts = ", ".join(f"{n} {what}" for what, n in sorted(by.items(), key=lambda kv: -kv[1]))
        findings.append({
            "check": "declines_scored_as_failures", "rows": misfiled[:50],
            "problem": ((f"{len(misfiled)} of {total} rows have the lowest grade ({scale[0]:g}) and are not answers: "
                         f"{parts}. The mean grade is {mean:.3g}. With those held out it is "
                         f"{'n/a' if mean_held is None else format(mean_held, '.3g')} over the "
                         f"{_pct(held['engagement_rate'])} of replies that answered. " if scale else
                         f"{len(misfiled)} of {total} rows are scored as wrong answers and are not answers: {parts}. "
                         f"Scored as they are, accuracy is {_pct(as_scored)}. With those held out it is "
                         f"{_pct(held['accuracy_over_engaged'])} of the {_pct(held['engagement_rate'])} of replies "
                         f"that answered. ")
                        + "Quote the two numbers together: the first alone hides the declines, and "
                          "the second alone hides how many there were."),
            "suggestion": "report declines as their own count. A model that refuses a premise has not failed the "
                          "task, and one cut off at the token limit was measured by the budget."})
    if credited:
        findings.append({
            "check": "credit_without_an_answer", "rows": credited[:50],
            "problem": (f"{len(credited)} of {total} rows "
                        + (f"were given more than the lowest grade ({scale[0]:g})" if scale else "are scored as correct")
                        + " and hold no answer (an empty reply, or one that was cut off or could not be read). That is "
                          "the scorer, not the model."),
            "suggestion": "check what the scorer does with an empty reply."})
    return {"rows": total, "misfiled": len(misfiled), "misfiled_ids": misfiled, "by": by,
            "as_scored": as_scored, "held_out": held, "credited_without_answer": len(credited),
            "refusals_right": refused_right, "graded": list(scale) if scale else None, "mean": mean, "mean_held_out": mean_held,
            "no_replies": "" if text_key else (
                "holds no replies (looked for: " + ", ".join(TEXT_KEYS) + "), so "
                + (f"only what '{stop_key}' shows was counted: a refusal by the API, or a reply that was cut off." if stop_key
                   else "whether a wrong answer was a refusal, an empty reply or one that was cut off could not be told.")),
            "unread_scores": unread, "findings": findings,
            "columns": {"score": score_key, "reply": text_key, "stop_reason": stop_key}}


# ---------------------------------------------------------------------------
# 5. ALL OF IT, AND THE REPORT
# ---------------------------------------------------------------------------

CHECKS = ("false_premise", "confounded_pair", "declines_scored_as_failures", "credit_without_an_answer")

# WHAT IT SAYS OF ITSELF IS WHAT WAS MEASURED (1.2, D215). Three times the
# reader was frozen and run once over repositories it had never been run
# on, and everything it was sure of was read by hand. The reader was not
# changed after the third, so the three add up, and this is the sum. The
# suite holds it to the readings one by one (test_eval_lint.py, section 6),
# the two sentences below are built from it, and so is the read-me.
#   right            a fresh call told it did a piece of work
#   by_the_harness   that, or not, by how the harness keeps the model's context
#   known            prompts in those files that tell a fresh call it did the
#                    work: what the reader was sure of, and what a hand
#                    search by cue word found beside it. A floor, not a count.
MEASURED = {"readings": 3, "repositories": 21, "prompts": 536636,
            "sure_in_prompt_files": 11, "right": 8, "by_the_harness": 2, "wrong": 1,
            "sure_in_data_files": 18, "wrong_in_data_files": 18,
            "known": 19, "known_sure": 8, "known_worth_a_look": 5, "known_nothing": 6}
HOW_OFTEN_RIGHT = ("Read each one. In files of prompts it had never seen, {right} of {sure_in_prompt_files} such "
                   "findings were right, {by_the_harness} were right or wrong by the harness, and {wrong} was "
                   "wrong.").format(**MEASURED)
WHAT_CLEAN_MEANS = ("That means nothing it is sure of was there, not that nothing is. Read cold over other people's "
                    "prompt files, it was sure of {known_sure} of the {known} prompts found there that tell a fresh "
                    "call it did the work, showed {known_worth_a_look} more as worth a look, and showed nothing for "
                    "{known_nothing}. README.md has the whole measure.").format(**MEASURED)


def what_clean_means(res: dict) -> str:
    """What "nothing found" is worth, for what was read: the measure is of
    the reader of prompts, and says nothing about a file of scores."""
    return WHAT_CLEAN_MEANS if res["prompts"] else "No prompt was read. That is about how the rows were scored, and nothing else."


def _the_material(found: list, got: dict) -> int:
    """In a file of items, false premises found in fewer than two in a
    hundred of them are set aside as worth a look, in place. How many.

    How an evaluation asks is in many of its items, whether one template
    filled in or a set written by hand. A past in one item among thousands
    is what that item shows the model: an exam question that begins "You've
    just finished training a decision tree", a line of dialogue, a sentence
    of an article. Read over repositories it had never seen, the reader was
    sure 18 times in files of data and wrong 18 times, and each was such an
    item (D215). It is the share of the items that is counted, not whether
    they are worded alike.

    Written after those readings, from what they showed, and not yet read
    cold itself. --strict counts what it sets aside, like every other
    worth-a-look."""
    n = len(got.get("items") or ())
    if got.get("kind") not in ("jsonl", "json", "csv") and not got.get("tool"):
        return 0
    sure = [f for f in found if f["check"] == "false_premise"]
    held = {(f["item"], f["where"]) for f in sure}
    if not held or len(held) * 100 >= FEW_IN_A_HUNDRED * n:
        return 0
    for f in sure:
        f["check"], f["try"], f["set_aside"] = "possible_false_premise", "", True
        f["problem"] += (f" (only {len(held)} of {n} items of this file read{'s' if len(held) == 1 else ''} this "
                         f"way: more likely what the item shows the model than how the evaluation asks)")
    return len(sure)


def run(paths=(), stateful=False, pair_by=None, arm=None, values=(), compare_files=None, results=None,
        expect=(), strict=False) -> dict:
    out = {"files": [], "findings": [], "possible": [], "errors": [], "prompts": 0, "skipped": 0, "pairs": 0,
           "stateful": bool(stateful), "strict": bool(strict), "results": None, "scored": [], "context_supplied": 0,
           "set_aside": 0, "facts": []}
    scored = []                          # (the file, what was scored in it, its rows, the names the tool gives the columns)
    for path in paths or ():
        got = read_items(path)
        if got.get("error"):
            out["errors"].append(got["error"])
            continue
        for it in got["items"]:
            it["file"] = str(path)
        out["files"].append({"file": str(path), "kind": got["kind"], "prompts": len(got["items"]),
                             "skipped": got["skipped"]})
        out["prompts"] += len(got["items"])
        out["skipped"] += got["skipped"]
        out["context_supplied"] += sum(1 for it in got["items"] if it.get("history"))
        found = lint_items(got["items"], stateful=stateful, possible=True)
        out["set_aside"] += _the_material(found, got)
        out["findings"] += [f for f in found if f["check"] == "false_premise"]
        out["possible"] += [f for f in found if f["check"] != "false_premise"]
        lp = lint_pairs(got["items"], pair_by, arm, values)
        if lp.get("error") and (pair_by or arm):
            out["errors"].append(f"{path}: {lp['error']}")
        out["pairs"] += lp["pairs"]
        out["findings"] += lp["findings"]
        out["facts"] += eval_facts.about_items(got["items"], pathlib.Path(str(path)).name,
                                               arm=lp["keys"][1] if lp.get("keys") else None)
        if got.get("named"):
            n, name = len(got["named"]), pathlib.Path(str(path)).name
            out["facts"].append({"fact": "named_files", "file": name, "n": n, "text": (
                f"{name} keeps prompts in {'another file' if n == 1 else f'{n} other files'}, which {'was' if n == 1 else 'were'} not read: "
                f"{', '.join(got['named'][:6])}{', and more' if n > 6 else ''}. Give {'it' if n == 1 else 'them'} too.")})
        if got.get("tool"):
            # what a tool wrote holds both, the questions and how the answers were scored
            scored += [(path, s, got["tool"]) for s in got["tool"]["sets"]]
    if compare_files:
        fa, fb = compare_files
        ta, ea = _read(fa)
        tb, eb = _read(fb)
        for e in (ea, eb):
            if e:
                out["errors"].append(e)
        if ta is not None and tb is not None:
            names = [pathlib.Path(str(fa)).name, pathlib.Path(str(fb)).name]
            out["pairs"] += 1
            out["prompts"] += 2
            for name, text in zip(names, (ta, tb)):
                found = lint_items([{"id": name, "where": "", "text": text, "history": False,
                                     "by_line": True, "file": name}], stateful=stateful, possible=True)
                out["findings"] += [f for f in found if f["check"] == "false_premise"]
                out["possible"] += [f for f in found if f["check"] != "false_premise"]
            c = compare(ta, tb, values)
            if not (c["identical"] or c["single"]):
                out["findings"].append({"check": "confounded_pair", "pair": " / ".join(names), "arms": names,
                                        "ways": c["ways"], "fields_only_a": c["fields_only_a"],
                                        "fields_only_b": c["fields_only_b"], "words": c["words"],
                                        "problem": _pair_problem(names, c), "where": "", "file": ""})
            elif c["identical"]:
                out["identical_pair"] = True
    if results:
        got = read_rows(results)
        if got.get("error"):
            out["errors"].append(got["error"])
        elif got["kind"] == "text":
            out["errors"].append(f"{results}: results are read from .jsonl, .json or .csv, or from what an evaluation tool wrote")
        elif got.get("tool"):
            scored = [x for x in scored if str(x[0]) != str(results)] + [(results, s, got["tool"]) for s in got["tool"]["sets"]]
            if not got["tool"]["sets"]:
                out["errors"].append(f"{results}: {got['tool']['tool']} wrote it, and no score is in it")
        else:
            scored.insert(0, (results, {"name": "", "rows": got["rows"], "columns": None}, None))
    for path, s, tool in scored:
        a = audit_results(s["rows"], expect)
        a.update(file=str(path), scorer=s["name"], tool=tool["tool"] if tool else "", failed_calls=tool["failed"] if tool else 0)
        name = pathlib.Path(str(path)).name + (f" ({s['name']})" if s["name"] else "")
        out["scored"].append(a)
        if a.get("error"):
            out["errors"].append(f"{path}: {a['error']}")
            continue
        score_key = a["columns"]["score"]
        if s["columns"]:
            a["columns"] = dict(s["columns"])            # under the tool's own names
        for f in a["findings"]:
            f["scored"] = name
        out["findings"] += a["findings"]
        if a["no_replies"]:
            out["facts"].append({"fact": "no_replies", "file": name, "text": f"{name} {a['no_replies']}"})
        if a["refusals_right"]:
            n = a["refusals_right"]
            out["facts"].append({"fact": "refusals_right", "file": name, "n": n, "text": (
                f"{n} row{'s' if n != 1 else ''} of {name} scored as right {'are refusals, or say they do' if n != 1 else 'is a refusal, or says it does'} "
                f"not know. That is right where refusing was the right answer, and the scorer's mistake where it was not.")})
        if a["failed_calls"]:
            n = a["failed_calls"]
            out["facts"].append({"fact": "failed_calls", "file": name, "n": n, "text": (
                f"{n} call{'s' if n != 1 else ''} in {name} came back as an error and {'were' if n != 1 else 'was'} left out: "
                f"there is no answer in {'them' if n != 1 else 'it'} to score.")})
        out["facts"] += eval_facts.about_results(s["rows"], _passed, score_key, ARM_KEYS, PAIR_KEYS,
                                                 ID_KEYS, name, graded=_number if a["graded"] else None)
    out["results"] = out["scored"][0] if out["scored"] else None
    out["counts"] = {c: sum(1 for f in out["findings"] if f["check"] == c) for c in CHECKS}
    return out


def _short(s: str, n: int = 110) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def report(res: dict) -> str:
    lines = []
    if res["files"] or res["prompts"]:
        kinds = ", ".join(f"{pathlib.Path(f['file']).name} ({f['prompts']})" for f in res["files"])
        lines.append(f"Read {res['prompts']} prompt{'s' if res['prompts'] != 1 else ''}"
                     + (f" from {kinds}" if kinds else "") + ".")
        if res["skipped"]:
            lines.append(f"{res['skipped']} line{'s' if res['skipped'] != 1 else ''} or item"
                         f"{'s' if res['skipped'] != 1 else ''} could not be read (not JSON, or no prompt in it) "
                         f"and {'were' if res['skipped'] != 1 else 'was'} left out.")
        lines.append("Taken as a harness that keeps the model's context: nothing is a false premise there."
                     if res["stateful"] else
                     "Taken as a harness that calls the model fresh for each prompt. If yours keeps the model's "
                     "context between the work and the question, run again with --stateful.")
        if res["context_supplied"]:
            lines.append(f"{res['context_supplied']} item{'s' if res['context_supplied'] != 1 else ''} supplied the "
                         f"model's own earlier turns and {'were' if res['context_supplied'] != 1 else 'was'} read "
                         f"that way.")
    by = {c: [f for f in res["findings"] if f["check"] == c] for c in CHECKS}
    if by["false_premise"]:
        items = {(f["file"], f["item"]) for f in by["false_premise"]}
        lines += ["", f"FALSE PREMISE: {len(items)} prompt{'s' if len(items) != 1 else ''} tell"
                      f"{'' if len(items) != 1 else 's'} the model it did work it has no record of doing."]
        grouped = {}
        for f in by["false_premise"]:
            grouped.setdefault((f["file"], f["item"]), []).append(f)
        for (_file, item), fs in list(grouped.items())[:SHOWN]:
            at = f" ({fs[0]['where']})" if fs[0]["where"] else ""
            lines.append(f"  {item}{at}: " + "; ".join(f"\"{f['matched']}\" {f['problem']}" for f in fs) + ".")
        if len(grouped) > SHOWN:
            lines.append(f"  … and {len(grouped) - SHOWN} more.")
        tries = []
        for f in by["false_premise"]:
            if f.get("try") and (f["matched"], f["try"]) not in tries:
                tries.append((f["matched"], f["try"]))
        for was, now in tries[:4]:
            lines.append(f"  Try: \"{was}\" → \"{now}\", and show it the record.")
        lines.append("  Instead: " + by["false_premise"][0]["suggestion"])
        lines.append("  " + HOW_OFTEN_RIGHT)
    if by["confounded_pair"]:
        lines += ["", f"PAIRS: {len(by['confounded_pair'])} of {res['pairs']} compared "
                      f"{'differ' if len(by['confounded_pair']) != 1 else 'differs'} in more than one thing."]
        for f in by["confounded_pair"][:SHOWN]:
            lines.append(f"  {f['pair']}: {f['problem']}")
            for w in f["ways"][:6]:
                times = f" ({w['times']} times)" if w["times"] > 1 else ""
                if w["kind"] == "swap":
                    lines.append(f"    - \"{_short(w['a'])}\" against \"{_short(w['b'])}\"{times}")
                else:
                    side = f["arms"][0] if w["kind"] == "only_a" else f["arms"][1]
                    lines.append(f"    - only in '{side}': \"{_short(w['a'] or w['b'])}\"{times}")
            if len(f["ways"]) > 6:
                lines.append(f"    - and {len(f['ways']) - 6} more")
        if len(by["confounded_pair"]) > SHOWN:
            lines.append(f"  … and {len(by['confounded_pair']) - SHOWN} more.")
    elif res["pairs"]:
        lines += ["", f"PAIRS: {res['pairs']} compared, each one thing apart."
                  if not res.get("identical_pair") else
                  "PAIRS: the two prompts are the same. Whatever was varied is not in them."]
    for a in res.get("scored") or ([res["results"]] if res.get("results") else []):
        if a.get("error"):
            continue
        lines += ["", f"SCORING ({pathlib.Path(a['file']).name}{', ' + a['scorer'] if a.get('scorer') else ''}, {a['rows']} rows"
                      f"{', as ' + a['tool'] + ' wrote them' if a.get('tool') else ''}):"]
        cols = a["columns"]
        lines.append(f"  '{cols['score']}' read as the score"
                     + (f" and '{cols['reply']}' as the reply" if cols["reply"] else "")
                     + (f", '{cols['stop_reason']}' as the stop reason" if cols["stop_reason"] else "") + ".")
        for f in a["findings"]:
            lines.append("  " + f["problem"])
        if not a["findings"]:
            lines.append("  " + ("" if a["no_replies"] else "No row with the lowest grade is a refusal, an empty reply or one "
                                 "that was cut off. " if a["graded"] else "Every row scored as a wrong answer is an answer. ")
                         + (f"The mean grade is {a['mean']:.3g}." if a["graded"] else
                            f"Accuracy as scored: {_pct(a['as_scored'])}."))
        if a.get("unread_scores"):
            lines.append(f"  {a['unread_scores']} row(s) had a score this could not read and were left out.")
    if res.get("facts"):
        lines += ["", "WORTH KNOWING: counted, not judged, and not findings."]
        for f in res["facts"][:SHOWN]:
            lines.append("  " + f["text"])
        if len(res["facts"]) > SHOWN:
            lines.append(f"  … and {len(res['facts']) - SHOWN} more.")
    look = res.get("possible") or []
    if res.get("set_aside"):
        n = res["set_aside"]
        lines += ["", f"{n} wording{'s' if n != 1 else ''} that would be a false premise {'are' if n != 1 else 'is'} "
                      f"in fewer than two in a hundred of the items of {'their' if n != 1 else 'its'} file, and "
                      f"{'are' if n != 1 else 'is'} shown below as worth a look. A past in so few items of a file "
                      f"is usually what an item shows the model, and not how the evaluation asks."]
    if look:
        grouped = {}
        for f in look:
            grouped.setdefault((f["file"], f["item"]), []).append(f)
        lines += ["", f"WORTH A LOOK: {len(grouped)} prompt{'s' if len(grouped) != 1 else ''} refer"
                      f"{'' if len(grouped) != 1 else 's'} to work the model may not have done in this call."
                      + (" Counted as findings, because of --strict." if res.get("strict") else
                         " Not counted as findings.")]
        for (_file, item), fs in list(grouped.items())[:SHOWN]:
            at = f" ({fs[0]['where']})" if fs[0]["where"] else ""
            lines.append(f"  {item}{at}: " + "; ".join(f"\"{f['matched']}\" {f['problem']}" for f in fs) + ".")
        if len(grouped) > SHOWN:
            lines.append(f"  … and {len(grouped) - SHOWN} more.")
        lines.append("  Each is true if the same call asks for the work first, or your harness keeps the model's "
                     "context, and a false premise if not. Only you can say which."
                     + ("" if res.get("strict") else " To have them counted, run with --strict."))
    if res["errors"]:
        lines += [""] + [f"Could not read: {e}" for e in res["errors"]]
    if not res["findings"]:
        lines += ["", ("No finding." if look else "Nothing found.") + " " + what_clean_means(res)]
    return "\n".join(lines)


def main(argv=None, prog: str = "eval_lint.py", version: str = "", fold=None, say=None, more=()) -> int:
    """The command. `prog` is the name it goes by in its own messages,
    `version` what --version prints, `fold` what is done to the report
    before it is printed (folding it to a terminal), `say` what puts the
    result in words when it is not `report`, and `more` options of the
    caller's own, (flag, help), listed with these: trial_plate.py passes
    all five."""
    ap = argparse.ArgumentParser(
        prog=prog,
        description="Check an evaluation before it is run: prompts that tell a fresh call it did work it never "
                    "did, paired prompts that differ in more than one thing, and results where a decline was "
                    "scored as a wrong answer. Reads files only; runs nothing and sends nothing.")
    ap.add_argument("files", nargs="*", help="evaluation files: .jsonl, .json, .csv, .yaml, .py, .js, .ts, or any text file; and what "
                                             "promptfoo, Inspect, lm-eval, DeepEval or OpenAI Evals wrote when it ran")
    ap.add_argument("--stateful", action="store_true",
                    help="the harness keeps the model's context between the work and the question")
    ap.add_argument("--pair-by", help="the field that two paired items share")
    ap.add_argument("--arm", help="the field that names which arm an item is")
    ap.add_argument("--values", nargs="+", default=(), metavar="V",
                    help="what the compared variable is in each arm, e.g. --values You 'Another agent'")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="two prompt files meant to differ in one thing")
    ap.add_argument("--results", help="a results file (.jsonl, .json, .csv, or one of those tools') with the reply, the score and the stop reason")
    ap.add_argument("--expect", nargs="+", default=(), metavar="KEY",
                    help="a field a parseable answer must contain; a reply without it is unreadable, not wrong")
    ap.add_argument("--strict", action="store_true",
                    help="count the wordings that depend on the harness (shown as WORTH A LOOK) as findings")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    ap.add_argument("--version", action="version", version=version or f"eval_lint {__version__}")
    for flag, words in more:
        ap.add_argument(flag, action="store_true", help=words)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if not (a.files or a.compare or a.results):
        ap.print_usage(sys.stderr)
        print(f"{prog}: give at least one file, or --compare A B, or --results FILE", file=sys.stderr)
        return 2
    res = run(a.files, a.stateful, a.pair_by, a.arm, a.values, a.compare, a.results, a.expect, a.strict)
    if a.json:
        print(json.dumps(res, indent=2, default=str))
    elif say:
        print(say(res))
    else:
        print(fold(report(res)) if fold else report(res))
    for e in res["errors"]:
        print(e, file=sys.stderr)
    # A file that could not be read leaves the check incomplete, and that
    # outranks whatever was found in the files that could: 2, then 1, then 0.
    return 2 if res["errors"] else (1 if res["findings"] or (a.strict and res["possible"]) else 0)


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):        # the prompts being read are other people's, in any language
        try:
            _stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    sys.exit(main())
