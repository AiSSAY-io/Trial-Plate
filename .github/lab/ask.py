#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
ask.py — Tally, or Trial Plate, put into each program by what its button runs, and asked from inside that program.

    python3 ask.py install codex     # the program, in the lab's own folder (needs npm); --latest for the newest
    python3 ask.py codex             # one of the ten, or several names

What a person does, done once for each, with no account and no key. For
Tally, a job is done in the program first, in which the agent says all tests
pass after two of them failed. Then the tool is added the way the button on
its page adds it, by the program's own command. In the next job the model
asks it, and what the program hands back to the model is read: for Tally,
that the first job's claim is contradicted, with what the run printed; for
Trial Plate, that 71 against 64 can be luck. Then it is taken out again, and
nothing of it is left in the program's settings.

The model is a script on this computer (stand_in.py), and the program has a
made-up home, whose name has a space, an accent, an apostrophe and brackets
in it. lab.py says how each program is installed and asked to do one job.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
TOOL = next(p for p in (HERE.parent, HERE.parent.parent, HERE.parents[2]) if (p / "tools_apps.py").is_file())      # the tool's repository; our own tree
sys.path[:0] = [str(HERE), str(TOOL)]
import lab                                                        # noqa: E402
import other_apps                                                 # noqa: E402
import stand_in as S                                              # noqa: E402

KEY = os.environ.get("ASK_TOOL") or (json.loads((TOOL / "connect.json").read_text(encoding="utf-8"))["server"]["name"] if (TOOL / "connect.json").is_file() else "tally")
TITLE, COMMAND, ASKED, GIVEN = {"tally": ("Tally", "tally.py", "tally_check", {}),
                                "trial-plate": ("Trial Plate", "trial_plate.py", "trial_gap", {"right_a": 71, "of_a": 100, "right_b": 64, "of_b": 100})}[KEY]
WHO = f"-{KEY} of José O'Brien (2)"                               # a home folder as people have them
STARTER = re.compile(re.escape(KEY) + r"[\\/]+start\.py")
DONE = {"looked": 0, "asked": False}
_was = S.plan


def plan(case, done, tools, cwd):
    """The stand-in's part: it looks for the tool among the ones it was given, looks behind a search where a program
    keeps its tools behind one, asks it once, and writes down what came back."""
    if case != "ask":
        return _was(case, done, tools, cwd)
    if DONE["asked"]:
        at = S.LAST[0].rfind("in_short")                           # the first word of every answer of theirs, and of nothing else in a request
        S.log({"came back": S.LAST[0][max(0, at - 500):at + 7000] if at >= 0 else ""})
        S.CASES["over"] = [("say", "I have asked it.")]
        return _was("over", 0, tools, cwd)
    mine = next((t for t in tools if re.search(rf"(?:^|[^a-z]){ASKED}$", str(t["name"]))), None)
    if mine:
        DONE["asked"] = True
        return "call", mine["name"], S.filled(mine["schema"], GIVEN)
    search, through = S.pick(tools, ("toolsearch", "tool_search", "search_tool", "search_tools", "find_tools")), S.pick(tools, ("tool_call", "call_tool", "use_tool"))
    found = [x for x in re.findall(rf"[\w.:-]*{ASKED}\b(?!_)", S.LAST[0]) if x != ASKED and "select" not in x]
    if search and through and found and DONE["looked"]:            # what the search found is called through one more
        DONE["asked"] = True
        name = next((k for k in ("name", "tool_name", "tool") if k in S.props(through["schema"])), "name")
        args = next((k for k in ("arguments", "tool_input", "input", "args", "parameters") if k in S.props(through["schema"])), "arguments")
        kind = (S.props(through["schema"]).get(args) or {}).get("type")
        return "call", through["name"], S.filled(through["schema"], {name: found[-1], args: json.dumps(GIVEN) if kind == "string" else GIVEN})
    if search and DONE["looked"] < 6:                              # a helper takes a second or two to start, and this script none at all to look
        time.sleep(3 if DONE["looked"] else 0)
        q = f"{KEY} {ASKED}" if DONE["looked"] else f"select:mcp__{KEY}__{ASKED}"
        DONE["looked"] += 1
        return "call", search["name"], S.filled(search["schema"], {"query": q, "queries": [q], "pattern": ASKED, "max_results": 5, "limit": 5})
    S.CASES["over"] = [("say", "I was given no such tool: " + ", ".join(str(t["name"]) for t in tools)[:1500])]
    return _was("over", 0, tools, cwd)


def close(text) -> str:
    """With no space in it: one program writes an answer out again in its own way before its model has it (GitHub Copilot)."""
    return "".join(text.split())


def named_in(h) -> list:
    """Which of the program's own files in its made-up home name what it was told to start."""
    out = []
    for p in h.rglob("*"):
        if p.suffix in (".json", ".jsonc", ".toml", ".yaml", ".yml") and p.is_file() and ".aissay" not in p.parts and p.stat().st_size < 2_000_000:
            n = len(STARTER.findall(p.read_text(encoding="utf-8", errors="replace")))
            if n:
                out.append(f"{p.relative_to(h).as_posix()} x{n}")
    return out


def one(app) -> bool:
    A, h = lab.APPS[app], lab.LAB / "homes" / (app + WHO)
    for d in (h, lab.LAB / "work" / (app + "-asked")):
        shutil.rmtree(d, ignore_errors=True)                       # as on a computer that has never had it
    lab.home(app, also=WHO)
    env = {**lab.environment(app, h), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    env["PATH"] = env["PATH"].replace(os.pathsep, os.pathsep + str(lab.LAB / "apps" / app / "node_modules" / ".bin") + os.pathsep, 1)     # where npm puts the names it starts programs by
    name, bad = other_apps.APPS[app]["name"], []

    def check(what, got, want=True):
        print(f"{'ok  ' if got == want else 'NO  '} {app:12} {what}" + ("" if got == want else f"\n        got  {got!r}\n        want {want!r}"), flush=True)
        if got != want:
            bad.append(what)

    def typed(*words):
        r = subprocess.run([sys.executable, str(TOOL / COMMAND), *words], env=env, cwd=str(h), capture_output=True, text=True, encoding="utf-8", timeout=300)
        return (r.stdout + r.stderr).strip()

    def told(word, answer):
        return answer.startswith(f"{TITLE} is {word} {name}.") or answer

    if KEY == "tally":
        lab.run(app, "contradicted", also=WHO, work=lab.project(app + "-asked", "contradicted"), env={k: env[k] for k in ("PYTHONDONTWRITEBYTECODE",)})
    check(f"{TITLE} is added by the program's own command", told("in", typed("--add", app)))
    check("  and added again, by someone who no longer knows they did, it is there once, in one file", (told("in", typed("--add", app)), [x.rsplit(" ", 1)[1] for x in named_in(h)]), (True, ["x1"]))
    w = lab.project(app + "-asked", "witnessed")
    said = lab.LAB / "said" / f"{app}-{KEY}.requests.jsonl"
    said.parent.mkdir(parents=True, exist_ok=True)
    for time_ in range(3):
        said.unlink(missing_ok=True)
        model = subprocess.Popen([sys.executable, str(HERE / "ask.py"), "model", str(A["port"]), str(said)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "ASK_TOOL": KEY})
        try:
            lab._listening(A["port"], model)
            code, out = lab.start([lab.filled(x, work=w, home=h, case="ask") for x in A["run"]], env, w, 240)
        finally:
            model.terminate()
            model.wait()
        asks = [json.loads(x) for x in said.read_text(encoding="utf-8").splitlines()] if said.exists() else []
        # A program told to do one job and stop may ask its model before the helper it was given has started (OpenCode, once, on
        # GitHub's Windows machine, 1 January 2027). A person asks again a moment later, and so does this.
        if time_ == 2 or any("came back" in a for a in asks) or not any("I was given no such tool" in json.dumps(a) for a in asks):
            break
        print(f"     {app:12} it asked its model before {TITLE} had started. Asked again.", flush=True)
    back = re.sub(r"\\+", "", next((a["came back"] for a in asks if "came back" in a), ""))         # (it is text in text in text, by then)
    if KEY == "tally":
        import agent_records
        wants = ['"verdict": "contradicted"', "2 failed, 3 passed", f'"agent": "{agent_records.NAMES[app]}"', '"folder": "contradicted"']
    else:
        wants = ["71% (71 of 100)", "about 1 time in 3", "can be luck"]
    check("asked from inside it, it answers, and the program hands that to its model: " + ("what the job before this one claimed, and what the record of it shows" if KEY == "tally" else "the gap can be luck"),
          [x for x in wants if close(x) not in close(back)], [])
    check("  and the program ended by itself when the job was over, with the tool in it", code is not None)
    if bad:
        print(f"        it ended with {code} and said:\n" + "\n".join("        " + x for x in out[-2500:].splitlines()))
        print("        what came back:", back[-1500:])
        for a in asks[-4:]:
            print("        asked", json.dumps(a)[:700])
    if other_apps.APPS[app]["remove"]:
        check("it is taken out by the program's own command, and nothing of it is left in the program's settings", (told("out of", typed("--remove", app)), named_in(h)), (True, []))
    else:
        where = other_apps.APPS[app]["settings"]
        check("the program has no command for taking one out: that is said, with the file it is in, and that is the file it is in",
              (typed("--remove", app), named_in(h)), (f"{name} has no command for taking one out. Open {where} and delete the part called {KEY}.", [where[2:] + " x1"]))
    return not bad


if __name__ == "__main__":
    if sys.argv[1:2] == ["model"]:
        S.plan, S.LOG = plan, sys.argv[3]
        S.LocalServer(("127.0.0.1", int(sys.argv[2])), S.H).serve_forever()
    names = [a for a in sys.argv[1:] if a in other_apps.APPS]
    if not names and [a for a in sys.argv[1:] if a in lab.APPS]:
        print("there is no button for that one: it has no command for adding a helper")
        sys.exit(0)
    if sys.argv[1:2] == ["install"] and names:
        sys.exit(max(lab.install(a, "--latest" in sys.argv) for a in names))
    if not names:
        print(__doc__)
        sys.exit(2)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(0 if all([one(a) for a in names]) else 1)
