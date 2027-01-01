# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
other_apps.py — a helper of ours put into the other assistants on this computer.

Cupel, Tally and Trial Plate each have a helper that a person's own assistant
can ask. Most programs with an assistant in them can start a helper of this
kind (an MCP server), and ten of them have a command that adds one. What is
the same for all three tools is here, once: which ten, where each of them is
on this computer, what its command is, how a word has to be written for it,
and what a person types where a button cannot do it. cupel_apps.py has what
is Cupel's own, and tools_apps.py what is Tally's and Trial Plate's.

IT IS THE PROGRAM'S OWN COMMAND that is run, so what is changed is changed by
the program itself, in its own settings, and its own command takes it out
again. No other program's settings are opened here, to read them or to write
them: they hold keys.

Standard library only.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys

TIMEOUT = 120                            # a program's own command, on a slow computer, the first time it is run
PLAIN = re.compile(r"[\w:./\\~-]+")       # a word none of Windows's terminals does anything to

# id: what it is called by the people who use it, its command, what adds a helper ({name} is what the helper is called there; {run}
# is what to start, in two words; {typed} and {quoted} are the same two for a program that takes them apart again, `_as_typed` and
# `_in_quotes`), what takes it out again, and the name the program gives itself when it reaches a helper. Each of these was run for
# real, in a home of its own, with a stand-in for its model: a helper added, asked and answered in a job, and taken out again. The
# lab that does it is in each tool's repository, and runs there again every week with the newest of each.
APPS = {
    "claude-code": {"name": "Claude Code", "command": "claude", "add": ["mcp", "add", "--scope", "user", "{name}", "--", "{run}"],
                    "remove": ["mcp", "remove", "--scope", "user", "{name}"], "says": ("claude-code",)},
    "codex": {"name": "Codex", "command": "codex", "add": ["mcp", "add", "{name}", "--", "{run}"], "remove": ["mcp", "remove", "{name}"], "says": ("codex",)},
    "gemini": {"name": "Gemini CLI", "command": "gemini", "add": ["mcp", "add", "--scope", "user", "{name}", "{run}"],
               "remove": ["mcp", "remove", "--scope", "user", "{name}"], "says": ("gemini",)},
    "copilot": {"name": "GitHub Copilot CLI", "command": "copilot", "add": ["mcp", "add", "{name}", "--", "{run}"], "remove": ["mcp", "remove", "{name}"], "says": ("copilot",)},
    "grok": {"name": "Grok Build", "command": "grok", "add": ["mcp", "add", "--scope", "user", "{name}", "--", "{run}"],
             "remove": ["mcp", "remove", "--scope", "user", "{name}"], "says": ("grok",)},
    "qwen": {"name": "Qwen Code", "command": "qwen", "add": ["mcp", "add", "--scope", "user", "{name}", "{run}"],
             "remove": ["mcp", "remove", "--scope", "user", "{name}"], "says": ("qwen",)},
    "droid": {"name": "Droid", "command": "droid", "add": ["mcp", "add", "{name}", "{typed}"], "remove": ["mcp", "remove", "{name}"], "says": ("droid", "factory")},
    "opencode": {"name": "OpenCode", "command": "opencode", "add": ["mcp", "add", "{name}", "--", "{run}"], "remove": None, "settings": "~/.config/opencode/opencode.json", "says": ("opencode",)},
    "kilo": {"name": "Kilo Code", "command": "kilo", "add": ["mcp", "add", "{name}", "--", "{run}"], "remove": None, "settings": "~/.config/kilo/kilo.json", "says": ("kilo",)},      # (these two have no command for that, so where it is
    # written down is said, and the person takes it out: another program's settings are not opened from here)
    "cline": {"name": "Cline", "command": "cline", "add": ["mcp", "add", "--yes", "{name}", "--", "{quoted}"], "remove": ["mcp", "remove", "{name}"], "says": ("cline",)},
}


# ChatGPT's app for a computer has Codex in it, and the two share one setting (OpenAI's guide to MCP servers, read on 31 December
# 2026). So where the app is, what adds a helper to Codex adds it to both, and where there is no `codex` command the app's own is used.
# We have tried Codex. We have not tried the app, and each tool's page says so.
# WHERE IN THE APP IT IS MOVES. On a Mac it was `Resources/codex`, and by the end of 2026 it is `Resources/codex-cli/bin/codex`.
# Cupel knew the first alone, and told a person who had the app that it was not on his computer (D250). So the newest place is
# looked in first, then the older ones, then whatever folder beside them has a program of that name, for the next time it moves.
CHATGPT = (*(f"{at}/{app}.app/Contents/Resources/{part}" for part in ("codex-cli/bin/codex", "codex-cli/CodexCLI.app/Contents/MacOS/codex", "codex", "*/bin/codex", "*/codex")
             for at in ("/Applications", "~/Applications") for app in ("ChatGPT", "Codex")),                                   # a Mac; an older one is called Codex
           "$LOCALAPPDATA/OpenAI/Codex/bin/codex.exe", "$LOCALAPPDATA/OpenAI/Codex/bin/*/codex.exe")                           # Windows


def chatgpt(places=CHATGPT):
    """The `codex` inside ChatGPT's app on this computer, or None."""
    import glob
    for p in places:
        there = [f for f in glob.glob(os.path.expanduser(os.path.expandvars(p))) if os.path.isfile(f) and os.access(f, os.X_OK)]
        if there:
            return max(there, key=os.path.getmtime)      # its app keeps one for each version it had
    return None


def known() -> list:
    """Every program there is a button for, by the name a person has for it.
    ChatGPT is one of them: a person who has its app and nothing else does
    not know that Codex is theirs."""
    return [n for a, A in APPS.items() for n in ((("ChatGPT",) if a == "codex" else ()) + (A["name"],))]


def called(name) -> str:
    """What people call a program, from the name it gives itself; one that is
    not in the table keeps its own. "" for a record with none: it is from
    before 20.13.0, or its assistant did not come by this way."""
    n = " ".join(str(name or "").split())
    for A in APPS.values():
        if any(x in n.lower() for x in A["says"]):
            return A["name"]
    return "Claude" if "claude" in n.lower() else n[:40]


def _places() -> list:
    """Where programs land that a window opened by a double-click may not
    have been told of: those of these places that are on this computer."""
    h = pathlib.Path.home()
    own = [pathlib.Path(os.environ[k]) / rest for k, rest in (("APPDATA", "npm"), ("LOCALAPPDATA", "Programs"), ("LOCALAPPDATA", "Programs/OpenAI/Codex/bin"), ("LOCALAPPDATA", "Microsoft/WinGet/Links"))
           if os.environ.get(k)]
    node = sorted((h / ".nvm" / "versions" / "node").glob("*/bin"), reverse=True)[:3]
    return [str(p) for p in (h / ".local/bin", h / ".npm-global/bin", h / ".bun/bin", h / ".volta/bin", *node, "/opt/homebrew/bin", "/usr/local/bin",
                             h / ".claude/local", *own, h / "scoop/shims") if os.path.isdir(p)]


def _command(app, path=None):
    """Where a program's own command is, or None."""
    return shutil.which(APPS[app]["command"], path=path if path is not None else os.pathsep.join([os.environ.get("PATH", ""), *_places()]))


def find(app, path=None):
    """Where a program is on this computer, or None."""
    return _command(app, path) or (chatgpt() if app == "codex" else None)


def _read(p) -> dict:
    try:
        got = json.loads(p.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def keep(at, data: dict) -> str:
    """Put the files another program starts into a folder of their own under
    `at`, and say which folder: one for each version, named by what is in it,
    so that a helper that is running is never left with half of another. The
    one before is kept for the same reason, and what is older goes."""
    at = pathlib.Path(at)
    which = hashlib.sha256("".join(f"{n} {hashlib.sha256(d).hexdigest()}\n" for n, d in sorted(data.items())).encode()).hexdigest()[:16]
    (at / which).mkdir(parents=True, exist_ok=True)
    for name, d in data.items():
        p = at / which / name
        if not p.is_file() or p.read_bytes() != d:
            q = at / which / f"{name}.{os.getpid()}.new"
            q.write_bytes(d)
            os.replace(q, p)
    others = [x for x in at.iterdir() if x.is_dir() and x.name != which and re.fullmatch(r"[0-9a-f]{16}", x.name)]
    for old in sorted(others, key=lambda x: x.stat().st_mtime, reverse=True)[1:]:
        shutil.rmtree(old, ignore_errors=True)
    return which


def _line(where, args):
    """What is run. On Windows most of these programs are a `.cmd` file, which
    Windows gives to its command interpreter, and to that one a `&` or a `^`
    in an argument is a command of its own unless the argument is in quotes.
    So each is in quotes there. Quotes do not hold a `%`; a path with one in
    it is not run, and the page shows what to type."""
    if not where.lower().endswith((".cmd", ".bat")):
        return [where, *args]
    if any(c in a for a in (where, *args) for c in "%\r\n"):
        raise OSError("a name that a command file cannot be given")
    return '"' + os.environ.get("COMSPEC", "cmd.exe") + '" /d /s /c "' + " ".join(map(_one, (where, *args))) + '"'


def _one(word: str) -> str:
    """A word in quotes for Windows's command interpreter. A quote that is
    part of the word (`_in_quotes`) is two of them there: the interpreter
    never sees the word outside a pair, and the program sees one."""
    return '"' + word.replace('"', '""') + '"'


def _as_typed(word: str) -> str:
    """A word the way somebody would type it in a terminal. Droid puts the
    words it is given into one line and takes that apart again by a
    terminal's rules: every stroke of a Windows path was gone from what it
    had written down, and a space in a person's name made two words of one.
    It said "added", and never started anything (GitHub's Windows machine,
    31 December 2026). Quotes do not help: it takes the outermost pair off."""
    return re.sub(r"([^\w@%+=:,./-])", r"\\\1", word)


def _in_quotes(word: str) -> str:
    """A word as Cline has to write it down on Windows, where it starts a
    helper as one line for the command interpreter and puts no quotes in it:
    from a home folder called "Sam Lee" nothing was started, and it said
    nothing (GitHub's Windows machine, 31 December 2026). A name with nothing
    in it that needs them is left as it is, and so is every one elsewhere."""
    return f'"{word}"' if os.environ.get("COMSPEC") and not PLAIN.fullmatch(word) else word


def _shown(words) -> str:
    """The same words, as a person types them in a terminal of their own.
    Windows names its command interpreter, and both of its terminals take a
    pair of double quotes."""
    if os.environ.get("COMSPEC"):
        return " ".join(x if PLAIN.fullmatch(x) else _one(x) for x in words)
    return shlex.join(words)


def ask(app, what, name, start, path=None, run=None) -> dict:
    """Run one program's own command: `what` is "add" or "remove", `name` is
    what the helper is called in its settings, and `start` is {"command",
    "args"}, what it is told to start. {"done": True}, or {"refused": why,
    "command": what to type}."""
    A = APPS.get(str(app))
    if A is None or A[what] is None:
        return {"refused": "that is not one of the programs this can be put into" if A is None else "that program has no command for taking one out"}
    begin = [start["command"], *start["args"]]
    words = {"{name}": [name], "{run}": begin, "{typed}": [_as_typed(s) for s in begin], "{quoted}": [_in_quotes(s) for s in begin]}
    args = [y for x in A[what] for y in words.get(x, [x])]
    where = find(app, path)
    by_hand = _shown([A["command"] if where is None or _command(app, path) else where, *args])        # with the app alone, nobody can type `codex`
    if where is None:
        return {"refused": "that program is not on this computer", "command": by_hand}
    try:
        # in the person's home folder, so that nothing is added to a project; and with nobody at its keyboard, so that it asks nothing
        r = (run or subprocess.run)(_line(where, args), cwd=str(pathlib.Path.home()), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=TIMEOUT,
                                    env={**os.environ, "PATH": os.pathsep.join([str(pathlib.Path(where).parent), os.environ.get("PATH", ""), *_places()])})
        ok = r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    return {"done": True} if ok else {"refused": "that program did not take it", "command": by_hand}


def add(app, name, start, note, path=None, run=None) -> dict:
    """Put a helper into one program, and write in `note` that it was. Three
    of the ten refuse a name they have already, so where the first try is
    refused, one that is there is taken out and it is tried once more: what
    it starts may be another Python by now."""
    r = ask(app, "add", name, start, path, run)
    if not r.get("done") and "command" in r and find(app, path) and ask(app, "remove", name, start, path, run).get("done"):
        r = ask(app, "add", name, start, path, run)
    if r.get("done"):
        note = pathlib.Path(note)
        note.write_text(json.dumps({**_read(note), app: datetime.datetime.now(datetime.timezone.utc).isoformat()}), encoding="utf-8")
    return r


def remove(app, name, start, note, path=None, run=None) -> dict:
    """Take a helper out of one program. Two have no command for that: there
    the person does it, in the file that is named, and what is done here is
    that it is no longer counted as added."""
    note, A = pathlib.Path(note), APPS.get(str(app))
    r = {"done": True, "by_hand": A["settings"]} if A is not None and A["remove"] is None else ask(app, "remove", name, start, path, run)
    if r.get("done") and note.is_file():
        note.write_text(json.dumps({k: v for k, v in _read(note).items() if k != app}), encoding="utf-8")
    return r


def look(note, path=None) -> list:
    """The programs on this computer a helper can be put into, in the table's
    order, and those that `note` says have it: [{"id", "name", "added": when,
    or None, "removable": whether its own command takes a helper out again,
    "settings": where it is written down, for one that has none, "shared":
    whether ChatGPT's app is here and has what Codex has}]."""
    added, app = _read(pathlib.Path(note)), chatgpt()
    return [{"id": a, "name": "ChatGPT and Codex" if a == "codex" and app else A["name"], "added": added.get(a), "removable": A["remove"] is not None,
             "settings": A.get("settings"), "shared": bool(a == "codex" and app)} for a, A in APPS.items() if a in added or find(a, path)]


def on_mac(platform=None) -> bool:
    """Asked here, once, by name (static_check rule 10). `platform` stands
    in for this computer's own answer where a test needs another's."""
    return (sys.platform if platform is None else str(platform)) == "darwin"


def on_windows(platform=None) -> bool:
    return (sys.platform if platform is None else str(platform)) == "win32"


def can_hand_over(platform=None) -> bool:
    """Whether this kind of computer has a Claude app to hand the file to.
    The Claude app is made for a Mac and for Windows, and that is a fact
    about the kind of computer with nothing on it to probe: whether the
    app is on THIS one is found out by asking the computer to open the
    file, and the answer is said either way (`hand_to_computer`). Anywhere
    else there is no button, and the words for doing it by hand are kept to (20.9.1)."""
    return on_mac(platform) or on_windows(platform)


def hand_to_computer(path, platform=None, run=None, startfile=None) -> bool:
    """Ask the computer to open a file with whatever opens such files, the
    way a double-click does: its own `open` on a Mac, by its full path; the
    shell's "open" on Windows. True when the computer took the request,
    which is all that can be known here: what the Claude app then shows is
    the Claude app's, and the person answers it there. The path is passed
    as one argument and no shell reads it. Nothing is taken on trust from
    the kind of computer: the request is made, and a computer that cannot
    carry it out says so (20.9.1)."""
    try:
        if on_mac(platform):
            import subprocess
            done = (run or subprocess.run)(["/usr/bin/open", str(path)], stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
            return done.returncode == 0
        if on_windows(platform):
            (startfile or os.startfile)(str(path))
            return True
    except Exception:                                    # noqa: BLE001 - nothing opened, whatever the reason; the page says what to do by hand
        return False
    return False
