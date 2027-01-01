# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
test_tools_apps.py — Tally, or Trial Plate, put into another assistant on this computer.

A person presses "Add Tally" beside ChatGPT and from then on asks there. So
what is held here is that nothing is written before they do; that what the
program is told to start is the tool, whole, from a copy that is not in the
folder they downloaded; that a newer one, opened once, is the one that
answers; that it is taken out again; and that the page can ask for none of
this by anything but a program's short name. What is run, and how, is in
test_other_apps.py. Whichever of the two tools this folder is, that one is
tried; in the tree both are made from, both.
"""
import http.client, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import other_apps as O                                        # noqa: E402
import tools_apps as A                                        # noqa: E402
import tools_connect as C                                     # noqa: E402
FLOOR = 24
RAN, fails = [], []


def check(name, got, want=True):
    RAN.append(name)
    if got != want:
        fails.append(name)
        print(f" FAIL {name}: got {got!r} want {want!r}")


def children_observable() -> bool:
    """Whether a program can be started here and its answer read: a phone's Python cannot."""
    try:
        return subprocess.run([sys.executable, "-c", "print(7)"], capture_output=True, timeout=60).stdout.strip() == b"7"
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


if not children_observable():
    print("SKIP: no program can be started here, and this is about starting one")
    print("ALL TOOLS-APPS TESTS PASS (0 checks: they need a computer that can start a program)")
    sys.exit(0)
tmp = pathlib.Path(tempfile.mkdtemp())
WIN_FILES = shutil.which("cmd.exe") is not None               # a command file is what a program is there
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
bin_ = tmp / "bin"; bin_.mkdir()
calls = tmp / "calls.jsonl"
(tmp / "program.py").write_text("import json, os, sys\nat = os.path.dirname(os.path.abspath(__file__))\n"
                                "with open(os.path.join(at, 'calls.jsonl'), 'a', encoding='utf-8') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                                "sys.exit(1 if os.path.exists(os.path.join(at, sys.argv[1] + '.no')) else 0)\n", encoding="utf-8")
for _a in O.APPS.values():
    if WIN_FILES:
        (bin_ / f"{_a['command']}.cmd").write_text(f'@"{sys.executable}" "{tmp / "program.py"}" {_a["command"]} %*\r\n', encoding="utf-8")
    else:
        (bin_ / _a["command"]).write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tmp / "program.py"}" {_a["command"]} "$@"\n', encoding="utf-8")
        (bin_ / _a["command"]).chmod(0o755)
only = str(bin_)


def called():
    got = [json.loads(x) for x in calls.read_text(encoding="utf-8").splitlines()] if calls.exists() else []
    calls.unlink(missing_ok=True)
    return got


# A Mac keeps other apps out of Downloads, Documents and the Desktop, and that is where people have what they downloaded (D251). Its
# rule is stood in for here on any computer: to open anything in one folder, or to look through it, is refused.
(tmp / "guard.py").write_text("""
import os, runpy, sys
shut, starter = os.path.join(os.path.realpath(sys.argv[1]), ""), sys.argv[2]
def hook(event, args):
    if event in ("open", "os.listdir", "os.scandir") and isinstance(args[0], str) and os.path.realpath(args[0]).startswith(shut):
        raise PermissionError(1, "Operation not permitted", args[0])
sys.addaudithook(hook)
sys.argv = [starter]
runpy.run_path(starter, run_name="__main__")
""", encoding="utf-8")
HELLO = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "codex-mcp-client", "version": "0"}}}
ONE = {"tally": ("tally_check", {"sample": True}, "5 claims checked"), "trial-plate": ("trial_gap", {"right_a": 71, "of_a": 100, "right_b": 64, "of_b": 100}, "can be luck")}


def environ(home):
    e = {k: v for k, v in os.environ.items() if k not in ("AISSAY_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "PYTHONPATH")}
    return {**e, "HOME": str(home), "USERPROFILE": str(home), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "AISSAY_DESK_NO_BROWSER": "1"}


def spoken(words, home, *messages):
    """What a program hears back from what it was told to start."""
    r = subprocess.run(words, input="".join(json.dumps(m) + "\n" for m in messages).encode("ascii"), capture_output=True, timeout=300, env=environ(home), cwd=str(tmp))
    return [json.loads(x) for x in r.stdout.decode("utf-8").splitlines()], r.stderr.decode("utf-8", "replace")


class Page:
    """The tool's page, started as a person starts it, and asked what its script asks."""

    def __init__(self, folder, command, home, *more):
        self.p = subprocess.Popen([sys.executable, str(folder / command), "--open", *more], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                  env={**environ(home), "PATH": only + os.pathsep + os.environ.get("PATH", ""), "PYTHONUNBUFFERED": "1", "AISSAY_DESK_QUIET": "120"}, cwd=str(tmp))
        self.port = self.key = None
        for line in self.p.stdout:
            m = re.search(r"http://127\.0\.0\.1:(\d+)/#(\S+)", line)
            if m:
                self.port, self.key = int(m.group(1)), m.group(2)
                break

    def ask(self, what, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=240)
        c.request("POST", "/api/" + what, json.dumps(body or {}), {"X-Key": self.key, "Content-Type": "application/json"})
        return json.loads(c.getresponse().read())

    def html(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("GET", "/")
        return c.getresponse().read().decode("utf-8")

    def end(self):
        self.p.terminate(); self.p.wait(timeout=60); self.p.stdout.close()


def tool(key):
    try:
        T = C.table(key)
    except FileNotFoundError:
        return None
    return T if T["server"]["name"] == key else None


found = {k: tool(k) for k in ("tally", "trial-plate")}
check("this folder is one of the two tools, or the tree they are made from", sum(v is not None for v in found.values()) in (1, 2))
for key, T in found.items():
    if T is None:
        continue
    who = T["server"]["title"]
    person = tmp / f"José O'Brien & co (2) {key}"; person.mkdir()
    at = person / ".aissay"
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(person)
    check(f"{who}: the words on its page are there, and the command it starts is this folder's", ([k for k in ("say", "ask", "reads") if len(T["page"][k]) < 20], (HERE / T["command"]).is_file(), who in T["page"]["ask"]), ([], True, True))

    # --- nothing before it is asked for ---
    A.look(T, at, only); A.freshen(T, VERSION, at)
    check("NOTHING IS WRITTEN BEFORE A PERSON ASKS FOR IT: not by looking for the programs, and not by opening the page", (at.exists(), called()), (False, []))

    # --- what a program is told to start ---
    starter = A.put(T, VERSION, at)
    h = at / key
    copy = h / (h / A.NOW).read_text(encoding="utf-8").strip()
    names = sorted(p.name for p in copy.iterdir())
    check("what a program is told to start is this Python and one small file, in the person's own AiSSAY folder", (A.start(T, at), starter), ({"command": A.this_python(), "args": [str(h / A.STARTER)]}, h / A.STARTER))
    check("  beside it is a copy of what the tool needs and nothing else: no suite, no picture, no record of ours",
          ([n for n in names if not n.endswith(".py") and n not in (C.TABLE_FILE, "VERSION", "LICENSE", "NOTICES.md") or n.startswith("test_")], T["command"] in names, T["worker"] in names, (copy / "VERSION").read_text(encoding="utf-8")),
          ([], True, True, VERSION + "\n"))
    check("  letter for letter", [n for n in names if n.endswith(".py") and (copy / n).read_bytes() != (HERE / n).read_bytes()], [])
    _when = {p: p.stat().st_mtime_ns for p in h.rglob("*") if p.is_file()}
    A.put(T, VERSION, at)
    check("  and the next time writes none of it again", {p: p.stat().st_mtime_ns for p in h.rglob("*") if p.is_file()}, _when)
    tell, args, word = ONE[key]
    words = [A.start(T, at)["command"], *A.start(T, at)["args"]]
    said, err = spoken(words, person, HELLO, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                       {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": tell, "arguments": args}})
    check(f"STARTED, IT IS {who.upper()}: it says so, it has every tool in the table, and it answers",
          (said[0]["result"]["serverInfo"]["name"], said[0]["result"]["serverInfo"]["version"], [t["name"] for t in said[1]["result"]["tools"]], word in said[2]["result"]["content"][0]["text"], said[2]["result"]["isError"])
          if len(said) == 3 else (said, err[-600:]), (key, VERSION, [t["name"] for t in T["tools"]], True, False))
    said, err = spoken([words[0], str(tmp / "guard.py"), str(HERE), words[1]], person, HELLO, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": tell, "arguments": args}})
    check("  and so it is with the folder it was downloaded to shut to it, as a Mac shuts Downloads and the Desktop to other apps",
          word in said[1]["result"]["content"][0]["text"] if len(said) == 2 else (said, err[-600:]))
    _mods = {p[:-3] for p in names if p.endswith(".py")}
    _seen = subprocess.run([sys.executable, "-c", "import importlib, sys; sys.path.insert(0, sys.argv[1]); [importlib.import_module(m) for m in sys.argv[2].split()]; "
                            "print(' '.join(sorted(m for m, x in list(sys.modules.items()) if str(getattr(x, '__file__', '') or '').startswith(sys.argv[3]))))", str(copy), " ".join(sorted(_mods)), str(HERE) + os.sep],
                           capture_output=True, text=True, timeout=120, env=environ(person), cwd=str(tmp))
    check("  every module of the copy is found in the copy, and none in the folder it came from", (_seen.returncode, _seen.stdout.strip()), (0, ""))

    # --- put in, and taken out ---
    r, got = A.add(T, VERSION, "codex", at, only), called()
    check("a program is told by its own command, and when is written down", (r, got, [x["id"] for x in A.look(T, at, only) if x["added"]]),
          ({"done": True}, [["codex", "mcp", "add", key, "--", *words]], ["codex"]))
    (tmp / "gemini.no").write_text("", encoding="utf-8")
    r = A.add(T, VERSION, "gemini", at, only); called()
    check("  one that will not take it: that is said, with what to type, and it is not counted as added", (r["refused"], f"gemini mcp add --scope user {key} " in r["command"], [x["id"] for x in A.look(T, at, only) if x["added"]]),
          ("that program did not take it", True, ["codex"]))
    (tmp / "gemini.no").unlink()
    check("  and it is taken out again", (A.remove(T, "codex", at, only), called(), [x["id"] for x in A.look(T, at, only) if x["added"]]), ({"done": True}, [["codex", "mcp", "remove", key]], []))
    check("a name that is not a program's is refused, and nothing is run", ([sorted(A.add(T, VERSION, x, at, only)) for x in ("", "codex; ls", None, "../codex", 7)], called()), ([["refused"]] * 5, []))
    (tmp / "a file").write_text("x", encoding="utf-8")
    check("where the person's own folder cannot be written to, no program is changed", (sorted(A.add(T, VERSION, "codex", tmp / "a file", only)), sorted(A.by_hand(T, VERSION, tmp / "a file")), called()), (["refused"], ["refused"], []))
    check("for a program there is no button for, it says what to start", A.by_hand(T, VERSION, at), {"name": key, **A.start(T, at)})

    # --- Claude's own app, which takes a file ---
    _real, _asked = (O.can_hand_over, O.hand_to_computer, A.claude_file), []
    try:
        O.hand_to_computer = lambda p, **k: (_asked.append(str(p)), True)[1]
        O.can_hand_over, A.claude_file = (lambda *a: True), (lambda T: tmp / "x.mcpb")
        r1 = A.add(T, VERSION, A.CLAUDE, at, only)
        A.claude_file = lambda T: None
        r2 = A.add(T, VERSION, A.CLAUDE, at, only)
        O.can_hand_over, A.claude_file = (lambda *a: False), (lambda T: tmp / "x.mcpb")
        r3 = A.add(T, VERSION, A.CLAUDE, at, only)
    finally:
        O.can_hand_over, O.hand_to_computer, A.claude_file = _real
    check("Claude's app is handed the file that adds it, where the file is here and the computer is of a kind that has the app; if not, it says where the file is",
          (r1, _asked, r2["link"], sorted(r3)), ({"done": True}, [str(tmp / "x.mcpb")], T["about"]["repository"] + "/raw/main/" + C.file_name(T).replace(" ", "%20"), ["link", "refused"]))

    # --- a newer one ---
    (copy / "VERSION").write_text("1.2.3\n", encoding="utf-8")
    _was = spoken(words, person, HELLO)[0]
    check("A NEWER ONE, OPENED ONCE, is the one that answers from then on, and nothing is added again",
          ([m["result"]["serverInfo"]["version"] for m in _was], A.freshen(T, VERSION, at), [m["result"]["serverInfo"]["version"] for m in spoken(words, person, HELLO)[0]]), (["1.2.3"], True, [VERSION]))
    now = h / (h / A.NOW).read_text(encoding="utf-8").strip()
    (now / "VERSION").write_text("999.0.0\n", encoding="utf-8")
    _when = {p: p.stat().st_mtime_ns for p in h.rglob("*") if p.is_file()}
    check("  an older one that is opened changes nothing", (A.freshen(T, VERSION, at), {p: p.stat().st_mtime_ns for p in h.rglob("*") if p.is_file()} == _when), (False, True))
    shutil.rmtree(now)
    check("  a copy that somebody deleted is left as it is by opening the page, and put back by adding it again", (A.freshen(T, VERSION, at), A.add(T, VERSION, "codex", at, only), [m["result"]["serverInfo"]["version"] for m in spoken(words, person, HELLO)[0]]),
          (False, {"done": True}, [VERSION]))
    called()

    # --- what is never done ---
    for rel in (".codex/config.toml", ".claude.json", ".gemini/settings.json", ".qwen/settings.json", ".config/opencode/opencode.json"):
        p = person / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('{"key": "SECRET"}', encoding="utf-8")
    opened, watching = [], [True]
    sys.addaudithook(lambda ev, a, w=watching, o=opened: o.append(str(a[0])) if w[0] and ev == "open" and isinstance(a[0], (str, bytes, os.PathLike)) else None)
    for a in O.APPS:
        A.add(T, VERSION, a, at, only); A.remove(T, a, at, only)
    A.look(T, at, only); A.freshen(T, VERSION, at)
    watching[0] = False
    check("NO OTHER PROGRAM'S SETTINGS ARE OPENED, to read or to write: they hold keys", (sorted({pathlib.Path(p).name for p in opened if str(person) in p and str(at) not in p}), any(A.ADDED in p for p in opened)), ([], True))
    called()

    # --- the page ---
    page = Page(HERE, T["command"], person, "--sample")
    try:
        html = page.html()
        check("the page has a button for it, and says what is written where and what an assistant will read, before anything is pressed",
              ("Add to your assistant" in html, ".aissay folder in your home folder" in html, T["page"]["reads"] in html, "@ADDING@" in html), (True, True, True, False))
        got = page.ask("apps")
        check("  it is told of each program that is here, and what a person does for that one to know", ([x["id"] for x in got["apps"] if x["id"] in O.APPS] and sorted(x["id"] for x in got["apps"]), [x["again"] for x in got["apps"] if len(x["again"]) < 15]), (sorted(O.APPS), []))
        check("  pressed, it is added; pressed again, it is taken out", (page.ask("add", {"id": "codex"}), [x["id"] for x in page.ask("apps")["apps"] if x["added"]], page.ask("remove", {"id": "codex"}), [c[:3] for c in called()]),
              ({"done": True}, ["codex"], {"done": True}, [["codex", "mcp", "add"], ["codex", "mcp", "remove"]]))
        check("  and nothing else the page could send reaches a command", ([sorted(page.ask("add", {"id": x})) for x in ("codex & calc", ["codex"], {"id": "codex"}, None)], sorted(page.ask("add", {"command": "x", "name": "y"})), called()), ([["refused"]] * 4, ["refused"], []))
        check("  for any other app it says what to start", page.ask("byhand")["args"], [str(h / A.STARTER)])
    finally:
        page.end()
    other = Page(h / (h / A.NOW).read_text(encoding="utf-8").strip(), T["command"], person)
    try:
        check("the page opens from the copy as well, which is where an assistant opens it from", (other.port is not None, [x["id"] for x in other.ask("apps")["apps"]] != []), (True, True))
    finally:
        other.end()

    # --- typed ---
    def typed(*args):
        r = subprocess.run([sys.executable, str(HERE / T["command"]), *args], capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=str(tmp),
                           env={**environ(person), "PATH": only + os.pathsep + os.environ.get("PATH", "")})
        return r.returncode, r.stdout + r.stderr
    one, two, three, four, five = typed("--add", "ChatGPT"), typed("--apps"), typed("--remove", "codex"), typed("--add", "a toaster"), typed("--add", "other")
    check("typed, it does what the button does, by any name a person has for the program, and says what to do next",
          (one[0], f"{who} is in " in one[1], T["page"]["ask"] in one[1], two[0], "added 20" in two[1], three[0], "out of" in three[1], four[0], "none of the programs" in four[1], five[0], f'"{key}"' in five[1]),
          (0, True, True, 0, True, 0, True, 2, True, 0, True))
    called()
    shutil.rmtree(at)
    check("  and to ask which programs are here writes nothing", (typed("--apps")[0], at.exists(), called()), (0, False, []))

# --- which Python, and which program -------------------------------------------------------------------
_was = (sys.prefix, getattr(sys, "_base_executable", None))
try:
    sys.prefix, sys._base_executable = sys.base_prefix + "-made-for-a-while", sys.executable
    first = A.this_python()
    sys._base_executable = str(tmp / "no such python")
    second = A.this_python()
finally:
    sys.prefix, sys._base_executable = _was
check("a Python that was made for a while, as `uvx` makes one, is not what a program is told to start: the one it was made from is, where that is still there", (first, second), (sys.executable, os.path.abspath(sys.executable)))
check("a program goes by any name a person has for it", [A.named(x) for x in ("ChatGPT", "chatgpt", "Codex", "Claude", "claude app", "Claude Code", "claude-code", "GitHub Copilot CLI", "copilot", "Gemini CLI", "gemini", "Grok Build", "Kilo", "", "x", "!!")],
      ["codex", "codex", "codex", A.CLAUDE, A.CLAUDE, "claude-code", "claude-code", "copilot", "copilot", "gemini", "gemini", "grok", "kilo", None, None, None])
check("versions are held against each other as numbers", (A._number("20.9.1") < A._number("20.15.0"), A._number("20.15.0\n") == A._number("20.15.0")), (True, True))

for _ in range(20):                                           # a program that has just ended can hold its folder a moment longer on Windows
    shutil.rmtree(tmp, ignore_errors=True)
    if not tmp.exists():
        break
    time.sleep(0.25)
if len(RAN) < FLOOR:
    fails.append(f"only {len(RAN)} checks ran; this suite has at least {FLOOR}")
if fails:
    print("failed:", fails)
print(f"ALL TOOLS-APPS TESTS PASS ({len(RAN)} checks)" if not fails else f"FAIL: {len(fails)}")
sys.exit(1 if fails else 0)
