# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
eval_tools.py — evaluations as other tools write them: their results, and prompts in YAML and JavaScript.

Most evaluations are not a list of items in a file. They are a config for a
tool, and what the tool wrote when it ran. This reads both for eval_lint.py,
so that a person can point Trial Plate at what they already have.

RESULTS, learned by running each tool once, with a stand-in model on the same
computer, and reading what it wrote (31 December 2026):

  promptfoo 0.128.0       eval -o results.json, or results.jsonl
  Inspect 0.3.299         logs/*.eval, and the same with --log-format json
  lm-eval 0.4.13          --log_samples: samples_<task>_<time>.jsonl
  DeepEval 4.3.7          test_run_<time>.json, in DEEPEVAL_RESULTS_FOLDER
  OpenAI Evals 3.0.1      the log of a run, --record_path log.jsonl

A file is known by what is in it, not by its name. Each gives the prompts the
model was sent, and one set of rows for each thing that was scored: the
reply, why it stopped where the tool keeps that, and the score.

PROMPTS IN SOURCE. A YAML file is read for the strings that sit where these
tools keep prompts (promptfoo's `prompts` and `vars`, lm-eval's `doc_to_text`,
the `messages` of a GitHub `.prompt.yml`), and a .js, .ts, .jsx, .tsx, .mjs or
.cjs file for strings under a name that says prompt, or long enough to be one.
Neither is run. A file that a config names is not opened: name it too.

What it cannot read it says so, and it never guesses at half a file.
"""
from __future__ import annotations

import io
import json
import pathlib
import re
import zipfile

MAX_SAMPLE = 32 * 1024 * 1024             # one sample of an Inspect log, unpacked
MAX_LOG = 512 * 1024 * 1024               # all of them


class NotThis(ValueError):
    """The file is one of these tools', and this cannot read it: why."""


# ---------------------------------------------------------------------------
# 1. WHAT EACH TOOL WROTE
# ---------------------------------------------------------------------------

def _words(v) -> str:
    """A reply or a turn as text, however it is wrapped."""
    if isinstance(v, str):
        return v
    if v is None:
        return ""
    if isinstance(v, list):
        return "\n".join(x for x in (_words(i) for i in v) if x)
    if isinstance(v, dict):
        for k in ("text", "content", "value"):
            if k in v:
                return _words(v[k])
    return json.dumps(v)


def _asked(turns) -> tuple:
    """(what the model is told, whether earlier turns of its own are in
    it): a list of turns, up to its last answer."""
    turns = [t for t in turns or [] if isinstance(t, dict)]
    last = max((i for i, t in enumerate(turns) if str(t.get("role")) in ("user", "tool")), default=len(turns) - 1)
    told = [_words(t.get("content")) for t in turns[:last + 1] if str(t.get("role")) != "assistant"]
    return "\n".join(x for x in told if x.strip()), any(str(t.get("role")) == "assistant" for t in turns[:last])


def _prompt(v) -> tuple:
    """The same for a prompt that is either text or a chat, kept as text."""
    if isinstance(v, list) and len(v) == 1 and isinstance(v[0], str):
        v = v[0]
    if isinstance(v, str):
        try:                                             # parsed, and never guessed at from how it begins
            turns = json.loads(v)
        except ValueError:
            turns = None
        if isinstance(turns, list) and turns and all(isinstance(t, dict) and "role" in t for t in turns):
            v = turns
    return _asked(v) if isinstance(v, list) else (_words(v), False)


def _item(ident, where, text, history=False) -> dict:
    return {"id": str(ident), "where": where, "text": text, "history": history, "raw": None}


def _once(items) -> list:
    """The items, each wording once: a template filled in for every row is
    one thing to read and not a hundred."""
    seen, out = set(), []
    for it in items:
        key = re.sub(r"\s+", " ", it["text"]).strip()
        if key and key not in seen:
            seen.add(key)
            out.append(it)
    return out


def _promptfoo(results, prompts=()) -> dict:
    """Its templates, the values put into them, and one row for each answer.
    `success` is every assertion holding. A call that failed is no answer."""
    items = [_item(_short(p.get("label") or f"prompt {n}"), f"prompt {n}", *_prompt(p.get("raw"))) for n, p in enumerate(prompts, 1) if isinstance(p, dict)]
    rows, failed = [], 0
    for r in results:
        p = r.get("prompt") if isinstance(r.get("prompt"), dict) else {"raw": r["prompt"]} if isinstance(r.get("prompt"), str) else {}
        if not prompts:
            items.append(_item(_short(p.get("label") or "prompt"), f"prompt {(r.get('promptIdx') or 0) + 1}", *_prompt(p.get("label") if "{{" in str(p.get("label")) else p.get("raw"))))
        test = (r.get("testIdx") if isinstance(r.get("testIdx"), int) else len(rows)) + 1
        for name, value in (r.get("vars") or {}).items() if isinstance(r.get("vars"), dict) else ():
            if isinstance(value, str):
                items.append(_item(f"test {test}, {name}", f"test {test}", value))
        a = r.get("response") if isinstance(r.get("response"), dict) else {}
        if (r.get("error") or a.get("error")) and not a.get("output"):
            if r.get("failureReason") != 1:              # 1 is an assertion that did not hold
                failed += 1
                continue
        label = str(p.get("label") or f"prompt {(r.get('promptIdx') or 0) + 1}")
        who = (r.get("provider") or {}).get("label") or (r.get("provider") or {}).get("id") if isinstance(r.get("provider"), dict) else r.get("provider")
        rows.append({"id": f"test {test}, {_short(label)}", "pair_id": f"{test}/{who or ''}", "arm": _short(label), "model": str(who or ""),
                     "response": _words(a.get("output")), "stop_reason": str(a.get("finishReason") or ""), "passed": r.get("success")})
    return {"tool": "promptfoo", "items": _once(items), "failed": failed,
            "sets": [{"name": "", "rows": rows, "columns": {"score": "success", "reply": "response.output", "stop_reason": "response.finishReason"}}]}


def _short(s, n=60) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def _inspect(samples, plan=None) -> dict:
    """One row for each sample and scorer. C and I are right and wrong, P is
    half of each. A sample that ended in an error was not scored."""
    items, sets, failed = [], {}, 0
    for s in samples:
        if not isinstance(s, dict):
            continue
        ident = str(s.get("id")) + (f" (epoch {s['epoch']})" if isinstance(s.get("epoch"), int) and s["epoch"] > 1 else "")
        turns = [t for t in s.get("messages") or [] if isinstance(t, dict)]
        for t in turns:                                  # what every sample is told is one item, and comes first
            if t.get("role") == "system":
                items.append(_item("the system message", "", _words(t.get("content"))))
        given = s.get("input")
        text, history = _asked(given) if isinstance(given, list) else (_words(given), False)
        # what the solver made of it, where that is not what the dataset says: a template round the question
        sent = next((_words(t.get("content")) for t in turns if t.get("role") == "user"), "")
        items.append(_item(ident, "", sent if sent and text not in ("", sent) and text in sent else text, history))
        if s.get("error") and not s.get("scores"):
            failed += 1
        out = s.get("output") if isinstance(s.get("output"), dict) else {}
        first = next((c for c in out.get("choices") or [] if isinstance(c, dict)), {})
        reply = out.get("completion") if isinstance(out.get("completion"), str) else _words((first.get("message") or {}).get("content"))
        for name, got in (s.get("scores") or {}).items():
            value = got.get("value") if isinstance(got, dict) else got
            for part, v in (value.items() if isinstance(value, dict) else (("", value),)):
                if isinstance(v, (list, dict)) or v is None:
                    continue
                v = {"C": 1.0, "P": 0.5, "I": 0.0, "N": 0.0}.get(v, v) if isinstance(v, str) else v
                sets.setdefault(f"{name}.{part}" if part else name, []).append(
                    {"id": ident, "response": reply, "stop_reason": str(first.get("stop_reason") or ""), "score": v})
    return {"tool": "Inspect", "items": _once(sorted(items, key=lambda i: i["id"] != "the system message")), "failed": failed,
            "sets": [{"name": n, "rows": rows, "columns": {"score": f"scores.{n}.value", "reply": "output.completion", "stop_reason": "output.choices[0].stop_reason"}}
                     for n, rows in sets.items()]}


def _member(z: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    """One file of an Inspect log. It is packed with zstd, which Python's own
    zipfile reads from 3.14 on: before that, the packed bytes are taken from
    where the archive says they are."""
    if info.file_size > MAX_SAMPLE:
        raise NotThis(f"{info.filename} is larger than {MAX_SAMPLE // (1024 * 1024)} MB")
    if info.compress_type != 93:
        return z.read(info)
    import zstd_min
    z.fp.seek(info.header_offset)
    head = z.fp.read(30)
    if head[:4] != b"PK\x03\x04":
        raise NotThis("the archive is damaged")
    z.fp.seek(info.header_offset + 30 + int.from_bytes(head[26:28], "little") + int.from_bytes(head[28:30], "little"))
    packed = z.fp.read(info.compress_size)
    try:
        from compression import zstd                     # Python 3.14 and later
        return zstd.decompress(packed)
    except ImportError:
        return zstd_min.decompress(packed, limit=MAX_SAMPLE)


def _inspect_log(raw: bytes) -> dict | None:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            files = [i for i in z.infolist() if i.filename.startswith("samples/") and i.filename.endswith(".json")]
            if not files and not {"header.json", "_journal/start.json"} & set(z.namelist()):
                return None
            if not files:
                raise NotThis("no sample is in this log")
            if sum(i.file_size for i in files) > MAX_LOG:
                raise NotThis(f"its samples are more than {MAX_LOG // (1024 * 1024)} MB")
            return _inspect([json.loads(_member(z, i).decode("utf-8", "replace")) for i in files])
    except (zipfile.BadZipFile, ValueError, OSError, KeyError) as e:
        if isinstance(e, NotThis):
            raise
        raise NotThis(f"this Inspect log could not be unpacked ({type(e).__name__}: {e})")


def _lm_eval(rows) -> dict:
    """One set for each metric it names. A question whose answer is picked
    by likelihood has no reply, and it keeps no reason for stopping."""
    items, sets = [], {}
    for n, r in enumerate(rows, 1):
        args = r.get("arguments")
        first = args.get("gen_args_0") if isinstance(args, dict) else args[0] if isinstance(args, list) and args else None
        told = first.get("arg_0") if isinstance(first, dict) else first[0] if isinstance(first, list) and first else first
        ident = f"doc {r.get('doc_id')}"
        items.append(_item(ident, f"line {n}", *_prompt(told)))
        one = r.get("resps")
        while isinstance(one, list) and one and not isinstance(one[0], (int, float, bool)):
            one = one[0]
        for m in r.get("metrics") or []:
            if isinstance(r.get(m), (int, float, bool)):
                sets.setdefault(m, []).append({"id": ident, **({"response": one} if isinstance(one, str) else {}), "score": r[m]})
    return {"tool": "lm-eval", "items": _once(items), "failed": 0,
            "sets": [{"name": m, "rows": got, "columns": {"score": m, "reply": "resps" if any("response" in x for x in got) else None, "stop_reason": None}}
                     for m, got in sets.items()]}


def _deepeval(cases) -> dict:
    items, rows = [], []
    for n, c in enumerate(cases, 1):
        ident = str(c.get("name") or f"test {n}")
        items.append(_item(ident, f"test {n}", _words(c.get("input"))))
        if isinstance(c.get("success"), bool):
            rows.append({"id": ident, "response": _words(c.get("actualOutput")), "passed": c["success"]})
    return {"tool": "DeepEval", "items": _once(items), "failed": 0,
            "sets": [{"name": "", "rows": rows, "columns": {"score": "success", "reply": "actualOutput", "stop_reason": None}}] if rows else []}


def _openai_evals(events) -> dict:
    """The log of one run: what was sent and what came back in `sampling`,
    and whether it was right in `match`, tied by the sample's id."""
    items, said, right = [], {}, []
    for e in events:
        d, ident = e.get("data") if isinstance(e.get("data"), dict) else {}, str(e.get("sample_id"))
        if e.get("type") == "sampling":
            items.append(_item(ident, "", *_prompt(d.get("prompt"))))
            said[ident] = _words(d.get("sampled"))
        elif e.get("type") == "match" and isinstance(d.get("correct"), bool):
            right.append((ident, d["correct"], _words(d.get("sampled") or d.get("picked"))))
    rows = [{"id": i, "response": said.get(i, other), "passed": ok} for i, ok, other in right]
    return {"tool": "OpenAI Evals", "items": _once(items), "failed": 0,
            "sets": [{"name": "", "rows": rows, "columns": {"score": "match.correct", "reply": "sampling.sampled", "stop_reason": None}}] if rows else []}


def of_tool(raw: bytes, suffix: str = "") -> dict | None:
    """What one of these tools wrote, as {"tool", "items", "sets": [{"name",
    "rows", "columns"}], "failed": calls that came back as an error}, or None
    when this is not a file of theirs. Raises NotThis when it is, and cannot
    be read."""
    if raw[:4] == b"PK\x03\x04":
        return _inspect_log(raw)
    head = raw[:4096].lstrip()
    if head[:1] != b"{":
        return None
    text = raw.decode("utf-8", "replace")
    lines = None
    try:
        whole = json.loads(text)
    except ValueError:
        whole, lines = None, []
        for x in text.splitlines():
            if x.strip():
                try:
                    lines.append(json.loads(x))
                except ValueError:
                    return None                          # not one of theirs, or not whole: the plain reader says which
        lines = [x for x in lines if isinstance(x, dict)]
    if lines is None and isinstance(whole, dict):
        got = whole.get("results")
        if isinstance(got, dict) and isinstance(got.get("results"), list) and ("evalId" in whole or "version" in got):
            return _promptfoo([r for r in got["results"] if isinstance(r, dict)], got.get("prompts") or ())
        if isinstance(whole.get("eval"), dict) and "status" in whole and ("samples" in whole or "plan" in whole):
            if not whole.get("samples"):
                raise NotThis("no sample is in this log")
            return _inspect(whole["samples"])
        if isinstance(whole.get("testCases"), list) and ("metricsScores" in whole or "conversationalTestCases" in whole):
            return _deepeval([c for c in whole["testCases"] if isinstance(c, dict)])
        if "lm_eval_version" in whole and "configs" in whole:
            raise NotThis("this is lm-eval's summary, which has no question and no answer in it. Run it with --log_samples and give the samples_….jsonl file")
        lines = [whole]                                  # a log of one line
    if not lines:
        return None
    one = lines[0]
    if isinstance(one.get("spec"), dict) and "completion_fns" in one["spec"]:
        return _openai_evals(lines)
    if all("doc_id" in x and "arguments" in x and "resps" in x for x in lines):
        return _lm_eval(lines)
    if all(isinstance(x.get("prompt"), dict) and "promptIdx" in x and "success" in x for x in lines):
        return _promptfoo(lines)
    return None


# ---------------------------------------------------------------------------
# 2. PROMPTS IN YAML
# ---------------------------------------------------------------------------

class _Str(str):
    line = 0


def _at(text: str, line: int) -> _Str:
    s = _Str(text)
    s.line = line
    return s


_KEY = re.compile(r"""(?:"((?:[^"\\]|\\.)*)"|'((?:[^']|'')*)'|([^\s#\-\[\]{},&*!|>'"%@`?:][^#]*?|[-?:][^\s#][^#]*?))\s*:(?=\s|$)""")
_MARKS = re.compile(r"(?:[&!][^\s]*(?:\s+|$))+")              # a tag or an anchor, in front of what it is for
_ESC = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"', "/": "/", "b": "\b", "e": "\x1b", "a": "\a", "f": "\f", "v": "\v", " ": " ", "N": "\x85", "_": "\xa0"}


class _Yaml:
    """Enough of YAML to find the strings in the files these tools read: maps
    and lists in either style, all five ways of writing a string, comments,
    and several documents in a file. A tag, an anchor or an alias is passed
    over. Raises NotThis for what it cannot follow, with the line."""

    def __init__(self, text: str):
        self.lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self.i = 0

    def stop(self, why):
        raise NotThis(f"line {self.i + 1}: {why}")

    def skip(self):
        while self.i < len(self.lines) and (not self.lines[self.i].strip() or self.lines[self.i].lstrip().startswith("#")):
            self.i += 1

    def documents(self) -> list:
        out = []
        while True:
            self.skip()
            if self.i >= len(self.lines):
                return out
            if re.match(r"---(\s|$)|\.\.\.\s*$|%", self.lines[self.i]):
                rest = self.lines[self.i][3:].strip() if self.lines[self.i].startswith("---") else ""
                if rest and not rest.startswith("#"):
                    self.lines[self.i] = "   " + self.lines[self.i][3:]
                else:
                    self.i += 1
                    continue
            before = self.i
            out.append(self.block(len(self.lines[self.i]) - len(self.lines[self.i].lstrip())))
            if self.i == before:
                self.stop("this could not be followed")

    def end(self) -> bool:
        return self.i >= len(self.lines) or bool(re.match(r"(?:---|\.\.\.)(\s|$)", self.lines[self.i]))

    def block(self, indent: int, parent: int = -1):
        """The node that starts on this line, at this column, inside one
        that is at `parent`: a string goes on for as long as its lines are
        further in than that."""
        self.skip()
        if self.end():
            return None
        body = self.lines[self.i][indent:]
        if re.match(r"-(\s|$)", body):
            return self.sequence(indent)
        bare = _MARKS.sub("", body, count=1) if body[:1] in "&!" else body
        if not bare.strip():                             # on a line of their own: what they are for comes next
            self.i += 1
            self.skip()
            deep = 0 if self.end() else len(self.lines[self.i]) - len(self.lines[self.i].lstrip())
            return None if self.end() or deep <= parent else self.block(deep, parent)
        if _KEY.match(bare) or body.startswith("? "):
            return self.mapping(indent)
        return self.value(bare, parent, self.i)

    def sequence(self, indent: int) -> list:
        out = []
        while True:
            self.skip()
            if self.end():
                return out
            line = self.lines[self.i]
            at = len(line) - len(line.lstrip())
            if at != indent or not re.match(r"-(\s|$)", line[at:]):
                if at > indent:
                    self.stop("this line is further in than the list it is in")
                return out
            rest = line[at + 1:]
            if not rest.strip() or rest.strip().startswith("#"):
                self.i += 1
                self.skip()
                deeper = not self.end() and len(self.lines[self.i]) - len(self.lines[self.i].lstrip()) > indent
                out.append(self.block(len(self.lines[self.i]) - len(self.lines[self.i].lstrip()), indent) if deeper else None)
                continue
            col = at + 1 + len(rest) - len(rest.lstrip())
            self.lines[self.i] = " " * col + line[col:]
            out.append(self.block(col, indent))

    def mapping(self, indent: int) -> dict:
        out = {}
        while True:
            self.skip()
            if self.end():
                return out
            line = self.lines[self.i]
            at = len(line) - len(line.lstrip())
            if at < indent or at == indent and re.match(r"-(\s|$)", line[at:]):
                return out
            body = _MARKS.sub("", line[at:], count=1) if line[at] in "&!" else line[at:]
            if at > indent or body.startswith("? "):
                self.stop("this line does not belong to the map above it")
            m = _KEY.match(body)
            if not m:
                self.stop("a key was expected here")
            key = m.group(3)
            if m.group(1) is not None:                   # in quotes, with what quotes allow
                key = re.sub(r"\\(.)", lambda e: _ESC.get(e.group(1), e.group(1)), m.group(1))
            elif m.group(2) is not None:
                key = m.group(2).replace("''", "'")
            rest = body[m.end():]
            here = self.i
            plain = re.sub(r"^\s*(?:[&!][^\s]*(?:\s+|$))+", "", rest)
            if plain.strip() and not plain.strip().startswith("#"):
                out[str(key).strip()] = self.value(plain.lstrip(), indent, here)
                continue
            self.i += 1
            self.skip()
            if self.end():
                out[str(key).strip()] = None
                return out
            nxt = self.lines[self.i]
            col = len(nxt) - len(nxt.lstrip())
            out[str(key).strip()] = self.block(col, indent) if col > indent or col == indent and re.match(r"-(\s|$)", nxt[col:]) else None

    def value(self, text: str, indent: int, line: int):
        """A scalar, or a map or a list on one line (or more)."""
        c = text[:1]
        if re.match(r"[|>][-+0-9]*\s*(?:#.*)?$", text):
            return self.literal(text, indent)
        if c in ("'", '"'):
            return self.quoted(text, line)
        if c in "[{":
            return self.flow(text)
        # a plain scalar, and the lines further in that carry it on
        got, blank = re.split(r"\s#", text, maxsplit=1)[0].strip(), 0
        self.i += 1
        while not self.end():
            nxt = self.lines[self.i]
            if not nxt.strip():
                self.i, blank = self.i + 1, blank + 1
                continue
            at = len(nxt) - len(nxt.lstrip())
            if at <= indent or nxt.lstrip().startswith("#"):
                break
            got += ("\n" * blank or " ") + re.split(r"\s#", nxt, maxsplit=1)[0].strip()
            self.i, blank = self.i + 1, 0
        return _at(got, line + 1)

    def literal(self, head: str, indent: int) -> str:
        fold, step = head[0] == ">", re.search(r"[1-9]", head)
        self.i += 1
        first, got, col = self.i + 1, [], indent + int(step.group(0)) if step else None
        while self.i < len(self.lines):
            nxt = self.lines[self.i]
            at = len(nxt) - len(nxt.lstrip())
            if nxt.strip():
                if at <= indent or col is not None and at < col:
                    break
                col = at if col is None else col
            got.append(nxt[col or 0:] if nxt.strip() else "")
            self.i += 1
        while got and not got[-1]:
            got.pop()
        text = "\n".join(got)
        # folded: a line break is a space and an empty line is a break, except round a line that is further in
        return _at(re.sub(r"(?m)(^[^ \n][^\n]*)\n(\n*)(?=[^ \n])", lambda m: m.group(1) + (m.group(2) or " "), text) if fold else text, first)

    def quoted(self, text: str, line: int) -> str:
        q, out, j, typed = text[0], [], 1, 0             # `typed`: how much of it was written as an escape, and is kept
        while True:
            glued = False
            while j < len(text):
                ch = text[j]
                if q == '"' and text[j:] == "\\":
                    glued, j = True, j + 1               # the line break after it is not one
                    continue
                if q == '"' and ch == "\\" and j + 1 < len(text):
                    n = {"x": 2, "u": 4, "U": 8}.get(text[j + 1])
                    if n:
                        try:
                            out.append(chr(int(text[j + 2:j + 2 + n], 16)))
                        except (ValueError, OverflowError):
                            self.stop("an escape in this string could not be read")
                        j += 2 + n
                    else:
                        out.append(_ESC.get(text[j + 1], text[j + 1]))
                        j += 2
                    typed = len(out)
                    continue
                if ch == q:
                    if q == "'" and text[j + 1:j + 2] == "'":
                        out.append("'")
                        j += 2
                        continue
                    self.i += 1
                    self.after = text[j + 1:]
                    return _at("".join(out), line + 1)
                out.append(ch)
                j += 1
            blank = 0                                    # it goes on: a line break in it is a space, and an empty line a break
            while True:
                self.i += 1
                if self.i >= len(self.lines):
                    self.stop("a quoted string does not end")
                if self.lines[self.i].strip():
                    break
                blank += 1
            text, j = self.lines[self.i].strip(), 0
            if not glued:
                while len(out) > typed and out[-1] in " \t":
                    out.pop()
            out.append("\n" * blank if blank else "" if glued else " ")

    def flow(self, text: str):
        """[a, "b", {c: d}], over as many lines as it takes."""
        self.text, self.p = text, 0
        got = self._flow()
        self.i += 1
        return got

    def _more(self, over=" ,"):
        while True:
            while self.p < len(self.text) and self.text[self.p] in over:
                self.p += 1
            if self.p < len(self.text) and self.text[self.p] != "#":
                return
            self.i += 1
            if self.i >= len(self.lines):
                self.stop("a list or a map on one line does not end")
            self.text, self.p = self.lines[self.i], 0

    def _flow(self):
        self._more()
        c = self.text[self.p]
        if c in "[{":
            self.p += 1
            out = [] if c == "[" else {}
            while True:
                self._more()
                if self.text[self.p] == ("]" if c == "[" else "}"):
                    self.p += 1
                    return out
                a = self._flow()
                while self.p < len(self.text) and self.text[self.p] == " ":
                    self.p += 1
                if self.text[self.p:self.p + 1] == ":":
                    self.p += 1
                    self._more(" ")
                    b = None if self.text[self.p] in ",]}" else self._flow()
                    if isinstance(out, dict):
                        out[str(a)] = b
                    else:
                        out.append({str(a): b})
                elif isinstance(out, list):
                    out.append(a)
        if c in "'\"":
            here, start = self.i, self.text[self.p:]
            got = self.quoted(start, here)
            self.i -= 1
            self.text, self.p = self.after, 0
            return got
        m = re.compile(r"(?:[^,\[\]{}:#]|:(?![\s,\[\]{}]|$)|(?<!\s)#)+").match(self.text, self.p)
        if not m:
            self.stop("this could not be followed")
        self.p = m.end()
        return _at(_MARKS.sub("", m.group(0), count=1).strip() if c in "&!" else m.group(0).strip(), self.i + 1)


def yaml_documents(text: str) -> list:
    """The documents in a YAML file, each string with the line it starts on
    (`.line`). Every other scalar is a string too: `true` is "true"."""
    return _Yaml(text).documents()


_IN_YAML = re.compile(r"prompt|template|instruction|question|system|query|^doc_to_text$|^rubric", re.I)
_NOT_A_PROMPT = re.compile(r"^(?:file|https?|exec|python|package|huggingface|langfuse|portkey)://|^[\w./*-]+\.(?:txt|md|json|jsonl|ya?ml|csv|py|js|ts|mjs|cjs|j2)$")


def yaml_items(text: str, elsewhere=None, all_prompts=False) -> list:
    """The prompts in a YAML file, as items. A string is one when the key it
    is under, or a list it is in, is named for one; when it is what a turn
    says; or when it is a value a test puts into a prompt. In a file of
    prompts (is_all_prompts) any long one is. Given a list as `elsewhere`,
    the files it names as holding prompts are added to it."""
    out = []

    def add(name, s, history=False):
        s = s if isinstance(s, str) else ""
        if len(s.strip()) >= 12 and not _NOT_A_PROMPT.search(s.strip()):
            out.append({**_item(name, f"line {getattr(s, 'line', 0)}", str(s), history), "line0": getattr(s, "line", 0) or None})

    def go(node, name, prompty):
        if isinstance(node, str):
            m = re.match(r"(file://)?(\S+\.(?:txt|md|json|jsonl|ya?ml|csv|j2|py|js|ts|mjs|cjs))$", node.strip())
            if m and elsewhere is not None and (m.group(1) and (prompty or name.startswith("prompts")) or re.fullmatch(r"prompts?(?: \d+)?(?: raw)?", name)) and m.group(2) not in elsewhere:
                elsewhere.append(m.group(2))
            if prompty or all_prompts and len(node.strip()) >= FROM_A_FILE_OF_THEM and not one_word(node) and not ABOUT_ONE.match(name.split(" ")[-1]):
                add(name, node)
        elif isinstance(node, list):
            if node and all(isinstance(t, dict) and isinstance(t.get("content"), str) and "role" in t for t in node):
                told, history = _asked(node)
                first = next((t["content"] for t in node if t.get("role") != "assistant"), None)
                if first is not None:
                    add(name, _at(told, getattr(first, "line", 0)), history)
                return
            for n, x in enumerate(node, 1):
                go(x, f"{name} {n}".strip(), prompty)
        elif isinstance(node, dict):
            harness = "doc_to_text" in node              # lm-eval puts `description` in front of every question
            for k, v in node.items():
                asks = k in ("vars", "testData") or bool(_IN_YAML.search(k)) or harness and k == "description"
                inner = asks and k not in ("promptId", "prompt_id") or prompty and (k in ("raw", "content", "text", "prefix", "suffix") or name.split(" ")[-1:] == ["vars"] or "vars" in name or "testData" in name)
                go(v, f"{name} {k}".strip() if name else str(k), inner)
    for doc in yaml_documents(text):
        go(doc, "", False)
    return out


# ---------------------------------------------------------------------------
# 3. PROMPTS IN JAVASCRIPT AND TYPESCRIPT
# ---------------------------------------------------------------------------

JS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
# A name that says it holds a prompt; and a key that says something about one, in an object of prompts. For Python too.
NAMED_FOR_ONE = re.compile(r"prompt|template|instruction|question|(?:human|user|chat)_?message|(?<!file)(?<!file_)(?<!eco)(?<!sub)system|query(?!_?(?:selector|snapshot|string|params?|key|id))", re.I)
ABOUT_ONE = re.compile(r"^(?:id|key|name|label|title|description|type|kind|role|model|provider|url|href|src|path|file|filename|version|className|placeholder|alt|tag|tags|category|error|comment|note|help|hint)$", re.I)


def is_all_prompts(path) -> bool:
    """Whether a file's own name, or its folder's, says that prompts are what
    is in it: prompts.py, judge_prompt.ts, prompts/review.yaml. What is in
    such a file needs no name of its own to be one."""
    p = pathlib.Path(str(path))
    return bool(re.search(r"prompt|instruction|(?:^|[_-])templates?$", p.name.split(".")[0], re.I) or re.search(r"^(?:prompts?|prompt[_-]?templates?|instructions?)$", p.parent.name, re.I))


FROM_A_FILE_OF_THEM = 60                  # ...when it is as long as this


def one_word(text: str) -> bool:
    """A path, an address, a key: long enough for a prompt and not one."""
    return re.fullmatch(r"[!-~]+", text.strip()) is not None


_JS_ARG = re.compile(r"^(?:prompt|template|instructions?|question|system|systemPrompt|system_prompt|content|message|query|userPrompt|userMessage|input|preamble)$")
_MIN_UNNAMED, _MIN_NAMED = 120, 20


_PATTERN = re.compile(r"/(?![*/])(?:[^\\/\[\n]|\\[^\n]|\[(?:[^\]\\\n]|\\[^\n])*\])+/")          # to the slash that is not in brackets


def _js_tokens(src: str) -> list:
    """(kind, value, line): "name", "text" (a string or a template, its
    fields as {name}), or a mark. Comments and patterns are passed over."""
    out, i, n, line = [], 0, len(src), 1
    before = ""                                          # the last thing that was not space: what tells a division from a pattern

    def string(i, q):
        got = []
        while i < n:
            c = src[i]
            if c == "\\":
                e = src[i + 1:i + 2]
                m = re.match(r"\\(?:u\{([0-9a-fA-F]+)\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2}))", src[i:i + 12])
                if m:
                    got.append(chr(min(int(next(g for g in m.groups() if g), 16), 0x10FFFF)))
                    i += m.end()
                    continue
                got.append({"n": "\n", "t": "\t", "r": "\r", "\n": "", "0": "\0", "b": "\b", "f": "\f", "v": "\v"}.get(e, e))
                i += 2
                continue
            if c == q:
                return i + 1, "".join(got)
            if q == "`" and src.startswith("${", i):
                depth, j = 1, i + 2
                while j < n and depth:
                    if src[j] in "'\"`":
                        j, _ = string(j + 1, src[j])
                        continue
                    depth += (src[j] == "{") - (src[j] == "}")
                    j += 1
                name = src[i + 2:j - 1].strip()
                got.append("{" + (name if re.fullmatch(r"\w+", name) else re.sub(r"\W+", "_", name).strip("_")[:40] or "field") + "}")
                i = j
                continue
            if c == "\n" and q != "`":
                return i, None                           # it never closed, so it was not one: the apostrophe in a tag's text
            got.append(c)
            i += 1
        return i, None

    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
        if c.isspace():
            i += 1
            continue
        if src.startswith("//", i):
            i = src.find("\n", i)
            if i < 0:
                break
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            line += src.count("\n", i, j)
            i = j
            continue
        if c in "'\"`":
            j, text = string(i + 1, c)
            if text is None:
                i, before = i + 1, c
                continue
            out.append(("text", text, line))
            line += src.count("\n", i, j)
            i, before = j, '"'
            continue
        m = re.compile(r"[\w$\u0080-\uffff]+").match(src, i)
        if m:
            out.append(("name", m.group(0), line))
            i, before = m.end(), m.group(0)
            continue
        if c == "/" and (not before or before in "(,=:[!&|?{};+-*%>~^" or before in ("return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "do", "else")):
            m = _PATTERN.match(src, i)
            if m:
                i, before = m.end(), '"'
                continue
        two = re.compile(r"=>|[=!]==?|[<>]=").match(src, i)
        out.append(("mark", two.group(0) if two else c, line))
        i, before = two.end() if two else i + 1, c if not two else two.group(0)[-1]
    return out


def _nesting(toks) -> tuple:
    """(for each token the bracket it is in, or -1; for each closing bracket the one it closes; and the other way round)."""
    inside, opened, closed, now = [], {}, {}, []
    for k, (kind, v, _) in enumerate(toks):
        if kind == "mark" and v in ")]}" and now:
            opened[k] = now.pop()
            closed[opened[k]] = k
        inside.append(now[-1] if now else -1)
        if kind == "mark" and v in "([{":
            now.append(k)
    return inside, opened, closed


_JS_ENDS = {"const", "let", "var", "function", "if", "for", "while", "case", "throw", "import", "from", "export", "class", "else", "do", "try", "default"}
_JS_BLOCKS = {"if", "else", "for", "while", "do", "try", "catch", "finally", "switch"}
_JS_CALLS = re.compile(r"prompt|template|instruction|(?:system|human|user|chat)_?message|^(?:system|question|query|ask)$", re.I)
_JS_LOOKS = {"includes", "indexOf", "lastIndexOf", "startsWith", "endsWith", "match", "matchAll", "search", "split", "replace", "replaceAll", "get", "has", "test", "log", "debug", "info", "warn", "error",
             "filter", "find", "some", "every", "map", "reduce", "forEach"}             # what is said of a prompt, and is not put in one
_JS_WRAPS = re.compile(r"^(?:\w*dent\w*|trim|strip\w*|join|String|raw|text|md|markdown|format\w*|concat)$", re.I)      # what a prompt is passed through on its way
_JS_OTHER = re.compile(r"^(?:css|html|gql|graphql|sql|svg|xml|glsl|styled)$", re.I)                                         # what a template of another language is marked with


def _given_to(toks, nesting, k) -> tuple:
    """(how, name): what the string at `k` is given to. "=" is a name, "in" one
    that holds it in an object, ":" a key, "(" a function it is
    handed to and "return" one that gives it back. It goes out from the
    string, one bracket at a time, so a prompt in a list, in an object of
    prompts, or in dedent(...) has the name of what holds it."""
    inside, opened, _ = nesting
    under, held = "", False
    if k and toks[k - 1][0] == "name" and toks[k - 1][1] not in _JS_ENDS | {"return", "await", "yield", "of", "in"}:
        if _JS_OTHER.match(toks[k - 1][1]):
            return "", ""                                # gql`query ...`
        k -= 1                                           # dedent`...`
    for _ in range(12):                                  # as many brackets as anybody puts round a prompt
        edge, j, back = inside[k], k - 1, False
        while j > edge:
            kind, v = toks[j][:2]
            if kind == "mark" and j in opened:
                j = opened[j] - 1                        # over a group: the arguments of a function, the fields of a type
                continue
            if kind == "mark" and v == "=":
                at = j - 1
                while at > edge and toks[at][0] == "mark" and toks[at][1] in "+|?&":
                    at -= 1                              # +=, ||=, ??=
                if at in opened:
                    at = opened[at] - 1                  # prompts["review"] =
                typed = at                               # const X: string[] =, const X: Record<string, string> =
                while typed > edge and at - typed < 24 and (toks[typed][0] != "mark" or toks[typed][1] in "<>,.|&" or typed in opened):
                    typed = opened[typed] - 1 if typed in opened else typed - 1
                if typed - 1 > edge and toks[typed][1] == ":" and toks[typed - 1][0] == "name":
                    at = typed - 1
                return ("in" if held else "=", f"{toks[at][1]} {under}".strip()) if at > edge and toks[at][0] != "mark" else ("", "")
            if kind == "mark" and v == ":" and j - 1 > edge and toks[j - 1][0] != "mark" and (j - 2 == edge or toks[j - 2][1] in ",;" and toks[j - 2][0] == "mark") and edge >= 0 and toks[edge][1] == "{":
                key = toks[j - 1][1]
                if _JS_ARG.match(key) or NAMED_FOR_ONE.search(key):
                    return ":", key
                if ABOUT_ONE.match(key):
                    return "", ""
                under = under or key
                break                                    # { review: "..." }: what holds the object may say
            if kind == "mark" and v == "," and edge >= 0 and toks[edge][1] in "[(":
                break                                    # another in the same list
            if kind == "mark" and v in ",;" or kind == "name" and v in _JS_ENDS:
                return "", ""
            if kind == "name" and v == "return":
                back = True
                break
            j -= 1
        if edge < 0:
            return "", ""
        before, b = edge - 1, toks[edge][1]
        held = held or b == "{"
        if b == "(":
            if before < 0 or toks[before][0] != "name":
                k = edge                                 # ( ... ) by itself
                continue
            first = before
            while first >= 2 and toks[first - 1][1] == "." and toks[first - 2][0] == "name":
                first -= 2
            called = ".".join(t[1] for t in toks[first:before + 1] if t[0] == "name")
            if toks[before][1] in _JS_LOOKS:
                return "", ""
            if _JS_CALLS.search(called):
                return "(", called
            if not _JS_WRAPS.match(toks[before][1]):
                return "", ""
            k = first
        elif b == "[":
            if before >= 0 and (toks[before][0] == "name" and toks[before][1] not in ("return", "of", "in", "await", "yield") or before in opened):
                return "", ""                            # x["..."] is a place in x
            k = edge
        elif back:
            while True:                                  # function reviewPrompt(x): string { if (x) { return "..." } }
                at = before
                while at > 0 and before - at < 12 and at not in opened and (toks[at][0] == "name" and toks[at][1] not in _JS_BLOCKS or toks[at][1] in ("<", ">", "|", ":", ".", ",")):
                    at -= 1
                called = toks[opened[at] - 1] if at in opened and toks[opened[at]][1] == "(" and opened[at] else ("", "")
                if not (at >= 0 and toks[at][1] in _JS_BLOCKS or called[1] in _JS_BLOCKS):
                    break
                edge = inside[edge]                      # the block of an if, a loop or a try: out to the function
                if edge < 0 or toks[edge][1] != "{":
                    return "", ""
                before = edge - 1
            if called[0] == "name" and called[1] != "function":
                return ("return" if NAMED_FOR_ONE.search(called[1]) else "in"), called[1]
            k = opened[at] - (called[1] == "function") if at in opened else edge        # an arrow, or function () { }
        else:
            k = edge
    return "", ""


def js_items(src: str, all_prompts=False) -> list:
    """The prompts a JavaScript or TypeScript file holds: a string that is
    given to something whose name says it is one, or is long enough to be
    one, or not even that in a file of prompts (is_all_prompts). Strings
    joined with + are one, with what is between them a field."""
    toks, out, i = _js_tokens(src), [], 0
    nesting = _nesting(toks)
    closed = nesting[2]
    while i < len(toks):
        if toks[i][0] != "text":
            i += 1
            continue
        start, line, text = i, toks[i][2], toks[i][1]
        while i + 2 < len(toks) and toks[i + 1][1] == "+" and toks[i + 1][0] == "mark":
            k = i + 2
            if toks[k][0] == "text":
                text += toks[k][1]
            elif toks[k][0] == "name" or toks[k][1] == "(" and k in closed:
                name = toks[k][1] if toks[k][0] == "name" else "field"
                k = closed[k] if toks[k][0] == "mark" else k
                while k + 1 < len(toks) and toks[k + 1][0] == "mark" and toks[k + 1][1] in ".([" and (toks[k + 1][1] == "." or k + 1 in closed):
                    k = k + 2 if toks[k + 1][1] == "." else closed[k + 1]            # a.b(c)[d]
                text += "{" + name + "}"
            else:
                break
            i = k
        i += 1
        size = len(text.strip())
        if size < _MIN_NAMED or one_word(text):
            continue
        how, name = _given_to(toks, nesting, start)
        if how == "=" and size >= _MIN_UNNAMED or how and all_prompts and size >= FROM_A_FILE_OF_THEM or how in ("=", "in") and NAMED_FOR_ONE.search(name) or how in (":", "(", "return"):
            out.append({**_item(name, f"line {line}", text), "line0": line})
    return out
