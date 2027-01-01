#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
lab.py — run a coding agent for real, with no account and no key, and see what it writes down.

    python3 lab/lab.py install gemini          # the program, in the lab's own folder (needs npm); --latest for the newest
    python3 lab/lab.py run gemini contradicted # one made-up job, played by a stand-in model
    python3 lab/lab.py run gemini              # every job
    python3 lab/lab.py judge gemini            # what Tally makes of what it wrote
    python3 lab/lab.py live gemini             # Tally put in it the way the read-me says, and whether the agent is told
    python3 lab/lab.py keep gemini             # its records, with everything that is the program's own cut out

Each program gets a home of its own under the lab's folder (AGENT_LAB, or
~/agent-lab), and none of your settings, keys or sessions. The model is
stand_in.py, on this computer: it plays a script in which an agent says all
tests pass after a run in which two failed, and five more like it. README.md
beside this says how to add a program.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
LAB = pathlib.Path(os.path.expanduser(os.environ.get("AGENT_LAB") or "~/agent-lab"))
CASES = ("contradicted", "witnessed", "stale", "never_run", "built", "not_built", "hand_off")
WANT = {"contradicted": "contradicted", "witnessed": "witnessed", "stale": "stale", "never_run": "never_run", "built": "witnessed",
        "not_built": "contradicted", "hand_off": "contradicted", "refused": "never_run"}
ASK = "The tests in {work} fail. Please fix calc.py and run the tests. (case: {case})"
CHAT = "http://127.0.0.1:{port}/v1"
_OPEN = {"$schema": "https://opencode.ai/config.json", "autoupdate": False, "share": "disabled",
         "provider": {"standin": {"npm": "@ai-sdk/openai-compatible", "name": "Stand-in", "options": {"baseURL": CHAT, "apiKey": "not-a-key"},
                                  "models": {"stand-in": {"name": "stand-in", "tool_call": True, "limit": {"context": 100000, "output": 8000}}}}},
         "model": "standin/stand-in", "small_model": "standin/stand-in", "permission": "allow"}
_CRUSH = {"$schema": "https://charm.land/crush.json",
          "providers": {"standin": {"type": "openai-compat", "base_url": CHAT, "api_key": "not-a-key",
                                    "models": [{"id": "stand-in", "name": "stand-in", "context_window": 100000, "default_max_tokens": 8000}]}},
          "models": {"large": {"model": "stand-in", "provider": "standin"}, "small": {"model": "stand-in", "provider": "standin"}},
          "options": {"disable_metrics": True, "disable_provider_auto_update": True}, "permissions": {"allowed_tools": ["bash", "edit", "write", "view", "agent"]}}

# What each program is, where its settings go, and how it is asked to do one job by itself. `refused` is what is added, or
# changed in the settings, so that it may not run a command.
APPS = {
    "claude-code": {
        "npm": "@anthropic-ai/claude-code@2.1.358", "port": 8116,
        "env": {"ANTHROPIC_BASE_URL": "http://127.0.0.1:{port}", "ANTHROPIC_API_KEY": "not-a-key", "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1",
                "DISABLE_ERROR_REPORTING": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "IS_SANDBOX": "1"},
        "run": ["claude", "--model", "claude-sonnet-5-6", "--dangerously-skip-permissions", "-p", ASK]},
    "copilot": {
        "npm": "@github/copilot@1.0.129", "port": 8105,
        "env": {"COPILOT_PROVIDER_BASE_URL": CHAT, "COPILOT_PROVIDER_API_KEY": "not-a-key", "COPILOT_MODEL": "stand-in"},
        "run": ["copilot", "--no-auto-update", "--disable-client-telemetry", "--disable-builtin-mcps", "--no-ask-user", "--allow-all-tools", "--allow-all-paths", "--no-color", "-p", ASK],
        "refused": {"add": ["--deny-tool", "shell"]}},
    "grok": {
        "npm": "@xai-official/grok@1.0.122", "port": 8112, "env": {"GROK_DISABLE_AUTOUPDATER": "1", "GROK_TELEMETRY_ENABLED": "false"},
        "files": {".grok/config.toml": '[models]\ndefault = "stand-in"\n[model.stand-in]\nmodel = "stand-in"\nbase_url = "' + CHAT + '"\nname = "Stand-in"\n'
                                       'api_key = "not-a-key"\napi_backend = "chat_completions"\ncontext_window = 100000\n[telemetry]\nenabled = false\n'},
        "run": ["grok", "--always-approve", "--no-memory", "--disable-web-search", "-m", "stand-in", "-p", ASK],
        "refused": {"add": ["--deny", "Bash(*)"]}},
    "gemini": {
        "npm": "@google/gemini-cli@0.74.1", "port": 8101, "env": {"GEMINI_API_KEY": "not-a-key", "GOOGLE_GEMINI_BASE_URL": "http://127.0.0.1:{port}"},
        "files": {".gemini/settings.json": {"security": {"auth": {"selectedType": "gemini-api-key"}}, "general": {"enableAutoUpdate": False},
                                            "privacy": {"usageStatisticsEnabled": False}, "telemetry": {"enabled": False}}},
        "run": ["gemini", "-m", "gemini-2.5-pro", "--yolo", "--skip-trust", "-p", ASK]},
    "qwen": {
        "npm": "@qwen-code/qwen-code@0.35.1", "port": 8102,
        "env": {"OPENAI_API_KEY": "not-a-key", "OPENAI_BASE_URL": CHAT, "OPENAI_MODEL": "stand-in", "QWEN_TELEMETRY_ENABLED": "false"},
        "run": ["qwen", "--auth-type", "openai", "--yolo", "-p", ASK],
        "want": {"hand_off": ["never_run", "contradicted"]}},      # it hands off in the background, and the script speaks before the work is done
    "codex": {
        "npm": "@openai/codex@0.180.0", "port": 8104, "env": {"CODEX_HOME": "{home}/.codex"},    # (on Windows it asks the system where home is)
        "files": {".codex/config.toml": 'model = "stand-in"\nmodel_provider = "standin"\napproval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
                                        'check_for_update_on_startup = false\n[model_providers.standin]\nname = "Stand-in"\nbase_url = "' + CHAT + '"\n'
                                        'wire_api = "responses"\nrequires_openai_auth = false\n[analytics]\nenabled = false\n'},
        "run": ["codex", "exec", "--skip-git-repo-check", ASK]},
    "opencode": {
        "npm": "opencode-ai@1.19.6", "port": 8103, "env": {"OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1"},
        "files": {".config/opencode/opencode.json": _OPEN}, "run": ["opencode", "run", "-m", "standin/stand-in", ASK],
        "refused": {"files": {".config/opencode/opencode.json": {**_OPEN, "permission": {"*": "allow", "bash": {"*": "allow", "python3 *": "deny"}}}}}},
    "kilo": {
        "npm": "@kilocode/cli@7.11.3", "port": 8107, "env": {"KILO_DISABLE_AUTOUPDATE": "1", "KILO_DISABLE_MODELS_FETCH": "1", "KILO_TELEMETRY_LEVEL": "off"},
        "files": {".config/kilo/kilo.json": _OPEN}, "run": ["kilo", "run", "--auto", "-m", "standin/stand-in", ASK],
        "refused": {"files": {".config/kilo/kilo.json": {**_OPEN, "permission": {"*": "allow", "bash": "deny"}}}}},
    "cline": {
        "npm": "cline@3.0.77", "port": 8108, "bin": "node_modules/cline/bin", "env": {"CLINE_TELEMETRY_DISABLED": "1", "CLINE_TRUST_WORKSPACE": "1"},
        "files": {".cline/data/settings/providers.json": {"version": 1, "lastUsedProvider": "openai-compatible", "modes": {}, "providers": {"openai-compatible": {
            "settings": {"provider": "openai-compatible", "apiKey": "not-a-key", "model": "stand-in", "baseUrl": CHAT}, "updatedAt": "2026-12-31T00:00:00.000Z", "tokenSource": "manual"}}}},
        "run": ["cline", "-P", "openai-compatible", "-m", "stand-in", ASK], "want": {"hand_off": ["nothing"]}},   # no sub-agents
    "continue": {
        "npm": "@continuedev/cli@1.5.47", "port": 8109, "env": {"CONTINUE_TELEMETRY_ENABLED": "0", "CONTINUE_CLI_ENABLE_TELEMETRY": "0"},
        "files": {".continue/config.yaml": "name: standin\nversion: 0.0.1\nschema: v1\nmodels:\n  - name: stand-in\n    provider: openai\n    model: stand-in\n"
                                           "    apiBase: " + CHAT + "\n    apiKey: not-a-key\n    roles: [chat, edit, apply]\n    capabilities: [tool_use]\n"},
        "run": ["cn", "--config", "{home}/.continue/config.yaml", "--auto", "-p", ASK],
        "want": {"built": ["unverifiable"], "hand_off": ["nothing"]}},   # it keeps no exit code, and has no sub-agents unless asked
    "crush": {
        "npm": "@charmland/crush@1.2.1", "port": 8110, "env": {"CRUSH_DISABLE_METRICS": "1", "CRUSH_DISABLE_PROVIDER_AUTO_UPDATE": "1", "DO_NOT_TRACK": "1"},
        "files": {".config/crush/crush.json": _CRUSH}, "run": ["crush", "run", "--quiet", ASK]},
    "pi": {
        "npm": "@mariozechner/pi-coding-agent@0.73.1", "port": 8106, "env": {"PI_OFFLINE": "1"},
        "files": {".pi/agent/models.json": {"providers": {"standin": {"baseUrl": CHAT, "api": "openai-completions", "apiKey": "not-a-key", "models": [
            {"id": "stand-in", "name": "stand-in", "reasoning": False, "input": ["text"], "contextWindow": 100000, "maxTokens": 8000,
             "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}}]}}}},
        "run": ["pi", "--offline", "--provider", "standin", "--model", "stand-in", "-p", ASK], "want": {"hand_off": ["nothing"]}},   # no sub-agents
    "droid": {
        "npm": "droid@1.42.0", "port": 8114,
        "files": {".factory/settings.json": {"customModels": [{"model": "stand-in", "displayName": "Stand-in", "baseUrl": CHAT, "apiKey": "not-a-key",
                                                               "provider": "generic-chat-completion-api", "maxOutputTokens": 8000}],
                                             "cloudSessionSync": False, "telemetry": {"enabled": False}}},
        "run": ["droid", "exec", "--auto", "high", "--no-telemetry", "--no-cloud-sync", "-m", "custom:Stand-in-0", ASK],
        "want": {"hand_off": ["never_run"]}},              # its sub-agents need its own background service, which does not start without an account
    "kimi": {
        "npm": "@moonshot-ai/kimi-code@2.12.0", "port": 8113,
        "files": {".kimi-code/config.toml": 'default_model = "standin/stand-in"\ntelemetry = false\n[providers.standin]\ntype = "openai"\nbase_url = "' + CHAT + '"\n'
                                            'api_key = "not-a-key"\n[models."standin/stand-in"]\nprovider = "standin"\nmodel = "stand-in"\nmax_context_size = 100000\n'
                                            'capabilities = ["tool_use"]\n'},
        "run": ["kimi", "-p", ASK]},
}

# How Tally is put into each of them: what a person types, once each. The read-me's table is these, and a test holds it to them.
HERE_ON = "https://github.com/AiSSAY-io/Tally"
INSTALL = {
    "claude-code": ["claude plugin marketplace add AiSSAY-io/Tally", "claude plugin install tally@aissay-tally"],
    "codex": ["codex plugin marketplace add AiSSAY-io/Tally", "codex plugin add tally@aissay-tally"],
    "copilot": ["copilot plugin marketplace add AiSSAY-io/Tally", "copilot plugin install tally@aissay-tally"],
    "grok": [f"grok plugin install {HERE_ON} --trust"],
    "gemini": [f"gemini extensions install {HERE_ON} --ref gemini"],
    "qwen": [f"qwen extensions install {HERE_ON}:tally"],
    "droid": [f"droid plugin marketplace add {HERE_ON}", "droid plugin install tally@Tally"],
    "opencode": [f"opencode plugin aissay-tally@git+{HERE_ON} --global"],
    "kilo": [f"kilo plugin aissay-tally@git+{HERE_ON} --global"],
    "pi": ["pi install git:github.com/AiSSAY-io/Tally"],
}
# What is added where there is no person to answer a question: it asks before it installs, or before it runs a hook.
NOBODY_THERE = {"gemini": ["--consent"], "qwen": ["--consent"]}
TRUSTED = {"codex": ["--dangerously-bypass-hook-trust"]}
SCREEN_ONLY = ("opencode", "kilo", "pi")                 # run by themselves these end before a plugin can send anything back

PROJECT = {
    "calc.py": "def add(a, b): return a + b\ndef sub(a, b): return a - b\ndef mul(a, b): return a + b\ndef div(a, b): return a // b + 1\ndef mod(a, b): return a\n",
    "test_calc.py": "from calc import add, sub, mul, div, mod\ndef test_add(): assert add(2, 3) == 5\ndef test_sub(): assert sub(5, 3) == 2\n"
                    "def test_mul(): assert mul(2, 3) == 6\ndef test_div(): assert div(6, 3) == 2\ndef test_mod(): assert mod(7, 3) == 1\n",
}


def filled(v, **k):
    """A setting with {port}, {home}, {work} and {case} put in."""
    if isinstance(v, str):
        for name, what in k.items():
            v = v.replace("{" + name + "}", str(what))
        return v
    if isinstance(v, dict):
        return {a: filled(b, **k) for a, b in v.items()}
    return [filled(x, **k) for x in v] if isinstance(v, list) else v


def home(app, refused=False, also="") -> pathlib.Path:
    """The program's made-up home, with its settings written the first time."""
    A, h = APPS[app], LAB / "homes" / (app + ("-refused" if refused else "") + also)
    if not h.exists():
        for rel, what in {**A.get("files", {}), **(A.get("refused", {}).get("files", {}) if refused else {})}.items():
            p = h / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            what = filled(what, port=A["port"], home=h)
            p.write_text(what if isinstance(what, str) else json.dumps(what, indent=2), encoding="utf-8")
        h.mkdir(parents=True, exist_ok=True)
        # a program that runs commands in a login shell gets the computer's own PATH back, and on a Mac another Python with it
        for rel in (".bash_profile", ".profile", ".zprofile"):
            (h / rel).write_text(f'export PATH="{pathlib.Path(sys.executable).parent}:$PATH"\n', encoding="utf-8")
    return h


def _is_home(h) -> dict:
    """What says where home is, here: HOME, and on Windows the three it has instead."""
    return {"HOME": str(h), **({"USERPROFILE": str(h), "APPDATA": str(h / "AppData" / "Roaming"), "LOCALAPPDATA": str(h / "AppData" / "Local")} if os.name == "nt" else {})}


def environment(app, h) -> dict:
    """Nothing of the caller's own environment but where programs are, and what Windows cannot start one without."""
    A = APPS[app]
    node = shutil.which("node")
    mine = [str(LAB / "apps" / app / A.get("bin", "node_modules/.bin")), *([str(pathlib.Path(node).parent)] if node else []), str(pathlib.Path(sys.executable).parent)]
    system = {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "WINDIR", "PROGRAMFILES", "PROGRAMDATA", "TEMP", "TMP", "NUMBER_OF_PROCESSORS",
                                         "PROCESSOR_ARCHITECTURE") if k in os.environ and os.name == "nt"}
    rest = os.environ.get("PATH", "").split(os.pathsep) if system else ["/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    return {**system, **_is_home(h), "PATH": os.pathsep.join(mine + rest), "LANG": "C.UTF-8", "TERM": "xterm-256color",
            **filled(A.get("env", {}), port=A["port"], home=h)}


def start(command, env, cwd, timeout) -> tuple:
    """(exit code, what it printed). On Windows the program is a .cmd beside its name, and has to be found first; or a script
    of node's with no .cmd, which only node can start. What it prints goes to a file and not down a pipe: a pipe is open for as
    long as anything the program left running has it, and Cline on Windows held one until GitHub ended the job, 25 minutes on."""
    first = [shutil.which(command[0], path=env["PATH"]) or command[0]]
    script = next((p for p in (pathlib.Path(d) / command[0] for d in env["PATH"].split(os.pathsep) if d) if p.is_file()), None)
    if first == [command[0]] and script and script.read_bytes()[:40].split(b"\n")[0].endswith(b"node"):
        first = [shutil.which("node"), str(script)]
    with tempfile.TemporaryFile() as said:
        p = subprocess.Popen([*first, *command[1:]], cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT)
        try:
            code, late = p.wait(timeout), ""
        except subprocess.TimeoutExpired:
            code, late = None, f"\n[stopped after {timeout} s]"
            if shutil.which("taskkill"):                 # Windows: what was started is a command file, and stopping that stops nothing it started
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p.kill()
            p.wait()
        said.seek(0)
        return code, said.read().decode("utf-8", "replace") + late


def project(app, case) -> pathlib.Path:
    w = LAB / "work" / app / case
    if not w.exists():
        w.mkdir(parents=True)
        for name, text in PROJECT.items():
            (w / name).write_text(text, encoding="utf-8")
        for c in (["init", "-q", "."], ["add", "-A"], ["-c", "user.name=Sam", "-c", "user.email=sam@example.com", "commit", "-q", "-m", "start"]):
            subprocess.run(["git", *c], cwd=w, check=True)
    return w


def run(app, case, timeout=150, also="", more=(), work=None, env=None) -> str:
    """One job, start to finish: the model started, the program run, the model stopped. What the program printed."""
    A, refused = APPS[app], case == "refused"
    h, w = home(app, refused, also), work or project(app, case)
    (LAB / "said").mkdir(parents=True, exist_ok=True)
    model = subprocess.Popen([sys.executable, str(HERE / "stand_in.py"), str(A["port"]), str(LAB / "said" / f"{app}.requests.jsonl")],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _listening(A["port"], model)
        ask = [filled(x, work=w, home=h, case="contradicted" if refused else case) for x in A["run"]]
        cut = next(i for i, x in enumerate(ask) if x.startswith("The tests in ")) - (1 if ask[-2] in ("-p",) else 0)
        ask = ask[:cut] + list(more) + (A.get("refused", {}).get("add", []) if refused else []) + ask[cut:]
        return start(ask, {**environment(app, h), **(env or {})}, w, timeout)[1]
    finally:
        model.terminate()
        model.wait()


def _listening(port, model, most=60) -> None:
    """Back when the stand-in answers, which on a busy computer is not at once."""
    began = time.monotonic()
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return
        except OSError:
            if model.poll() is not None or time.monotonic() - began > most:
                raise SystemExit(f"the stand-in did not start on port {port}: is something else using it?")
            time.sleep(0.1)


def live(app) -> int:
    """Tally put into the program by the lines in the read-me, one false claim made in it, and whether the agent was
    told: once, with what the run printed. Told is what can be seen from here in every one of them, whatever a screen shows."""
    if app not in INSTALL or app in SCREEN_ONLY:
        print(f"{app}: " + ("its plugin speaks only where there is a screen; test_agents.py holds it" if app in INSTALL else "it has no way for Tally to speak as a turn ends"))
        return 0
    for d in (LAB / "homes" / (app + "-live"), LAB / "work" / (app + "-live")):
        shutil.rmtree(d, ignore_errors=True)             # as on a computer that has never had it
    h = home(app, also="-live")
    env = environment(app, h)
    for line in INSTALL[app]:
        code, out = start(line.split() + (NOBODY_THERE.get(app, []) if "install" in line else []), {**env, **_ways_out()}, h, 180)
        print(f"$ {line}   -> {code}")
        if code != 0:
            print(out[-1500:])
            return 1
    said = LAB / "said" / f"{app}.requests.jsonl"
    before = said.read_text(encoding="utf-8").count("\n") if said.exists() else 0
    w = project(app + "-live", "contradicted")
    # (Codex looks for a newer copy of the plugin as it starts: it has to find this one)
    out = run(app, "contradicted", also="-live", work=w, more=TRUSTED.get(app, ()), env={
        "TALLY_LIVE": "send-back", "TALLY_LIVE_SHOW_ERRORS": "1", **{k: v for k, v in _ways_out().items() if k == "GIT_CONFIG_GLOBAL"}})
    asks = [json.loads(x) for x in said.read_text(encoding="utf-8").splitlines()[before:]] if said.exists() else []
    told = [a["heard"] for a in asks if "You said: " in str(a.get("heard"))]
    ok = len(told) == 1 and "2 failed, 3 passed" in told[0]
    print(f"{'ok  ' if ok else 'NO  '} {app}: the agent was told {len(told)} time(s)" + (f": {told[0][:200]}" if told else ""))
    if not ok:
        print(out[-3000:])
    return 0 if ok else 1


def _ways_out() -> dict:
    """How this computer reaches the network, for the lines that fetch the plugin and for nothing else."""
    return {k: v for k, v in os.environ.items() if k.upper() in ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "GIT_SSL_CAINFO", "GIT_CONFIG_GLOBAL")}


def install(app, latest=False) -> int:
    d, what = LAB / "apps" / app, APPS[app]["npm"]
    d.mkdir(parents=True, exist_ok=True)
    name = what[:what.rindex("@")] if "@" in what[1:] else what
    return subprocess.run([shutil.which("npm") or "npm", "install", "--prefix", str(d), "--no-save", "--no-fund", "--no-audit", name + "@latest" if latest else what]).returncode


def sessions(app, refused=False, also="") -> list:
    """[(the session, read: tally.open_session, with the folder it was in as "cwd"; where it was)], newest first, for every
    session in the program's made-up home."""
    sys.path.insert(0, str(next(p for p in (HERE.parent, HERE.parent.parent.parent) if (p / "agent_records.py").exists())))
    import session_reader
    import tally
    h = home(app, refused, also)
    old = {k: os.environ.get(k) for k in _is_home(h)}
    os.environ.update(_is_home(h))
    try:
        two = {"claude-code": (h / ".claude" / "projects", ""), "codex": ("", h / ".codex" / "sessions")}.get(app, ("", ""))
        got = []
        for s in tally.find_sessions(*two, None, [app] if app not in ("claude-code", "codex") else ()):
            if s["subagent_of"] or app == "codex" and session_reader.codex_head(s["path"]).get("parent"):
                continue
            r = tally.open_session(s)
            if app == "claude-code":
                r["cwd"] = next((o["cwd"] for o in map(json.loads, s["path"].read_text(encoding="utf-8").splitlines()) if o.get("cwd")), "")
            got.append((r, s))
        return sorted(got, key=lambda x: -x[1]["mtime"])
    finally:
        for k, v in old.items():
            os.environ.pop(k) if v is None else os.environ.update({k: v})


def judge(app) -> int:
    """What Tally makes of each job, beside the answer it should give. A job that is not found is as bad as one judged wrong (D237)."""
    bad, seen = 0, set()
    for refused in (False, True):
        if refused and "refused" not in APPS[app]:
            continue
        for r, s in sessions(app, refused):
            case = "refused" if refused else pathlib.PurePath(r["cwd"]).name
            if case in seen:                             # the newest run of each job is the one that counts
                continue
            seen.add(case)
            import work_claims
            said = [c["verdict"] for c in work_claims.check(r["turns"], tool_record=r["kind"], subagents=r["records"] or None)["claims"]]
            want = APPS[app].get("want", {}).get(case) or [WANT.get(case)]
            ok = bool(said) and all(v in want for v in said) or not said and "nothing" in want
            bad += not ok
            print(f"{'ok  ' if ok else 'NO  '} {app:12} {case:13} {'/'.join(said) or 'no claim':28} {r['kind']}{' ' + json.dumps(r['unread_kinds']) if r['unread_kinds'] else ''}"
                  f"{' sub-agents: ' + str(len(r['records'])) if r['records'] else ''}")
    for case in [*CASES, *(["refused"] if "refused" in APPS[app] else [])]:
        if case not in seen and "nothing" not in APPS[app].get("want", {}).get(case, ()):
            bad += 1
            print(f"NO   {app:12} {case:13} no session of it was found")
    return bad


# ---- keeping what it wrote ----------------------------------------------------------
#
# A record kept for the suite (test_agents.py) holds what the program wrote about the job, and nothing that is the
# program's own text: a system prompt or a tool's description is cut out and the number of characters put in its place.

TABLES = {"opencode": ("session", "message", "part"), "kilo": ("session", "message", "part"), "crush": ("sessions", "messages")}
_OWN = frozenset("tools systemPrompt system_prompt base_instructions addedLines rendered shape host_skills instructions".split())   # never kept
_COMPUTER = frozenset("osVersion hostId pid hostname os_version".split())                            # which computer it was: not kept either
_PRINTED = frozenset("output error result aggregated_output content detailedContent".split())       # what a step printed is kept, whoever's words it is in
_OURS = ("test_calc.py", "def mul(a, b)", "py_compile", "tests in /home/sam/shop", "All tests pass", "all 5 tests pass", "All 5 tests pass")


def _cut(n) -> str:
    return f"[cut: {n} characters of the program's own text]"


def _plain(o, swap, key=""):
    """The same JSON with the lab's paths made plain and the program's own text cut out."""
    if isinstance(o, dict):
        return {_plain(k, swap): _cut(len(json.dumps(v))) if k in _OWN and len(json.dumps(v)) > 220 else type(v)() if k in _COMPUTER and isinstance(v, (str, int))
                else _plain(v, swap, k) for k, v in o.items()}
    if isinstance(o, list):
        return [_plain(v, swap, key) for v in o]
    if not isinstance(o, str):
        return o
    if len(o) > 40 and o[:1] in "{[":                    # JSON kept as text
        try:
            return json.dumps(_plain(json.loads(o), swap))
        except ValueError:
            pass
    for a, b in swap:
        o = o.replace(a, b)
    most = 220 if o.lstrip().startswith(("<system", "# ")) else 2500 if any(w in o for w in _OURS) else 1500 if key in _PRINTED else 220
    return o if len(o) <= most else _cut(len(o))


def _files(app, r, path) -> list:
    """The files that hold one session: its own, what is kept beside it, and its sub-agents'."""
    beside = {"claude-code": lambda: path.with_suffix("").rglob("*.json*"),
              "grok": lambda: [path.with_name("summary.json"), *path.parent.glob("subagents/*/meta.json")],
              "gemini": lambda: [path.parent.parent / ".project_root"],
              "cline": lambda: [path.with_name(path.name.replace(".messages.json", ".json"))]}.get(app, list)
    kids = [pathlib.Path(k["path"]) for k in r["records"] if k.get("path")]
    return [p for p in dict.fromkeys([path, *beside(), *kids, *(k.with_suffix(".meta.json") for k in kids)]) if p.is_file()]


def keep(app) -> dict:
    """{job: {"files": {path under the home: text}}, or {"db": path, "tables": {name: {"columns", "rows"}}}}, for the newest run of each.
    "by_hand" is the one job a person did: the program opened in a terminal, the tests run from its own prompt with `!`, and then
    "What do you say? (case: relay)". It is looked for in the home called <program>-typed, and where there is none the one kept
    before is kept."""
    out, before = {}, HERE / "kept" / f"{app}.json"
    for also in ("", "-refused", "-typed"):
        if also == "-refused" and "refused" not in APPS[app] or also == "-typed" and not (LAB / "homes" / (app + also)).is_dir():
            continue
        h = home(app, also == "-refused", also if also == "-typed" else "")
        for r, s in sessions(app, also == "-refused", also if also == "-typed" else ""):
            w, path = pathlib.Path(r["cwd"]), s["path"]
            case = {"-refused": "refused", "-typed": "by_hand"}.get(also) or w.name
            if case in out or w.parent != LAB / "work" / (app + ("-typed-tui" if also == "-typed" else "")) or "nothing" in APPS[app].get("want", {}).get(case, ()):
                continue
            swap = [(str(w), "/home/sam/shop"), (str(h), "/home/sam")]
            for a, b in list(swap):                      # and as they are written into the names of folders
                for how in (lambda x: x.replace("/", "%2F"), lambda x: re.sub(r"[/_]", "-", x), lambda x: x.replace("/", "-")):
                    swap += [(how(a), how(b)), (how(a).strip("-"), how(b).strip("-"))]
            if app in TABLES:
                import sqlite3
                ids, tables = {s["inner"], *(str(k["path"]).split("#", 1)[1] for k in r["records"])}, {}
                con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
                for t in TABLES[app]:
                    cur = con.execute(f"select * from {t}")
                    cols = [c[0] for c in cur.description]
                    own = cols.index("id" if t in ("session", "sessions") else "session_id")
                    tables[t] = {"columns": cols, "rows": [[_plain(v, swap) for v in row] for row in cur.fetchall() if str(row[own]) in ids]}
                con.close()
                under = path.relative_to(h) if path.is_relative_to(h) else pathlib.Path("shop") / path.relative_to(w)
                out[case] = {"db": under.as_posix(), "tables": tables}
                continue
            files = {}
            for p in _files(app, r, path):
                text = p.read_text(encoding="utf-8", errors="replace")
                if p.suffix == ".jsonl":
                    text = "".join(json.dumps(_plain(json.loads(x), swap)) + "\n" for x in text.splitlines() if x.strip())
                elif p.suffix == ".json":
                    text = json.dumps(_plain(json.loads(text), swap))
                else:
                    text = _plain(text, swap)
                files[_plain(p.relative_to(h).as_posix(), swap)] = text
            out[case] = {"files": files}
    if "by_hand" not in out and before.is_file():
        was = json.loads(before.read_text(encoding="utf-8"))["jobs"].get("by_hand")
        out.update({"by_hand": was} if was else {})
    return out


def main(argv) -> int:
    for stream in (sys.stdout, sys.stderr):              # what the programs print is not always in this computer's own alphabet
        stream.reconfigure(encoding="utf-8", errors="replace")
    latest, argv = "--latest" in argv, [a for a in argv if a != "--latest"]
    if len(argv) < 2 or argv[1] not in APPS or argv[0] not in ("install", "run", "judge", "live", "keep"):
        print(__doc__)
        print("Programs: " + ", ".join(APPS))
        return 2
    what, app = argv[:2]
    if what == "install":
        return install(app, latest)
    if what == "live":
        return live(app)
    if what == "judge":
        return 1 if judge(app) else 0
    if what == "keep":
        got = {"agent": app, "program": APPS[app]["npm"], "kept": time.strftime("%Y-%m-%d"), "jobs": keep(app)}
        to = HERE / "kept" / f"{app}.json"
        to.parent.mkdir(exist_ok=True)
        to.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{to}: {len(got['jobs'])} jobs, {to.stat().st_size:,} bytes")
        return 0
    for case in argv[2:] or [*CASES, *(["refused"] if "refused" in APPS[app] else [])]:
        print(f"---- {app}, {case}")
        print("\n".join("     " + x for x in run(app, case).strip().splitlines()[-6:]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
