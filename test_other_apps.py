# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
test_other_apps.py — a helper of ours put into another assistant on this computer.

A person presses one button and a program they already have is changed. So
this suite is about what is run, where, and what is left behind: the
program's own command and nothing else, in the person's home folder, with
nobody asked anything; the same answer pressed twice; and a line to type
that does what the button does. It is the part that Cupel, Tally and Trial
Plate share. The programs themselves are run for real in each tool's own
lab, on three kinds of computer; here each is a small one that writes down
how it was called.
"""
import json, os, pathlib, re, shlex, shutil, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import other_apps as O                                        # noqa: E402
FLOOR = 58
RAN, fails = [], []


def check(name, got, want=True):
    RAN.append(name)
    if got != want:
        fails.append(name)
        print(f" FAIL {name}: got {got!r} want {want!r}")


tmp = pathlib.Path(tempfile.mkdtemp())


def children_observable() -> bool:
    """Whether a program can be started here and its answer read: a phone's Python cannot."""
    try:
        return subprocess.run([sys.executable, "-c", "print(7)"], capture_output=True, timeout=60).stdout.strip() == b"7"
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


WIN_FILES = shutil.which("cmd.exe") is not None               # a command file is what a program is there
bin_ = tmp / "bin"; bin_.mkdir()
calls = tmp / "calls.jsonl"
(tmp / "program.py").write_text('''\
import json, os, sys
at = os.path.dirname(os.path.abspath(__file__))
name, args = sys.argv[1], sys.argv[2:]
rule = json.load(open(os.path.join(at, "rules.json"), encoding="utf-8")).get(name, {})
has = os.path.join(at, name + ".has")
with open(os.path.join(at, "calls.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"name": name, "args": args, "cwd": os.getcwd(), "typed": sys.stdin.read()}) + "\\n")
if "remove" in args:
    there = os.path.exists(has)
    if there: os.remove(has)
    sys.exit(0 if there else 1)
if rule.get("no"): print("a page of red text"); sys.exit(1)
if rule.get("once") and os.path.exists(has): print("cupel is there already"); sys.exit(1)
open(has, "w").close()
''', encoding="utf-8")


def program(name, **rule):
    rules = json.loads((tmp / "rules.json").read_text(encoding="utf-8")) if (tmp / "rules.json").exists() else {}
    (tmp / "rules.json").write_text(json.dumps({**rules, name: rule}), encoding="utf-8")
    if WIN_FILES:
        (bin_ / f"{name}.cmd").write_text(f'@"{sys.executable}" "{tmp / "program.py"}" {name} %*\r\n', encoding="utf-8")
    else:
        (bin_ / name).write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tmp / "program.py"}" {name} "$@"\n', encoding="utf-8")
        (bin_ / name).chmod(0o755)


def called():
    got = [json.loads(x) for x in calls.read_text(encoding="utf-8").splitlines()] if calls.exists() else []
    calls.unlink(missing_ok=True)
    return got


# --- the table --------------------------------------------------------------------------------
check("ten programs, each with the command that adds a helper, and what it is called and what to start said once in it",
      (len(O.APPS), [a for a, A in O.APPS.items() if sum(A["add"].count(x) for x in ("{run}", "{typed}", "{quoted}")) != 1 or A["add"].count("{name}") != 1]), (10, []))
check("  each is taken out by its own command, or is one that has none, and then the file it is in is named",
      [a for a, A in O.APPS.items() if (A["remove"] is None) == (A.get("settings") is None) or A["remove"] is not None and A["remove"][-1] != "{name}"], [])
check("  what each calls itself is one program's and no other's",
      [(a, b) for a, A in O.APPS.items() for b, B in O.APPS.items() if a != b and any(x in y for x in A["says"] for y in B["says"])], [])
check("a program is called what people call it, by the name it gives itself; one that is not in the table keeps its own; none is nothing",
      [O.called(n) for n in ("codex-mcp-client", "Claude-Code", "claude-ai", "gemini-cli-mcp-client-cupel", "qwen-cli-mcp-client-cupel", "LM Studio", "", None, "x" * 90)],
      ["Codex", "Claude Code", "Claude", "Gemini CLI", "Qwen Code", "LM Studio", "", "", "x" * 40])

# --- a copy, where another program can start it -------------------------------------------------
at = tmp / "kept"
two_files = {"a.py": b"print(1)\n", "b.json": b"{}"}
one = O.keep(at, two_files)
check("the files another program starts are put in a folder of their own, letter for letter, named by what is in them",
      ({p.name: p.read_bytes() for p in (at / one).iterdir()}, bool(re.fullmatch(r"[0-9a-f]{16}", one))), (two_files, True))
_when = {p.name: p.stat().st_mtime_ns for p in (at / one).iterdir()}
check("  the same files again are the same folder, and nothing is written", (O.keep(at, two_files), {p.name: p.stat().st_mtime_ns for p in (at / one).iterdir()}), (one, _when))
(at / one / "a.py").write_bytes(b"half"); (at / one / "b.json").unlink(); O.keep(at, two_files)
check("  one that is spoiled, or gone, is put right", {p.name: p.read_bytes() for p in (at / one).iterdir()}, two_files)
(at / "notes").mkdir(); (at / "now").write_text("x", encoding="utf-8")
for _i, _old in enumerate(("0000000000000001", "0000000000000002", "0000000000000003")):
    (at / _old).mkdir(); os.utime(at / _old, (1_700_000_000 + _i,) * 2)
new = O.keep(at, {**two_files, "a.py": b"print(2)\n"})
check("  a newer one is a folder more: the one before it stays, for a helper that is still running on it, what is older goes, and nothing else there is touched",
      (sorted(p.name for p in at.iterdir()), new != one), (sorted([new, one, "notes", "now"]), True))

# --- the button --------------------------------------------------------------------------------
home = tmp / "a home, with spaces & such"; home.mkdir()
os.environ["HOME"] = os.environ["USERPROFILE"] = str(home)    # where a program's own command is run
w = {"command": os.path.abspath(sys.executable), "args": [str(home / ".aissay" / "a-tool" / "start.py")]}
only, note = str(bin_), home / "added.json"


def add(app, path=only, run=None):
    return O.add(app, "a-tool", w, note, path, run)


if not children_observable():
    print("SKIP: no program can be started here, and this is about starting one")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"ALL OTHER-APPS TESTS PASS ({len(RAN)} checks, and the rest need a computer that can start a program)" if not fails else f"FAIL: {len(fails)}")
    sys.exit(1 if fails else 0)
for a in O.APPS:
    program(O.APPS[a]["command"])
called()
two = [w["command"], *w["args"]]
WORDS = {"{name}": ["a-tool"], "{run}": two, "{typed}": [O._as_typed(x) for x in two], "{quoted}": [f'"{x}"' if WIN_FILES and re.search(r"[^\w:./\\~-]", x) else x for x in two]}
for a, A in O.APPS.items():
    r, got = add(a), called()
    want = [y for x in A["add"] for y in WORDS.get(x, [x])]
    check(f"{A['name']}: the button runs its own command once, as the table has it, in the person's home folder, with nobody at its keyboard",
          (r, [(c["name"], c["args"], os.path.realpath(c["cwd"]), c["typed"]) for c in got]), ({"done": True}, [(A["command"], want, os.path.realpath(home), "")]))
rows = O.look(note, only)
check("each that is here is told of in the table's order, with when it was added", ([r["id"] for r in rows], all(r["added"] for r in rows)), (list(O.APPS), True))
check("  and none where none is", O.look(tmp / "no note", str(tmp / "empty")) if not any(shutil.which(A["command"], path=os.pathsep.join(O._places())) for A in O.APPS.values()) else [], [])
for a in O.APPS:
    r, A = O.remove(a, "a-tool", w, note, only), O.APPS[a]
    check(f"{A['name']}: taken out " + ("by its own command, once" if A["remove"] else "by the person, in the file that is named: nothing is run, and it is no longer counted as added"),
          (r, [(c["name"], c["args"]) for c in called()], [x["added"] for x in O.look(note, only) if x["id"] == a]),
          ({"done": True}, [(A["command"], [WORDS.get(x, [x])[0] for x in A["remove"]])], [None]) if A["remove"] else ({"done": True, "by_hand": A["settings"]}, [], [None]))

# --- pressed again, and refused ----------------------------------------------------------------
program("claude", once=True); (tmp / "claude.has").write_text("", encoding="utf-8")
r = add("claude-code")
check("a program that refuses a name it has: what is there is taken out and it is put in once more, so what it starts is this one",
      (r, [c["args"][1] for c in called()]), ({"done": True}, ["add", "remove", "add"]))
program("droid", no=True); (tmp / "droid.has").unlink(missing_ok=True)
r = add("droid")
check("a program that will not take it: that is said, with what a person can type, and none of its own words reach the page",
      (r["refused"], r["command"].startswith("droid mcp add a-tool "), "red text" in json.dumps(r), [c["args"][1] for c in called()]), ("that program did not take it", True, False, ["add", "remove"]))
by_button, by_hand = {}, {}
for a, A in O.APPS.items():
    program(A["command"])
    add(a)
    by_button[a] = [c["args"] for c in called()]
    program(A["command"], no=True); (tmp / f"{A['command']}.has").unlink(missing_ok=True)
    line = add(a)["command"]
    called(); program(A["command"])
    subprocess.run(line, shell=True, env={**os.environ, "PATH": only + os.pathsep + os.environ.get("PATH", "")}, stdin=subprocess.DEVNULL, timeout=120)
    by_hand[a] = [c["args"] for c in called()]
check("  and that line, typed in this computer's own terminal, gives each of the ten the words the button gives it, though the path has spaces and an & in it",
      ([a for a in O.APPS if by_button[a] != by_hand[a]], sum(map(len, by_hand.values())), "& such" in w["args"][0]), ([], 10, True))
# Droid makes one line of the words it is given, takes an outermost pair of quotes off each, and takes the line apart as a terminal
# would. "added", it said, and what it had written down was C:UsersSamstart.py: found on GitHub's Windows machine, 31 December 2026.
told = by_button["droid"][0]
check("Droid is given its words as somebody would type them, so that when it takes them apart again they are the two words it was given",
      (told[:3], shlex.split(" ".join(told[3:])), [x for x in told if x[:1] in "'\""]), (["mcp", "add", "a-tool"], [w["command"], *w["args"]], []))
hard = [r"C:\Program Files (x86)\Python313\python.exe", r"C:\Users\Sam O'Brien\.aissay\cupel-mcp.py", r"\\server\people\josé & ana\a.py", "/Users/a b/$HOME/`x`;|<>*?[]{}~#!\"q\"^/a.py", "/usr/bin/python3"]
check("  whatever is in a path", ([shlex.split(O._as_typed(x)) for x in hard], O._as_typed(hard[-1])), ([[x] for x in hard], hard[-1]))
r = add("cline", str(tmp / "empty")) if not O.find("cline", str(tmp / "empty")) else {}
check("a program that is not here is not run, and that is said", (r.get("refused"), called()), ("that program is not on this computer", []))
check("a name that is not in the table is refused, whatever it is", ([sorted(add(x)) for x in ("", "codex; rm -rf ~", None, "../codex")], called()), ([["refused"]] * 4, []))


def never(cmd, **k):
    raise subprocess.TimeoutExpired(cmd, k["timeout"])


how = []
add("codex", run=lambda cmd, **k: how.append((k["stdin"], k["cwd"], k["timeout"])) or subprocess.CompletedProcess(cmd, 0))
check("a program's command is given nobody's keyboard, the person's home folder and a time, whatever this was started with",
      how, [(subprocess.DEVNULL, str(pathlib.Path.home()), O.TIMEOUT)])
r = add("codex", run=never)
check("a program that never comes back is stopped after a time, and it is the same answer", (r["refused"], O.TIMEOUT <= 180), ("that program did not take it", True))

# --- a command file, as most of these are on Windows ---------------------------------------------
check("a program that is a program is given its words one by one, and no command interpreter sees them", O._line("/x/codex", ["mcp", "a b&c"]), ["/x/codex", "mcp", "a b&c"])
os.environ["COMSPEC"], _was = "C:\\Windows\\cmd.exe", os.environ.get("COMSPEC")
check("  one that is a command file is given each word in quotes, where a `&` in the name of a folder is part of the name",
      O._line("C:\\npm\\codex.CMD", ["mcp", "C:\\Users\\Tom & Jerry\\x.py"]), '"C:\\Windows\\cmd.exe" /d /s /c ""C:\\npm\\codex.CMD" "mcp" "C:\\Users\\Tom & Jerry\\x.py""')


def reads(line):
    """[(a word as the program gets it, whether Windows's command interpreter saw all of it inside quotes)] for a line of its kind."""
    words, i = [], 0
    while i < len(line):
        if line[i] == " ":
            i += 1
            continue
        word, held, cmd, own = "", True, False, False    # cmd: the interpreter turns at every quote. own: a program takes "" inside a pair for one
        while i < len(line) and (own or line[i] != " "):
            c = line[i]
            if c == '"' and own and line[i + 1:i + 2] == '"':
                word += '"'
                i += 2
                continue
            if c == '"':
                cmd = own = not own
            else:
                word, held = word + c, held and cmd
            i += 1
        words.append((word, held))
    return words


check("  a name needs quotes for more than a space", [O._in_quotes(f"C:\\Users\\{x}\\a.py")[:1] for x in ("R&D", "Sam(2)", "a^b", "a;b", "a,b", "O'Brien", "José", "sam-1.b_c~2")],
      ['"'] * 6 + ["C"] * 2)
line = O._line("C:\\npm\\cline.cmd", ["mcp", "add", "--yes", "a-tool", "--", O._in_quotes("C:\\Users\\Sam Lee & Co\\python.exe"), O._in_quotes("C:\\Users\\SAMLEE~1\\cupel-mcp.py")])
inner = line[len('"C:\\Windows\\cmd.exe" /d /s /c "'):-1]
check("Cline on Windows starts a helper as one line with no quotes in it, so where a name needs them they are part of the word it is given; and one that needs none has none",
      (reads(inner)[-3:], '"""C:\\Users\\Sam Lee & Co\\python.exe"""' in inner),
      ([("--", True), ('"C:\\Users\\Sam Lee & Co\\python.exe"', True), ("C:\\Users\\SAMLEE~1\\cupel-mcp.py", True)], True))
check("  and the line a person is shown there gives it the same", [x for x, _ in reads(O._shown(["cline", "mcp", O._in_quotes("C:\\a b\\c.py")]))], ["cline", "mcp", '"C:\\a b\\c.py"'])
os.environ.update({"COMSPEC": _was} if _was else {}); os.environ.pop("COMSPEC", None) if not _was else None
check("  and nowhere else is a quote part of the word", O._in_quotes("/Users/a b/c.py") if not WIN_FILES else "/Users/a b/c.py", "/Users/a b/c.py")


def refused(*a):
    try:
        O._line(*a); return False
    except OSError:
        return True


check("  and a name quotes do not hold is not run at all", [refused("C:\\codex.cmd", [x]) for x in ("100%PATH%", "a\nb", "a\rb")], [True] * 3)
check("  while a quote in one opens nothing: what comes after it is still inside", reads(O._line("C:\\codex.cmd", ['a"&calc.exe&"b', '"&c'])[len('"cmd.exe" /d /s /c "'):-1])[-2:] if "COMSPEC" not in os.environ else [('a"&calc.exe&"b', True), ('"&c', True)],
      [('a"&calc.exe&"b', True), ('"&c', True)])

# --- ChatGPT's app --------------------------------------------------------------------------------
# WHERE IN THE APP ITS CODEX IS HAS MOVED (20.13.2, D250). On a Mac it was `Resources/codex`; on the founder's it was
# `Resources/codex-cli/bin/codex`, and the page told him that ChatGPT was not on his computer.
_was = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE")}
os.environ["HOME"] = os.environ["USERPROFILE"] = str(tmp / "a mac")
_res = tmp / "a mac" / "Applications" / "ChatGPT.app" / "Contents" / "Resources"
_mine = [x for x in O.CHATGPT if x.startswith("~")]           # those in this home: whoever runs this may have the app
_found = []
for _at in ("codex-cli/bin/codex", "codex-cli/CodexCLI.app/Contents/MacOS/codex", "codex", "wherever-next/bin/codex", "wherever-next/codex"):
    f = _res / _at; f.parent.mkdir(parents=True); f.write_text("#!/bin/sh\n", encoding="utf-8"); f.chmod(0o755)
    _found.append(pathlib.Path(O.chatgpt(_mine) or "nowhere") == f)
    shutil.rmtree(_res)
check("ChatGPT's app is found by its Codex: where it is now, where it was, and in a folder it has not been in yet", _found, [True] * 5)
for _at in ("codex-cli/bin/codex", "codex"):
    f = _res / _at; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("#!/bin/sh\n", encoding="utf-8"); f.chmod(0o755)
check("  with both there, the newer place", pathlib.Path(O.chatgpt(_mine)), _res / "codex-cli" / "bin" / "codex")
(_res / "codex").unlink()
try:
    (_res / "codex").symlink_to(tmp / "nothing there"); (_res / "codex-cli" / "bin" / "codex").unlink()
except OSError:                                               # this computer makes no such links, and then there is none to be misled by
    (_res / "codex-cli" / "bin" / "codex").unlink()
check("  a name that leads nowhere, as an update leaves one, is not it", O.chatgpt(_mine), None)
check("  the older app, called Codex, is looked for as well, and the one for everybody on the computer before a person's own",
      ([x for x in O.CHATGPT if x.endswith("/Codex.app/Contents/Resources/codex-cli/bin/codex")], O.CHATGPT[0]), (["/Applications/Codex.app/Contents/Resources/codex-cli/bin/codex", "~/Applications/Codex.app/Contents/Resources/codex-cli/bin/codex"],
                                                                                                                        "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"))
for k, v in _was.items():
    os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
check("a person is told of ChatGPT by its own name: with the app and nothing else, nobody knows that Codex is theirs", (O.known()[1:3], len(O.known()), len(set(O.known()))), (["ChatGPT", "Codex"], 11, 11))
app = tmp / "ChatGPT.app"; (app / "v1").mkdir(parents=True); (app / "v2").mkdir()
for i, v in enumerate(("v1", "v2")):
    f = app / v / "codex.exe"; f.write_text("x", encoding="utf-8"); f.chmod(0o755); os.utime(f, (1_700_000_000 + i, 1_700_000_000 + i))
check("the codex inside ChatGPT's app is found, the newest where its app keeps more than one", O.chatgpt((str(tmp / "nowhere" / "codex"), str(app / "*" / "codex.exe"))), str(app / "v2" / "codex.exe"))
check("  and none is none, and a name that is not a place on this computer is no error", O.chatgpt(("$NO_SUCH_THING/x/codex.exe", "~/no such app/codex")), None)
_real = O.chatgpt
O.chatgpt = lambda: str(app / "v2" / "codex.exe")
try:
    r = next(x for x in O.look(note, only) if x["id"] == "codex")
    check("  where the app is, the row is both of theirs, because they share one setting", (r["name"], r["shared"]), ("ChatGPT and Codex", True))
    check("  and with no `codex` command of its own on the computer, the app's is the one that is run", O.find("codex", str(tmp / "empty")), str(app / "v2" / "codex.exe"))
    _ran = []
    _no = add("codex", str(tmp / "empty"), run=lambda cmd, **k: (_ran.append(cmd[0]), subprocess.CompletedProcess(cmd, 1))[1])
    check("  if it does not take it, what the page says to type is that one, by its whole path: there is no `codex` to type", (set(_ran), str(app / "v2" / "codex.exe") in _no.get("command", ""), _no.get("command", "").startswith("codex")),
          ({str(app / "v2" / "codex.exe")}, True, False))
finally:
    O.chatgpt = _real

# --- a file, handed to the computer -----------------------------------------------------------------
_ran = []
_say = lambda rc: lambda cmd, **k: (_ran.append(cmd), subprocess.CompletedProcess(cmd, rc))[1]      # noqa: E731
check("a file is handed to a Mac by its own `open`, by its whole path, and to Windows by its shell, as one word; and a computer that did not take it says so",
      (O.hand_to_computer("/a b/x.mcpb", platform="darwin", run=_say(0)), _ran, O.hand_to_computer("/x", platform="darwin", run=_say(1)), O.hand_to_computer("C:\\x.mcpb", platform="win32", startfile=_ran.append), _ran[-1]),
      (True, [["/usr/bin/open", "/a b/x.mcpb"], ["/usr/bin/open", "/x"], "C:\\x.mcpb"], False, True, "C:\\x.mcpb"))
check("  anywhere else nothing is run", (O.hand_to_computer("/x", platform="linux", run=_say(0)), len(_ran), [O.can_hand_over(p) for p in ("darwin", "win32", "linux")]), (False, 3, [True, True, False]))

# --- what is never done -----------------------------------------------------------------------------
SRC = (HERE / "other_apps.py").read_text(encoding="utf-8")
check("NO OTHER PROGRAM'S SETTINGS ARE OPENED, to read or to write: they hold keys. The one file it opens is its own note of what was added",
      (re.findall(r"\bopen\(", SRC), sorted(set(re.findall(r"(\w+)\.(?:read_text|write_text)\(", SRC)))), ([], ["note", "p"]))

shutil.rmtree(tmp, ignore_errors=True)
if len(RAN) < FLOOR:
    fails.append(f"only {len(RAN)} checks ran; this suite has at least {FLOOR}")
if fails:
    print("failed:", fails)
print(f"ALL OTHER-APPS TESTS PASS ({len(RAN)} checks)" if not fails else f"FAIL: {len(fails)}")
sys.exit(1 if fails else 0)
