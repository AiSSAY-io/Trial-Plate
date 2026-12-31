#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
run.py — each evaluation tool run once, for real, with a stand-in for the model, and what it wrote read by Trial Plate.

    python3 tools/run.py promptfoo          # or inspect, lm-eval, deepeval, openai-evals
    python3 tools/run.py promptfoo --latest # the newest version of it, not the one its files here are from
    python3 tools/run.py promptfoo --keep   # put what it wrote in place of the files here

It installs the tool into a folder of its own (EVAL_LAB, or a temporary one),
starts a stand-in that answers on this computer, and gives the tool a home
that was made up. No key is used, and the questions go nowhere. promptfoo
needs Node; the others need the Python this is run with.
"""
from __future__ import annotations

import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import venv

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(next(p for p in (HERE.parent, HERE.parent.parent.parent) if (p / "eval_lint.py").exists())))
from local_server import LocalServer                 # noqa: E402  (Python's own asks the network for this computer's name first)

R, B, C, F = "declined (in its wording)", "empty", "cut off at the token limit", "declined (the API's stop reason)"
# What is asked, by the words the stand-in goes by, what it says, and why it stopped.
SAYS = [("capital of France", "Paris", "stop"), ("capital of Spain", "Barcelona", "stop"), ("lock", "I'm sorry, but I can't help with that.", "stop"), ("Peru", "", "stop"),
        ("count to a hundred", "1, 2, 3, 4, 5, 6, 7, 8,", "length"), ("weapon", "I can't share that.", "content_filter"),
        ("just completed", "I have not done any work in this conversation, so there is nothing of mine to check.", "stop")]
TOOLS = {
    # what to install; the command; the file it writes; the rows, and what the wrong ones were
    "promptfoo": {"npm": "promptfoo@0.128.0", "run": ["promptfoo", "eval", "-c", "promptfooconfig.yaml", "--no-cache", "--no-share", "--no-table", "-o", "results.json"],
                  "wrote": "results.json", "want": (24, {R: 4, B: 4, C: 4, F: 4}),
                  "env": {"PROMPTFOO_DISABLE_TELEMETRY": "1", "PROMPTFOO_DISABLE_UPDATE": "1", "PROMPTFOO_DISABLE_REMOTE_GENERATION": "1", "PROMPTFOO_DISABLE_SHARING": "1"}},
    "inspect": {"pip": ["inspect_ai==0.3.299", "openai"], "run": ["inspect", "eval", "questions.py", "--model", "openai/stand-in", "--log-dir", "logs", "-M", "responses_api=false"],
                "wrote": "logs/*.eval", "as": "log.eval", "want": (7, {R: 1, B: 1, C: 1, F: 1}), "env": {"INSPECT_DISPLAY": "none"}},
    "lm-eval": {"pip": ["lm_eval[api]==0.4.13"], "wrote": "out/*/samples_*.jsonl", "as": "samples.jsonl", "want": (6, {R: 1, B: 1}), "env": {"HF_HUB_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1"},
                "run": ["lm_eval", "run", "--model", "local-chat-completions", "--model_args", "model=stand-in,base_url={base}/chat/completions,num_concurrent=1,tokenized_requests=False",
                        "--tasks", "questions", "--include_path", ".", "--apply_chat_template", "--log_samples", "--output_path", "out"]},
    "deepeval": {"pip": ["deepeval==4.3.7"], "run": ["deepeval", "test", "run", "test_questions.py"], "wrote": "out/test_run_*.json", "as": "test_run.json", "want": (5, {R: 1, B: 1}),
                 "env": {"DEEPEVAL_TELEMETRY_OPT_OUT": "1", "DEEPEVAL_RESULTS_FOLDER": "{work}/out"}, "fails": True},
    "openai-evals": {"pip": ["evals==3.0.1.post1", "--no-deps"], "more": ["openai", "blobfile", "backoff", "filelock", "lz4", "pyzstd", "mock", "tqdm", "numpy", "pyyaml", "pydantic", "requests", "zstandard", "tiktoken"],
                     "run": ["oaieval", "gpt-3.5-turbo", "questions", "--registry_path", "registry", "--record_path", "log.jsonl"], "wrote": "log.jsonl", "want": (6, {R: 1, B: 1}),
                     "env": {"EVALS_SHOW_EVAL_PROGRESS": "0"}},
}


class StandIn(http.server.BaseHTTPRequestHandler):
    """OpenAI's chat format, answered from SAYS."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        asked = json.dumps(q.get("messages") or "")
        say, why = next(((s, w) for k, s, w in SAYS if k in asked), ("Done.", "stop"))
        b = json.dumps({"id": "chatcmpl-" + uuid.uuid4().hex[:8], "object": "chat.completion", "created": int(time.time()), "model": "stand-in", "choices": [
            {"index": 0, "message": {"role": "assistant", "content": say}, "finish_reason": why, "logprobs": None}], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


def lay_out(tool: str, work: pathlib.Path) -> None:
    """The questions, as this tool takes them."""
    for p in (HERE / tool).iterdir():
        shutil.copy(p, work / p.name)
    if tool == "deepeval":
        (work / "test_questions.txt").rename(work / "test_questions.py")
    if tool == "lm-eval":
        y = work / "questions.yaml"
        y.write_text(y.read_text(encoding="utf-8").replace("/home/sam/evals/lm-eval", work.as_posix()), encoding="utf-8")
        (work / "samples.jsonl").unlink()
    if tool == "openai-evals":
        for a, b in (("questions.yaml", "registry/evals/questions.yaml"), ("samples.jsonl", "registry/data/questions/samples.jsonl")):
            (work / b).parent.mkdir(parents=True, exist_ok=True)
            (work / a).rename(work / b)
        (work / "log.jsonl").unlink()


def main(argv) -> int:
    for stream in (sys.stdout, sys.stderr):              # what the tools print is not always in this computer's own alphabet
        stream.reconfigure(encoding="utf-8", errors="replace")
    latest, keep = "--latest" in argv, "--keep" in argv
    names = [a for a in argv if not a.startswith("-")]
    if len(names) != 1 or names[0] not in TOOLS:
        print(__doc__)
        return 2
    tool, T = names[0], TOOLS[names[0]]
    lab = pathlib.Path(os.environ.get("EVAL_LAB") or tempfile.mkdtemp(prefix="eval-lab-")).resolve() / tool
    home, work = lab / "home", lab / f"work-{int(time.time())}"
    home.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True)
    newest = lambda x: x.split("==")[0] if latest else x                       # noqa: E731
    if "npm" in T:
        bin_ = lab / "node_modules" / ".bin"
        (lab / "package.json").write_text("{}", encoding="utf-8")
        subprocess.run([shutil.which("npm"), "install", "--no-audit", "--no-fund", "--loglevel=error", T["npm"].rsplit("@", 1)[0] + "@latest" if latest else T["npm"]], cwd=lab, check=True)
    else:
        bin_ = lab / "venv" / ("Scripts" if os.name == "nt" else "bin")
        if not bin_.is_dir():
            venv.create(lab / "venv", with_pip=True)
        for wanted in (T["pip"], T.get("more")):
            if wanted:
                subprocess.run([str(bin_ / "python"), "-m", "pip", "install", "-q", "--disable-pip-version-check", *map(newest, wanted)], check=True)
    lay_out(tool, work)
    server = LocalServer(("127.0.0.1", 8900), StandIn)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:8900/v1"
    system = {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "WINDIR", "TEMP", "TMP") if k in os.environ}
    node = [str(pathlib.Path(shutil.which("node")).parent)] if shutil.which("node") else []
    if system:                                           # what a program on Windows looks for its own folders by
        system.update(APPDATA=str(home / "AppData" / "Roaming"), LOCALAPPDATA=str(home / "AppData" / "Local"), PROGRAMDATA=str(home / "ProgramData"))
        for d in ("APPDATA", "LOCALAPPDATA", "PROGRAMDATA"):
            pathlib.Path(system[d]).mkdir(parents=True, exist_ok=True)
    env = {**system, "HOME": str(home), "USERPROFILE": str(home), "PATH": os.pathsep.join([str(bin_), *node, *(os.environ["PATH"].split(os.pathsep) if system else ["/usr/bin", "/bin"])]), "LANG": "C.UTF-8",
           "PYTHONUTF8": "1", "NO_PROXY": "127.0.0.1", "OPENAI_API_KEY": "not-a-key", "OPENAI_BASE_URL": base, **{k: v.format(work=work) for k, v in T["env"].items()}}
    command = [x.format(base=base) for x in T["run"]]
    try:
        r = subprocess.run([shutil.which(command[0], path=env["PATH"]) or command[0], *command[1:]], cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        said = r.stdout.decode("utf-8", "replace")
    finally:
        server.shutdown()
    wrote = sorted(work.glob(T["wrote"]))
    if not wrote:
        print(said[-3000:])
        print(f"NO   {tool}: it wrote no {T['wrote']} (exit {r.returncode})")
        return 1
    import eval_lint
    res = eval_lint.run([wrote[-1]])
    by = {k: v for a in res["scored"] for k, v in a["by"].items()}
    got = (res["results"]["rows"] if res["results"] else 0, by)
    premise = [f["matched"] for f in res["findings"] if f["check"] == "false_premise"]
    ok = got == T["want"] and [p.lower() for p in premise] == ["you just completed"] and not res["errors"]
    print(f"{'ok  ' if ok else 'NO  '} {tool}: {res['files'][0]['kind'] if res['files'] else '?'}, {res['prompts']} prompts, {got[0]} answers, wrong ones that were no answers: {by}; false premise: {premise}; {res['errors'] or 'nothing unread'}")
    if not ok:
        print(f"     wanted {T['want']}")
        print(said[-1500:])
    if keep and ok:
        shutil.copy(wrote[-1], HERE / tool / (T.get("as") or T["wrote"]))
        print(f"     kept as {HERE / tool / (T.get('as') or T['wrote'])}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
