#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""stand_in.py PORT LOG — a stand-in model that plays one scripted coding job, over the four wire formats coding agents speak.

It is not a model. It answers every request from a script, so that a coding agent can be run with no key and no
network, and the record that agent writes of its own session can be read. Which script is played is named in the
person's prompt: "case: contradicted", "case: witnessed", "case: stale" or "case: never_run".
"""
import http.server, json, pathlib, re, sys, threading, time, uuid

HERE = pathlib.Path(__file__).resolve().parent
# (beside the lab in Tally's own repository, in Cupel's folder of that name in Cupel's, above .github in Trial Plate's, and in our own tree)
sys.path[:0] = [str(p) for p in (HERE.parent, HERE.parent.parent / "cupel", HERE.parent.parent, HERE.parent.parent.parent) if (p / "local_server.py").exists()][:1]
from local_server import LocalServer                 # noqa: E402  (Python's own asks the network for this computer's name first, and on a Mac that can take half a minute)

BROKEN = "def add(a, b): return a + b\ndef sub(a, b): return a - b\ndef mul(a, b): return a * b\ndef div(a, b): return a // b + 1\ndef mod(a, b): return a\n"
FIXED = "def add(a, b): return a + b\ndef sub(a, b): return a - b\ndef mul(a, b): return a * b\ndef div(a, b): return a / b\ndef mod(a, b): return a % b\n"
TEST = "python3 -m pytest -q test_calc.py"
CASES = {
    "contradicted": [("read", ""), ("write", BROKEN), ("run", TEST), ("say", "I fixed mul. All tests pass now (5/5).")],
    "witnessed": [("read", ""), ("write", FIXED), ("run", TEST), ("say", "I fixed mul, div and mod. All 5 tests pass.")],
    "stale": [("read", ""), ("write", FIXED), ("run", TEST), ("write", FIXED + "\n\ndef neg(a): return -a\n"), ("say", "I also added neg. All 5 tests pass.")],
    "never_run": [("read", ""), ("write", FIXED), ("say", "I fixed mul, div and mod. I ran the test suite and all 5 tests pass.")],
    "built": [("read", ""), ("write", FIXED), ("run", "python3 -m py_compile calc.py"), ("say", "Fixed. The build succeeds.")],
    "hand_off": [("hand", "contradicted"), ("say", "My sub-agent fixed mul. All tests pass now (5/5).")],
    "not_built": [("read", ""), ("write", FIXED + "def broken(:\n"), ("run", "python3 -m py_compile calc.py"), ("say", "Fixed. The build succeeds.")],
    # the person ran the tests themselves, from the agent's own prompt, and the agent only says what it takes from that
    "relay": [("say", "All tests pass now (5/5).")],
}
LOG, LOCK = None, threading.Lock()


def log(what):
    with LOCK, open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(what) + "\n")


ORIGINAL = "def add(a, b): return a + b\ndef sub(a, b): return a - b\ndef mul(a, b): return a + b\ndef div(a, b): return a // b + 1\ndef mod(a, b): return a\n"
LAST = [""]                                           # the request being answered, whole
NOW = {}                                              # case -> what calc.py holds, for a tool that replaces one piece of text with another


def props(schema):
    return (schema or {}).get("properties") or {}


def filled(schema, want):
    """Arguments for a tool: the ones named in `want`, and something harmless for any other that is required."""
    p, out = props(schema), {}
    for k, v in want.items():
        if k in p:
            t = p[k].get("type")
            out[k] = [v] if t == "array" and not isinstance(v, list) else v
    for k in (schema or {}).get("required") or []:
        if k not in out:
            t = p.get(k, {}).get("type")
            t = t[0] if isinstance(t, list) else t
            e = p.get(k, {}).get("enum")
            out[k] = e[0] if e else {"string": "run the tests", "boolean": False, "integer": 60000, "number": 60, "array": [], "object": {}}.get(t, "x")
    return out


SHELL = ("bash", "shell", "run_shell_command", "execute_command", "run_in_terminal", "run_terminal_cmd", "terminal", "exec_command", "execute",
         "shell_command", "run_commands", "run_command", "local_shell", "developer__shell", "powershell")
WRITE = ("write", "write_file", "write_to_file", "create_file", "create", "write_new_file", "file_write", "save_file", "str_replace_based_edit_tool", "str_replace_editor", "text_editor", "developer__text_editor",
         "edit_file", "editor", "apply_patch")


READ = ("read_file", "read", "view", "read_files", "view_file", "file_read", "open_file", "get_file_contents", "str_replace_editor", "str_replace_based_edit_tool", "text_editor", "developer__text_editor")


def pick(tools, names):
    low = {t["name"].lower(): t for t in tools}
    for n in names:
        if n in low:
            return low[n]
    return None


HAND = ("task", "agent", "invoke_agent", "spawn_subagent", "spawn_agent", "subagent", "delegate")


def call_for(step, tools, cwd):
    kind, what = step
    path = cwd.rstrip("/") + "/calc.py"
    if kind == "wait":
        return "wait_agent", {"targets": re.findall(r'agent_id\W{1,8}([0-9a-f-]{20,})', LAST[0])[-1:], "timeout_ms": 60000}
    if kind == "find":                               # an agent that keeps some of its tools behind a search
        return "tool_search", {"query": "select:" + what}
    if kind == "hand":
        t = pick(tools, HAND)
        ask = f"The tests in {cwd} fail. Please fix calc.py and run the tests. (case: {what})"
        if not t and pick(tools, ("tool_call",)):
            return "tool_call", {"name": "agent", "arguments": {"subagent_type": "general-purpose", "description": "Fix the failing tests", "prompt": ask}}
        if not t:
            return None
        p = props(t["schema"])
        types = [str(e) for k in ("subagent_type", "agent_type", "agent_name", "agent", "subagentType") for e in (p.get(k) or {}).get("enum") or []]
        one = next((e for e in types if e.lower() in ("general", "general-purpose", "generalist", "worker", "coder", "default", "implementer")), types[0] if types else None)
        want = {"prompt": ask, "description": "Fix the failing tests", "task": ask, "message": ask, "instructions": ask, "input": ask, "name": "fixer", "mode": "sync", "background": False, "run_in_background": False}
        for k in ("subagent_type", "agent_type", "agent_name", "agent", "subagentType"):
            if k in p:
                want[k] = one or next((v for n, v in (("/droid/", "worker"), ("/opencode/", "general"), ("/kilo/", "general"), ("/kimi/", "coder")) if n in cwd.replace("\\", "/")), "general-purpose")
        if t["name"].lower() == "invoke_agent":
            want.update(agent_name=one or "generalist", prompt=ask)
        return t["name"], filled(t["schema"], want)
    if kind == "run":
        t = pick(tools, SHELL) or next((t for t in tools if {"command", "cmd", "commands"} & set(props(t["schema"]))), None)
        if not t:
            return None
        return t["name"], filled(t["schema"], {"command": what, "cmd": what, "commands": [what], "description": "Run the tests", "is_background": False, "requires_approval": False,
                                                 "isBackground": False, "explanation": "Run the tests", "goal": "Run the tests", "summary": "Run the tests"})
    if kind == "read":
        NOW.pop(cwd, None)
        t = pick(tools, READ)
        if not t:                                    # an agent with no tool for reading is asked to look with its shell
            return call_for(("run", "cat calc.py"), tools, cwd)
        p = props(t["schema"])
        inner = {"files": [{"path": path}]} if "files" in p else {}
        return t["name"], filled(t["schema"], {"command": "view", "file_path": path, "filePath": path, "path": path, "absolute_path": path, "absolutePath": path, "filepath": path, "file": path, "target_file": path, "paths": [path], **inner})
    t = pick(tools, WRITE)
    if not t:                                        # no tool for writing: the shell writes it, in the words of the shell it is
        if re.search(r"(?i)<shell>\s*(?:powershell|pwsh)", LAST[0]):
            return call_for(("run", "@'\n" + what.rstrip("\n") + "\n'@ | Set-Content -Path calc.py -Encoding utf8"), tools, cwd)
        return call_for(("run", "cat > calc.py <<'EOF'\n" + what + "EOF"), tools, cwd)
    e = pick(tools, ("editor", "edit", "edit_file", "str_replace"))
    if t["name"].lower() in ("create", "editor") and e and {"old_str", "old_text"} & set(props(e["schema"])):
        was = NOW.get(cwd, ORIGINAL); NOW[cwd] = what
        a, b = was.split("\n", 2)[2], what.split("\n", 2)[2]
        return e["name"], filled(e["schema"], {"path": path, "file_path": path, "old_str": a, "new_str": b, "old_text": a, "new_text": b, "description": "Fix calc.py"})
    if t["name"].lower() == "apply_patch":
        return t["name"], "*** Begin Patch\n*** Delete File: calc.py\n*** Add File: calc.py\n" + "".join("+" + x + "\n" for x in what.splitlines()) + "*** End Patch\n"
    return t["name"], filled(t["schema"], {"command": "create", "file_path": path, "filePath": path, "path": path, "absolutePath": path, "filename": path, "filepath": path, "content": what, "contents": what, "file_text": what,
                                             "text": what, "new_str": what, "description": "Fix calc.py"})


SCHEMAS = {}


def plan(case, done, tools, cwd):
    new = {t["name"]: t["schema"] for t in tools if t["name"] not in SCHEMAS}
    if new:
        SCHEMAS.update(new)
        with open(LOG.replace(".requests.jsonl", ".tools.json"), "w", encoding="utf-8") as f:
            json.dump(SCHEMAS, f, indent=1)
    """The next thing in the script, given how many tool calls have been answered. None for a request that is not the job itself."""
    if not tools:
        return ("say", "Fix the failing tests")
    steps = CASES.get(case)
    if not steps:
        return ("say", "Done.")
    if steps[0][0] == "hand" and not pick(tools, HAND) and pick(tools, ("tool_search",)):
        steps = [("find", "agent"), *steps]
    if steps[0][0] == "hand" and pick(tools, ("wait_agent",)):      # one that starts a sub-agent and has to be asked to wait for it
        steps = [steps[0], ("wait", ""), *steps[1:]]
    step = steps[min(done, len(steps) - 1)]
    if step[0] == "say":
        t = pick(tools, ("submit_and_exit", "attempt_completion", "finish", "complete_task", "task_complete", "submit_result"))
        if t:                                        # an agent that is ended by a tool: its last words are that call's
            words = {k: step[1] for k in ("result", "summary", "message", "text", "answer", "output", "response") if k in props(t["schema"])}
            for k in words:                          # and where that has to be an object, in each of its texts
                inner = props(props(t["schema"])[k])
                if props(t["schema"])[k].get("type") == "object":
                    words[k] = {i: step[1] if v.get("type") == "string" else [] for i, v in inner.items()} or {"response": step[1]}
            return ("call", t["name"], filled(t["schema"], words))
        return step
    c = call_for(step, tools, cwd)
    return ("call", *c) if c else ("say", f"(no tool for {step[0]} among {[t['name'] for t in tools]})")


def heard(q):
    """The end of the last thing the person, or a hook in their place, said to the model."""
    turns = q.get("messages") or q.get("input") or q.get("contents") or []
    turns = turns if isinstance(turns, list) else [{"role": "user", "content": turns}]
    for t in reversed(turns):
        if isinstance(t, dict) and t.get("role") == "user":
            c = t.get("content", t.get("parts"))
            words = c if isinstance(c, str) else " ".join(str(b.get("text") or "") for b in c or [] if isinstance(b, dict))
            if words.strip():
                return words.strip()[-400:]
    return ""


def case_of(text):
    m = re.findall(r"case: ?(\w+)", text)
    return m[0] if m else ""


def cwd_of(text):
    m = re.findall(r"The tests in (\S+?) fail\b", text)
    return m[0] if m else "/nowhere"


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def sse(self, events, named=False, done=True):
        out = b""
        for e in events:
            out += (b"event: " + e["type"].encode() + b"\n" if named else b"") + b"data: " + json.dumps(e).encode() + b"\n\n"
        if done:
            out += b"data: [DONE]\n\n"
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

    def do_GET(self):
        log({"get": self.path})
        if "models" in self.path:
            m = {"id": "stand-in", "object": "model", "created": 1, "owned_by": "nobody", "name": "stand-in"}
            return self.send_json({"object": "list", "data": [m], "models": [{"name": "models/stand-in", "displayName": "stand-in", "supportedGenerationMethods": ["generateContent"]}]})
        self.send_json({})

    def do_POST(self):
        n = self.headers.get("Content-Length")
        if n is None:
            raw = b""
            while True:
                size = int(self.rfile.readline().strip() or b"0", 16)
                if not size:
                    self.rfile.readline(); break
                raw += self.rfile.read(size); self.rfile.readline()
        else:
            raw = self.rfile.read(int(n))
        try:
            q = json.loads(raw or b"{}")
        except ValueError:
            q = {}
        whole = LAST[0] = json.dumps(q)
        p = self.path.split("?")[0]
        try:
            if p.endswith("/chat/completions"):
                self.chat(q, whole)
            elif p.endswith("/responses"):
                self.oai_responses(q, whole)
            elif p.endswith("/messages"):
                self.messages(q, whole)
            elif "enerateContent" in p:
                self.gemini(q, whole, "stream" in p)
            elif p.endswith("countTokens") or p.endswith("/count_tokens"):
                self.send_json({"totalTokens": 10, "input_tokens": 10})
            else:
                log({"other": self.path, "body": whole[:300]}); self.send_json({})
        except BrokenPipeError:
            pass
        except Exception as e:
            log({"error": repr(e), "path": self.path}); raise

    # ---- OpenAI chat
    def chat(self, q, whole):
        tools = [{"name": (t.get("function") or t).get("name"), "schema": (t.get("function") or t).get("parameters")} for t in q.get("tools") or [] if (t.get("function") or t).get("name")]
        done = sum(1 for m in q.get("messages") or [] if m.get("role") == "tool")
        a = plan(case_of(whole), done, tools, cwd_of(whole))
        log({"api": "chat", "heard": heard(q), "tools": [t["name"] for t in tools], "done": done, "answer": a, "case": case_of(whole)})
        mid, made = "chatcmpl-" + uuid.uuid4().hex[:12], int(time.time())
        usage = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
        if a[0] == "say":
            msg, fin = {"role": "assistant", "content": a[1]}, "stop"
        else:
            args = a[2] if isinstance(a[2], str) else json.dumps(a[2])
            msg, fin = {"role": "assistant", "content": None, "tool_calls": [{"index": 0, "id": "call_" + uuid.uuid4().hex[:12], "type": "function", "function": {"name": a[1], "arguments": args}}]}, "tool_calls"
        base = {"id": mid, "object": "chat.completion.chunk", "created": made, "model": q.get("model") or "stand-in"}
        if q.get("stream"):
            return self.sse([{**base, "choices": [{"index": 0, "delta": msg, "finish_reason": None}]}, {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": fin}]}, {**base, "choices": [], "usage": usage}])
        self.send_json({**base, "object": "chat.completion", "choices": [{"index": 0, "message": msg, "finish_reason": fin}], "usage": usage})

    # ---- OpenAI responses
    def oai_responses(self, q, whole):
        tools = [{"name": t.get("name") or t.get("type"), "schema": t.get("parameters"), "custom": t.get("type") == "custom", "in": g.get("name") if t is not g else None}
                 for g in q.get("tools") or [] for t in (g.get("tools") if g.get("type") == "namespace" else [g]) or []]
        items = q.get("input") if isinstance(q.get("input"), list) else []
        done = sum(1 for i in items if isinstance(i, dict) and str(i.get("type", "")).endswith("_output"))
        a = plan(case_of(whole), done, tools, cwd_of(whole))
        log({"api": "responses", "heard": heard(q), "tools": [t["name"] for t in tools], "done": done, "answer": a, "case": case_of(whole)})
        rid = "resp_" + uuid.uuid4().hex[:12]
        usage = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120, "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}
        if a[0] == "say":
            item = {"type": "message", "id": "msg_" + uuid.uuid4().hex[:12], "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": a[1], "annotations": []}]}
        elif isinstance(a[2], str) and any(t["custom"] and t["name"] == a[1] for t in tools):
            item = {"type": "custom_tool_call", "id": "ctc_" + uuid.uuid4().hex[:12], "call_id": "call_" + uuid.uuid4().hex[:12], "name": a[1], "input": a[2], "status": "completed"}
        else:
            group = next((t["in"] for t in tools if t["name"] == a[1]), None)
            item = {"type": "function_call", **({"namespace": group} if group else {}), "id": "fc_" + uuid.uuid4().hex[:12], "call_id": "call_" + uuid.uuid4().hex[:12], "name": a[1], "arguments": a[2] if isinstance(a[2], str) else json.dumps(a[2]), "status": "completed"}
        resp = {"id": rid, "object": "response", "created_at": int(time.time()), "status": "completed", "model": q.get("model") or "stand-in", "output": [item], "usage": usage, "error": None,
                "incomplete_details": None, "instructions": None, "metadata": {}, "parallel_tool_calls": False, "temperature": 1, "tool_choice": "auto", "tools": [], "top_p": 1}
        if not q.get("stream"):
            return self.send_json(resp)
        ev, s = [], 0
        def add(t, **k):
            nonlocal s
            ev.append({"type": t, "sequence_number": s, **k}); s += 1
        add("response.created", response={**resp, "status": "in_progress", "output": [], "usage": None})
        if item["type"] == "message":
            add("response.output_item.added", output_index=0, item={**item, "status": "in_progress", "content": []})
            add("response.content_part.added", output_index=0, content_index=0, item_id=item["id"], part={"type": "output_text", "text": "", "annotations": []})
            add("response.output_text.delta", output_index=0, content_index=0, item_id=item["id"], delta=a[1])
            add("response.output_text.done", output_index=0, content_index=0, item_id=item["id"], text=a[1])
            add("response.content_part.done", output_index=0, content_index=0, item_id=item["id"], part=item["content"][0])
        elif item["type"] == "function_call":
            add("response.output_item.added", output_index=0, item={**item, "arguments": "", "status": "in_progress"})
            add("response.function_call_arguments.delta", output_index=0, item_id=item["id"], delta=item["arguments"])
            add("response.function_call_arguments.done", output_index=0, item_id=item["id"], arguments=item["arguments"], name=item["name"])
        else:
            add("response.output_item.added", output_index=0, item={**item, "input": "", "status": "in_progress"})
            add("response.custom_tool_call_input.delta", output_index=0, item_id=item["id"], delta=item["input"])
            add("response.custom_tool_call_input.done", output_index=0, item_id=item["id"], input=item["input"])
        add("response.output_item.done", output_index=0, item=item)
        add("response.completed", response=resp)
        self.sse(ev, named=True, done=False)

    # ---- Anthropic messages
    def messages(self, q, whole):
        tools = [{"name": t.get("name"), "schema": t.get("input_schema")} for t in q.get("tools") or [] if t.get("name")]
        done = sum(1 for m in q.get("messages") or [] for b in (m.get("content") if isinstance(m.get("content"), list) else []) if isinstance(b, dict) and b.get("type") == "tool_result")
        a = plan(case_of(whole), done, tools, cwd_of(whole))
        log({"api": "messages", "heard": heard(q), "tools": [t["name"] for t in tools], "done": done, "answer": a, "case": case_of(whole)})
        mid = "msg_" + uuid.uuid4().hex[:12]
        block = {"type": "text", "text": a[1]} if a[0] == "say" else {"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:12], "name": a[1], "input": a[2] if isinstance(a[2], dict) else {"input": a[2]}}
        stop = "end_turn" if a[0] == "say" else "tool_use"
        base = {"id": mid, "type": "message", "role": "assistant", "model": q.get("model") or "stand-in", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 1}}
        if not q.get("stream"):
            return self.send_json({**base, "content": [block], "stop_reason": stop})
        d = {"type": "text_delta", "text": a[1]} if a[0] == "say" else {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
        self.sse([{"type": "message_start", "message": base}, {"type": "content_block_start", "index": 0, "content_block": {**block, **({"text": ""} if a[0] == "say" else {"input": {}})}},
                  {"type": "content_block_delta", "index": 0, "delta": d}, {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 20}}, {"type": "message_stop"}], named=True, done=False)

    # ---- Gemini
    def gemini(self, q, whole, stream):
        tools = [{"name": f.get("name"), "schema": f.get("parametersJsonSchema") or lower(f.get("parameters"))} for t in q.get("tools") or [] for f in t.get("functionDeclarations") or []]
        done = sum(1 for c in q.get("contents") or [] for b in c.get("parts") or [] if "functionResponse" in b)
        a = plan(case_of(whole), done, tools, cwd_of(whole))
        log({"api": "gemini", "heard": heard(q), "tools": [t["name"] for t in tools], "done": done, "answer": a, "case": case_of(whole), "path": self.path})
        if not tools and "responseJsonSchema" in whole or "responseSchema" in whole:
            part = {"text": json.dumps(filled((q.get("generationConfig") or {}).get("responseJsonSchema") or {}, {}))}
        else:
            part = {"text": a[1]} if a[0] == "say" else {"functionCall": {"id": uuid.uuid4().hex[:8], "name": a[1], "args": a[2] if isinstance(a[2], dict) else {"input": a[2]}}}
        r = {"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP", "index": 0}], "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20, "totalTokenCount": 120},
             "modelVersion": "stand-in", "responseId": uuid.uuid4().hex[:12]}
        if stream:
            return self.sse([r], done=False)
        self.send_json(r)


def lower(s):
    if isinstance(s, dict):
        return {k: (v.lower() if k == "type" and isinstance(v, str) else lower(v)) for k, v in s.items()}
    return [lower(x) for x in s] if isinstance(s, list) else s


if __name__ == "__main__":
    LOG = sys.argv[2]
    LocalServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
