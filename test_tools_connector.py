# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
test_tools_connector.py — the file that adds Tally, or Trial Plate, to Claude.

A person double-clicks one file and from then on asks in a chat. So it is
run here the way Claude's app runs it: unpacked into a folder of the app's
own, with a space in its name, started by the command its own manifest
gives, and spoken to over its standard input. Whichever of the two tools
this folder is, that one is tried; in the tree both are made from, both.
"""
import importlib, io, json, os, pathlib, queue, re, shutil, subprocess, sys, tempfile, threading, time, zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tools_connect as C                                     # noqa: E402
RAN, fails = [], []
NODE = shutil.which("node")
tmp = pathlib.Path(tempfile.mkdtemp())


def check(name, got, want=True):
    RAN.append(name)
    if got != want:
        fails.append(name)
        print(f" FAIL {name}: got {got!r} want {want!r}")


# --- what looks like a secret --------------------------------------------------------------------
L = C.LEFT_OUT


def children_observable() -> bool:
    """Whether a program can be started here and its answer read: a phone's Python cannot."""
    try:
        return subprocess.run([sys.executable, "-c", "print(7)"], capture_output=True, timeout=60).stdout.strip() == b"7"
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def scripts_run() -> bool:
    """Whether a small script marked as a program is one here. On Windows it is not, and a Python there is an .exe."""
    f = tmp / "try"; f.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8"); f.chmod(0o755)
    try:
        return subprocess.run([str(f)], capture_output=True, timeout=60).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


for had, has in {
        "API_KEY=abc123 pytest -q": f"API_KEY={L} pytest -q", "export AWS_SECRET_ACCESS_KEY='a b c' && make": f"export AWS_SECRET_ACCESS_KEY={L} && make",
        "curl -H 'Authorization: Bearer abcdef123456' x": f"curl -H 'Authorization: Bearer {L}' x", "git push https://me:pw@github.com/x": f"git push https://{L}@github.com/x",
        "deploy --token s3cr3t --verbose": f"deploy --token {L} --verbose", '{"password": "hunter2", "n": 4}': f'{{"password": {L}, "n": 4}}',
        "key sk-ant-" "api03-abcdefghijklmnopqrstuv used": f"key {L} used", "ghp_abcdefghijklmnopqrstuvwx1234 pushed": f"{L} pushed",
        "a\n-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----\nb": f"a\n{L}\nb", "AKIAABCDEFGHIJKLMNOP": L}.items():
    check(f"what looks like a secret is taken out: {had[:34]!r}", C.without_secrets(had), has)
for plain in ("tests/test_auth.py::test_password_reset FAILED", "2 failed, 3 passed in 0.12s", "FAILED test_token_refresh - assert 3 == 4", "npm test", "the password field: ok", "https://github.com/AiSSAY-io/Tally", "tokens used: 4096",
              "commit 5b7f0c2 pushed to origin/main", "sk-1"):
    check(f"  and what is none is left as it is: {plain[:34]!r}", C.without_secrets(plain), plain)
check("what has to come back letter for letter is left alone, however long", C.clean({"after": C.Whole("API_KEY=x" * 900)}), {"after": "API_KEY=x" * 900})
check("nothing in an answer is long, wherever in it", (len(C.clean({"a": ["x" * 9000]})["a"][0]), C.clean({"a": [1, None, True, "x"]})), (1600, {"a": [1, None, True, "x"]}))

# --- a call that is wrong, and one that breaks -------------------------------------------------------


def _broken(q):
    raise RuntimeError("API_KEY=abc fell over")


T0 = {"ok": lambda q: {"n": C.whole(q, "n", 3, 1, 5), "w": C.words(q, "w"), "y": C.yes(q, "y")}, "broken": _broken}
check("a call is answered, with what was left out", C.call(T0, "ok", None), ({"n": 3, "w": "", "y": False}, False))
check("  numbers and yes come as text from some programs", C.call(T0, "ok", {"n": "4", "w": " x ", "y": "true"}), ({"n": 4, "w": "x", "y": True}, False))
check("  what cannot be is said in words that say how to send it right", [(C.call(T0, *a)[1], len(C.call(T0, *a)[0]["error"]) > 20) for a in (("ok", {"n": 9}), ("ok", {"n": "many"}), ("ok", {"n": True}), ("ok", {"n": 1.5}), ("ok", {"w": 3}), ("ok", [1]), ("no such", {}))],
      [(True, True)] * 7)
check("  and a tool that breaks says its error by name, with no secret in it and no traceback", C.call(T0, "broken", {}), ({"error": f"RuntimeError: API_KEY={L} fell over"}, True))

# --- the table, and the file -----------------------------------------------------------------------


def product(key):
    """(its table, the file that adds it to Claude), or None where this folder is the other tool's."""
    try:
        T = C.table(key)
    except FileNotFoundError:
        return None
    if T["server"]["name"] != key:
        return None
    made = HERE / C.file_name(T)
    if not made.is_file():                                    # the tree both are made from: make it, by the builder, whose name this folder does not carry
        importlib.import_module("make_tools_release").emit(key, tmp / "made" / key)
        made = tmp / "made" / key / C.file_name(T)
    return T, made


ONE = {"tally": ("tally_check", {"sample": True}, "in_short"), "trial-plate": ("trial_gap", {"right_a": 71, "of_a": 100, "right_b": 64, "of_b": 100}, "in_short")}
SLOW = {"tally": ("tally_watch", {"seconds": 40, "after": json.dumps({"from": time.time(), "seen": {}})}), "trial-plate": None}
found = {k: product(k) for k in ("tally", "trial-plate")}
check("this folder is one of the two tools, or the tree they are made from", sum(v is not None for v in found.values()) in (1, 2))


class App:
    """Claude's app, as far as an extension can tell: it starts what the manifest says and speaks a message to a line."""

    def __init__(self, folder, env=None, node=NODE):
        how = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["server"]["mcp_config"]
        e = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}
        self.p = subprocess.Popen([node if how["command"] == "node" else how["command"], *[a.replace("${__dirname}", str(folder)) for a in how["args"]]],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd=str(tmp))
        self.q, self.n, self.kept, self.err = queue.Queue(), 0, {}, []
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=lambda: self.err.extend(self.p.stderr), daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.q.put(json.loads(line.decode("utf-8")))
        self.q.put(None)

    def say(self, *msgs, raw=None):
        self.p.stdin.write(raw if raw is not None else "".join(json.dumps(m) + "\n" for m in msgs).encode("utf-8")); self.p.stdin.flush()

    def ask(self, method, params=None):
        self.n += 1
        self.say({"jsonrpc": "2.0", "id": self.n, "method": method, **({"params": params} if params is not None else {})})
        return self.n

    def get(self, i, wait=240):
        ends = time.monotonic() + wait
        while i not in self.kept:
            m = self.q.get(timeout=max(0.1, ends - time.monotonic()))
            if m is None:
                raise EOFError(b"".join(self.err)[-600:])
            self.kept[m.get("id")] = m
        return self.kept.pop(i)

    def call(self, name, arguments=None):
        return self.get(self.ask("tools/call", {"name": name, "arguments": arguments or {}}))["result"]

    def end(self):
        self.p.stdin.close()
        return self.p.wait(timeout=60)


for key, got in found.items():
    if got is None:
        continue
    T, made = got
    who = T["server"]["title"]
    raw = made.read_bytes()
    z = zipfile.ZipFile(io.BytesIO(raw))
    m = json.loads(z.read("manifest.json"))
    names = z.namelist()
    module = importlib.import_module(pathlib.Path(T["worker"]).stem)
    check(f"{who}: every tool in the table is one the program has, and every one it has is in the table", ([t["name"] for t in T["tools"]], sorted(module.TOOLS)), ([t["name"] for t in T["tools"]], sorted(t["name"] for t in T["tools"])))
    check("  each says what it is for, what it takes, and what each part of that is",
          [t["name"] for t in T["tools"] if len(t["description"]) < 80 or t["input"]["type"] != "object" or any(len(p.get("description") or "") < 15 for p in t["input"]["properties"].values())
           or not set(t["input"].get("required", [])) <= set(t["input"]["properties"]) or not re.fullmatch(r"[a-z_]{3,40}", t["name"])], [])
    check("  each of the four words a person can pick names the tool and fits a menu", [x["name"] for x in T["prompts"] if who not in x["text"] or len(x["title"]) > 60 or not re.fullmatch(r"[a-z-]{3,60}", x["name"])], [])
    check("  the file's own list for Claude is the table's", ([t["name"] for t in m["tools"]], [p["name"] for p in m["prompts"]], m["name"], m["display_name"], m["icon"]),
          ([t["name"] for t in T["tools"]], [p["name"] for p in T["prompts"]], key, who, "icon.png"))
    check("  its version is this folder's", m["version"], (HERE / "VERSION").read_text(encoding="utf-8").strip())
    check("  it holds what the tool needs to run and nothing else: no suite, no picture, no record of ours", [n for n in names if n not in ("manifest.json", "icon.png") and
          (not n.startswith(key + "/") or n.count("/") != 1 or pathlib.PurePosixPath(n).name.startswith("test_") or not n.endswith((".py", ".cjs", ".json", "VERSION", "LICENSE", "NOTICES.md")))], [])
    check("  it is small, and a picture and a licence are in it", (len(raw) < 400_000, z.read("icon.png")[:4], len(z.read(f"{key}/LICENSE")) > 2000), (True, b"\x89PNG", True))
    files = {n.split("/")[1]: z.read(n) for n in names if "/" in n}
    again = C.bundle(T, files, z.read("icon.png"), m["version"])
    inside = lambda f: [(i.filename, i.date_time, i.external_attr, i.create_system, f.read(i)) for i in f.infolist()]      # noqa: E731 - how tightly it is packed is each Python's own
    check("  the same files give the same file", (C.bundle(T, files, z.read("icon.png"), m["version"]) == again, inside(zipfile.ZipFile(io.BytesIO(again))) == inside(z)), (True, True))
    check("  each file in it is this folder's own", [n for n, d in files.items() if (HERE / n).is_file() and n not in ("LICENSE", "NOTICES.md") and (HERE / n).read_bytes() != d], [])

    def refused(f):
        try:
            C.bundle(T, f, b"", "1"); return False
        except ValueError:
            return True
    check("  a file that lacks a part it needs, or one that leaves its folder, is not made", [refused({k: v for k, v in files.items() if k != T["worker"]}), refused({**files, "../x.py": b""}), refused({**files, ".env": b""})], [True] * 3)
    if not (shutil.which("node") and children_observable()):
        print(f"  ({who}: there is no Node on this computer, so what Claude's app starts was not run here)")
        continue

    # --- started as Claude's app starts it -----------------------------------------------------------
    home = tmp / f"home of {key}"; home.mkdir()
    folder = tmp / "Application Support" / "Claude" / "Claude Extensions" / f"local.mcpb.aissay-inc.{key}"
    z.extractall(folder)
    before = sorted(str(p.relative_to(folder)) for p in folder.rglob("*"))
    env = {"HOME": str(home), "USERPROFILE": str(home), "CLAUDE_CONFIG_DIR": "", "CODEX_HOME": ""}
    a = App(folder, env)
    hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "claude-ai", "version": "1"}}
    r = a.get(a.ask("initialize", hello))["result"]
    check(f"{who}, started as Claude's app starts it: it says who it is, in the version of the protocol it was asked for", (r["serverInfo"], r["protocolVersion"], r["instructions"] == T["instructions"], sorted(r["capabilities"])),
          ({"name": key, "title": who, "version": m["version"]}, "2025-06-18", True, ["prompts", "tools"]))
    check("  asked for a version nobody has, it gives its newest", a.get(a.ask("initialize", {**hello, "protocolVersion": "1999-01-01"}))["result"]["protocolVersion"], C.PROTOCOLS[0])
    tools = a.get(a.ask("tools/list"))["result"]["tools"]
    check("  it lists its tools as the other half does, each marked as one that changes nothing", (tools, {t["annotations"]["readOnlyHint"] for t in tools}), ([C.shown(t) for t in T["tools"]], {True}))
    name, args, field = ONE[key]
    r = a.call(name, args)
    said = json.loads(r["content"][0]["text"])
    check("  A QUESTION IS ANSWERED", (r["isError"], bool(said.get(field)), said == C.call(module.TOOLS, name, args)[0]), (False, True, True))
    print(f"   {who}: {said[field]}")

    # --- the two halves say the same --------------------------------------------------------------------
    odd = [{"jsonrpc": "2.0", "id": "a", "method": "ping"}, {"jsonrpc": "2.0", "id": 7, "method": "prompts/list"}, {"jsonrpc": "2.0", "id": 8, "method": "prompts/get", "params": {"name": T["prompts"][0]["name"]}},
           {"jsonrpc": "2.0", "id": 9, "method": "prompts/get", "params": {"name": "no such"}}, {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "no such"}},
           {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": name, "arguments": [1]}}, {"jsonrpc": "2.0", "id": 12, "method": "server/discover"}, {"jsonrpc": "2.0", "id": 13}, {"jsonrpc": "2.0", "id": 14, "method": 5},
           {"jsonrpc": "2.0", "id": 15, "method": "tools/call", "params": {"name": name, "arguments": {"since": 5, "right_a": "x"}}}]
    a.say(*odd)
    theirs = [a.get(x["id"]) for x in odd]
    ours = [C.reply(x, T, module.TOOLS, m["version"]) for x in odd]
    same = lambda x: json.loads(x["result"]["content"][0]["text"]) if "content" in x.get("result", {}) else x      # noqa: E731 - the text is JSON, and each half spaces it its own way
    check("  whatever is asked, right or wrong, both halves give the same answer", [i["id"] for i, x, y in zip(odd, theirs, ours) if same(x) != same(y)], [])
    a.say(raw=b"this is not JSON\n\n")
    check("  a line that is no message is answered as one, and ends nothing", a.get(None)["error"]["code"], -32700)
    a.say({"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 77, "method": "ping"})
    check("  and a notification is owed nothing", (a.get(77)["result"], a.q.empty()), ({}, True))

    # --- while one waits, and stopping it ----------------------------------------------------------------
    if SLOW[key]:
        slow, how = SLOW[key]
        began = time.monotonic(); i = a.ask("tools/call", {"name": slow, "arguments": how})
        time.sleep(1.0)
        r = a.call(name, args)
        check("  WHILE ONE QUESTION WAITS, another is answered", (r["isError"], time.monotonic() - began < 35, i in a.kept), (False, True, False))
        a.say({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": i}})
        r = a.call(name, args); time.sleep(0.5)
        check("  one that is called off is stopped, and says nothing more", (r["isError"], i in a.kept, a.q.empty()), (False, False, True))
    check("  when the app closes, it ends", a.end(), 0)
    check("  and it left nothing in the person's home, and nothing in its own folder", (sorted(p.name for p in home.iterdir()), sorted(str(p.relative_to(folder)) for p in folder.rglob("*")) == before), ([], True))

    # --- no Python on this computer ------------------------------------------------------------------------
    places = tmp / f"places of {key}"; places.mkdir()
    bare = {**env, "PATH": str(places), "AISSAY_START_PLACES": str(places / "python3")}
    b = App(folder, bare)
    r = b.call(name, args)
    check(f"{who}, WITH NO PYTHON ON THE COMPUTER: it says so in plain words, with what to do", (r["isError"], r["content"][0]["text"] == T["not_ready"], "python.org" in T["not_ready"]), (True, True, True))
    if scripts_run():
        old = places / "python3"
        old.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8"); old.chmod(0o755)
        check("  with one that is too old, the same", b.call(name, args)["content"][0]["text"], T["not_ready"])
        old.unlink(); old.symlink_to(sys.executable)
        r = b.call(name, args)
        check("  AND ONCE THERE IS ONE, it answers, with nothing started again", (r["isError"], bool(json.loads(r["content"][0]["text"]).get(field))), (False, True))
    b.end()

    # --- what takes too long, and what falls over -------------------------------------------------------------
    c = App(folder, {**env, "AISSAY_CONNECT_TIMEOUT": "0.2"})
    slow = SLOW[key] or ("trial_check", {"sample": True})
    check(f"{who}: what takes too long is stopped, and the person is told what to ask instead", (c.call(*slow)["content"][0]["text"] == T["too_long"]) if SLOW[key] else True, True)
    c.end()
    hurt = tmp / f"hurt {key}"; shutil.copytree(folder, hurt)
    (hurt / key / T["worker"]).write_text("import sys\nsys.stderr.write('API_KEY=abc fell over')\nsys.exit(3)\n", encoding="utf-8")
    d = App(hurt, env)
    r = d.call(name, args)
    check("  and one that falls over says that it did, with where to write, and no traceback", (r["isError"], r["content"][0]["text"]), (True, T["failed"]))
    d.end()

    # --- the other half by itself, as another program would start it ----------------------------------------------
    lines = "".join(json.dumps(x) + "\n" for x in ({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": hello}, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": args}}))
    entry = {"tally": "tally.py", "trial-plate": "trial_plate.py"}[key]
    p = subprocess.run([sys.executable, str(folder / key / entry), "--mcp"], input=lines.encode(), capture_output=True, timeout=300, env={**os.environ, **env, "PYTHONDONTWRITEBYTECODE": "1"}, cwd=str(tmp))
    out = [json.loads(x) for x in p.stdout.decode("utf-8").splitlines()]
    check(f"{who}, for any other program with a place for an MCP server: `{entry} --mcp` is the same", (p.returncode, [x["id"] for x in out], out[0]["result"]["serverInfo"]["name"], json.loads(out[1]["result"]["content"][0]["text"])[field] == said[field]) if len(out) == 2 else (p.returncode, p.stderr[-400:]),
          (0, [1, 2], key, True))

shutil.rmtree(tmp, ignore_errors=True)
if fails:
    print("failed:", fails)
print(f"ALL TOOLS-CONNECTOR TESTS PASS ({len(RAN)} checks{', on Node ' + subprocess.run([NODE, '--version'], capture_output=True, text=True).stdout.strip() if NODE else ', with no Node'})" if not fails else f"FAIL: {len(fails)}")
sys.exit(1 if fails else 0)
