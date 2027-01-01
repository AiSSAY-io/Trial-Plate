# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
tools_apps.py — Tally and Trial Plate put into the other assistants on this computer.

A person opens the tool, presses "Add Tally" beside ChatGPT, and from then on
asks there: "check what my coding agent just told me". Which programs there
are, and how each is asked to take a helper, is in other_apps.py; Cupel is
put into the same ones the same way.

    python3 tally.py --apps               which are on this computer, and which it was added to from here
    python3 tally.py --add chatgpt        what the button does
    python3 tally.py --remove chatgpt     and out again
    python3 tally.py --add other          for a program there is no command for: what to tell it

and the same with trial_plate.py.

WHAT IS WRITTEN, AND WHEN. Nothing, until a person asks for it. Then a copy of
the tool goes into the person's own AiSSAY folder (`~/.aissay/tally`), and the
program's own command is run, which tells that program where the copy is. It
is a copy because a Mac keeps other apps out of Downloads, Documents and the
Desktop, where most people have what they downloaded (D251), and because a
download is thrown away one day. What the program is told to start is one
small file there, and that goes on to the newest copy: a newer Tally, opened
once, is the one that answers from then on, and nothing is added again.

Standard library only.
"""
from __future__ import annotations

import ast
import json
import os
import pathlib
import re
import sys
import threading

import other_apps
import tools_connect as C

HERE = pathlib.Path(__file__).resolve().parent
STARTER = "start.py"                     # what another program starts
NOW = "now"                              # which copy that goes on to
ADDED = "added.json"                     # which programs it was added to from here, and when
CLAUDE = "claude-app"                    # Claude's own app takes a file, and not a command
OTHER = "other"                          # any other program that takes an MCP server: a person tells it, by hand
_ONE_AT_A_TIME = threading.Lock()

START = '''\
# Written by {title}. A program with an assistant in it starts this, and this goes on to the copy of {title} beside it, in the
# folder that the file called "now" names. A newer {title}, opened once, puts its own copy here: nothing has to be added again.
# When {title} is in none of your programs any more, this whole folder can go in the bin.
import os
import runpy
import sys

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "now"), encoding="utf-8") as f:
    at = os.path.join(here, f.read().strip())
sys.path.insert(0, at)
sys.argv = [os.path.join(at, "{command}"), "--mcp"]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


# ---- the copy ------------------------------------------------------------------------

def home(T: dict, at=None) -> pathlib.Path:
    """The tool's own folder in the person's AiSSAY folder."""
    return pathlib.Path(at or os.environ.get("AISSAY_HOME") or pathlib.Path.home() / ".aissay") / T["server"]["name"]


def parts(T: dict, version: str) -> dict:
    """{name: bytes} of all that the tool's command can come to read when a
    program starts it: every module it can import, worked out from the code
    itself, and the table they are told by."""
    found, todo = {}, [pathlib.PurePath(T["command"]).stem]
    while todo:
        name = todo.pop()
        p = HERE / f"{name}.py"
        if f"{name}.py" in found or not p.is_file():
            continue
        found[f"{name}.py"] = p.read_bytes()
        for n in ast.walk(ast.parse(found[f"{name}.py"])):
            if isinstance(n, ast.Import):
                todo += [x.name.split(".")[0] for x in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                todo.append(n.module.split(".")[0])
    found[C.TABLE_FILE] = C.table_path(T["server"]["name"]).read_bytes()
    found["VERSION"] = f"{version}\n".encode()
    return {**found, **{x: (HERE / x).read_bytes() for x in ("LICENSE", "NOTICES.md") if (HERE / x).is_file()}}


def put(T: dict, version: str, at=None) -> pathlib.Path:
    """Put this copy of the tool where another program can start it, and give
    the small file that program is told to start. The copy is whole before
    the note that sends anybody to it is changed."""
    h = home(T, at)
    which = other_apps.keep(h, parts(T, version))
    for name, text in ((NOW, which + "\n"), (STARTER, START.format(title=T["server"]["title"], command=T["command"]))):
        p = h / name
        if not p.is_file() or p.read_text(encoding="utf-8") != text:
            q = h / f"{name}.{os.getpid()}.new"
            q.write_text(text, encoding="utf-8")
            os.replace(q, p)
    return h / STARTER


def _number(version) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(version)))


def freshen(T: dict, version: str, at=None) -> bool:
    """A newer copy of the tool has just been opened: where a program has an
    older one, this is the one that answers from now on. An older one that is
    opened changes nothing, and where it was never added nothing is written."""
    h = home(T, at)
    try:
        there = (h / (h / NOW).read_text(encoding="utf-8").strip() / "VERSION").read_text(encoding="utf-8")
        if _number(version) < _number(there):
            return False
        put(T, version, at)
        return True
    except (OSError, ValueError, SyntaxError):
        return False


def this_python() -> str:
    """The Python a program is told to start: this one; or, where this one
    was made for a while (`uvx`, a virtual environment), the one it was made
    from. What it starts needs nothing but Python itself."""
    base = getattr(sys, "_base_executable", None)
    return base if sys.prefix != sys.base_prefix and base and os.path.isfile(base) else os.path.abspath(sys.executable)


def start(T: dict, at=None) -> dict:
    return {"command": this_python(), "args": [str(home(T, at) / STARTER)]}


# ---- put in, and taken out ------------------------------------------------------------

def claude_file(T: dict):
    """The file that adds the tool to Claude's app, where the download has
    it, or None: a copy that a package manager made has none."""
    p = HERE / C.file_name(T)
    return p if p.is_file() else None


def claude_link(T: dict) -> str:
    """And where anybody can have it from."""
    return T["about"]["repository"] + "/raw/main/" + C.file_name(T).replace(" ", "%20")


def look(T: dict, at=None, path=None) -> list:
    return other_apps.look(home(T, at) / ADDED, path)


def add(T: dict, version: str, app, at=None, path=None, run=None) -> dict:
    """What "Add Tally" does: {"done": True}, or {"refused": why} and, where
    a person can do it by hand, {"command": what to type}."""
    if app == CLAUDE:
        p = claude_file(T)
        if p is None or not other_apps.can_hand_over():
            return {"refused": "the file that adds it to the Claude app is not here", "link": claude_link(T)}
        return {"done": True} if other_apps.hand_to_computer(p) else {"refused": "this computer did not open the file", "link": claude_link(T)}
    if app not in other_apps.APPS:
        return {"refused": "that is not one of the programs this can be put into"}
    with _ONE_AT_A_TIME:                                 # two presses are one after the other
        try:
            put(T, version, at)
        except OSError:
            return {"refused": f"the folder {home(T, at)} could not be written to"}
        return other_apps.add(app, T["server"]["name"], start(T, at), home(T, at) / ADDED, path, run)


def remove(T: dict, app, at=None, path=None, run=None) -> dict:
    with _ONE_AT_A_TIME:
        return other_apps.remove(app, T["server"]["name"], start(T, at), home(T, at) / ADDED, path, run)


def by_hand(T: dict, version: str, at=None) -> dict:
    """For a program there is no button for: what it has to be told."""
    with _ONE_AT_A_TIME:
        try:
            put(T, version, at)
        except OSError:
            return {"refused": f"the folder {home(T, at)} could not be written to"}
    return {"name": T["server"]["name"], **start(T, at)}


def again(row: dict) -> str:
    """What a person does before the program knows: each reads its list of
    helpers when it starts."""
    return ("Quit ChatGPT and open it again (on a Mac, closing its window does not quit it). In Codex, start a new session." if row.get("shared")
            else f"Start {row['name']} again.")


# ---- typed -----------------------------------------------------------------------------

def named(word) -> str | None:
    """A program, by what anybody would call it."""
    w = re.sub(r"[^a-z]", "", str(word).lower())
    if w in ("claude", "claudeapp", "claudedesktop", OTHER):
        return OTHER if w == OTHER else CLAUDE
    return "codex" if w in ("chatgpt", "openai") else next((a for a, A in other_apps.APPS.items()
                                                            if w in (re.sub(r"[^a-z]", "", a), re.sub(r"[^a-z]", "", A["name"].lower()), A["command"]) and w), None)


def typed(key: str, version: str, what: str, word=None) -> int:
    """`--apps`, `--add NAME` and `--remove NAME`. 0 when it was done, 1 when
    a program would not take it, 2 for a name that is none of them."""
    T = C.table(key)
    title, name = T["server"]["title"], T["server"]["name"]
    if what == "apps":
        rows = look(T)
        for r in rows:
            print(f"{r['name']:<20} {'added ' + r['added'][:10] if r['added'] else 'not added'}")
        if not rows:
            print(f"None of the programs {title} can be put into by itself is on this computer: {', '.join(other_apps.known())}.")
        print("\nTo put it into one: --add NAME. Claude's own app: --add claude. Any other program that takes an MCP server: --add other")
        return 0
    app = named(word)
    if app is None:
        print(f"{word!r} is none of the programs there is a command for: Claude, {', '.join(other_apps.known())}. For any other: --add other", file=sys.stderr)
        return 2
    if app == OTHER:
        r = by_hand(T, version) if what == "add" else {"refused": "where it was added by hand, it is taken out by hand, in that program's settings"}
        print(f"That did not work: {r['refused']}." if r.get("refused") else "A program that takes an MCP server starts it with this, in its settings or its settings file:\n"
              + json.dumps({"mcpServers": {name: {"command": r["command"], "args": r["args"]}}}, indent=2))
        return 1 if r.get("refused") else 0
    r = add(T, version, app) if what == "add" else remove(T, app) if app != CLAUDE else {"refused": "it is taken out in the Claude app itself, under Settings, Extensions"}
    row = next((x for x in look(T) if x["id"] == app), {"name": "Claude" if app == CLAUDE else other_apps.APPS[app]["name"]})
    if r.get("by_hand"):
        print(f"{row['name']} has no command for taking one out. Open {r['by_hand']} and delete the part called {name}.")
    elif r.get("done") and app == CLAUDE:
        print(f"The Claude app is asking whether to install {title}. Press Install there.")
    elif r.get("done"):
        print(f"{title} is {'in' if what == 'add' else 'out of'} {row['name']}. {again(row)}" + (f"\nThen ask it: {T['page']['ask']}" if what == "add" else ""))
    else:
        print(f"{row['name']}: {r['refused']}." + (f"\nBy hand, in a terminal: {r['command']}" if r.get("command") else f"\nIt is here: {r['link']}" if r.get("link") else ""))
    return 0 if r.get("done") else 1


# ---- on the tool's page -----------------------------------------------------------------

BUTTON = '<button type="button" id="addopen" aria-expanded="false" aria-controls="adding">Add to your assistant</button>'

PANEL = """<section id="adding" class="card" aria-labelledby="addh" hidden><h2 id="addh">Ask {title} from your assistant</h2>
<p class="meta">Add it to an app you already talk to. Then ask there, in your own words: “{say}”.</p>
<div id="approws" aria-live="polite"></div><p class="meta" id="appnone" hidden></p>
<details id="byhand"><summary>My app is not in this list</summary><div id="byhandsay"></div></details>{more}
<p class="meta fine">Adding it puts a copy of {title} in the .aissay folder in your home folder, and the app is told about it by the app’s own command. An assistant you add it to reads what {title} answers: {reads}. What looks like a password or a key is taken out first.</p></section>"""

STYLE = """
#adding h2{margin:0 0 6px}#adding .meta a{color:inherit}#approws{margin:14px 0 6px}
.app{display:grid;grid-template-columns:1fr auto;gap:4px 14px;align-items:center;border-top:1px solid var(--rule);padding:11px 0}.app b{font-weight:600}
.app .said{grid-column:1/-1;min-width:0}.app .said:empty{display:none}.app p{margin-top:2px;font-size:15px}.app .row{margin:8px 0 2px}a.btn{text-decoration:none;display:inline-block}
.fine{margin-top:14px;max-width:70ch}#byhand dl{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:12px 0}#byhand dt{color:var(--lead)}#byhand dd{margin:0;overflow-wrap:anywhere}
"""

SCRIPT = r"""
const appNow={};
const quote=()=>el('p',{},'Then ask: “'+TOOL.ask+'”');
function appRow(name,said,act){return el('div',{class:'app'},el('b',{},name),act,el('div',{class:'said'},said))}
function appButton(id){const b=el('button',{type:'button','aria-label':'Add '+TOOL.title+' to '+id.name},'Add '+TOOL.title);b.addEventListener('click',()=>{appDo('add',id,b)});return b}
async function appDo(what,a,b){b.disabled=true;b.textContent=what==='add'?'Adding':'Taking it out';let r;try{r=await ask(what,{id:a.id})}catch(e){r={refused:e.message}}appNow[a.id]={what,...r};await apps()}
function appSaid(a){const n=appNow[a.id],out=[];
if(n&&n.refused)out.push(el('p',{},'That did not work: '+n.refused+'.'+(n.command?' It can be typed in a terminal instead:':'')),n.command&&el('pre',{},n.command),n.command&&el('div',{class:'row'},copier('Copy it',()=>n.command)),n.link&&el('p',{},el('a',{href:n.link,rel:'noreferrer'},'Get the file from GitHub')));
else if(n&&n.what==='add'&&a.id==='claude-app')out.push(el('p',{},'The Claude app is asking whether to install it. Press Install there.'),quote());
else if(n&&n.what==='add')out.push(el('p',{},'Added. '+a.again),quote(),el('div',{class:'row'},copier('Copy the question',()=>TOOL.ask)));
else if(n&&n.by_hand)out.push(el('p',{},a.name+' has no command for that. Open ',el('code',{},n.by_hand),' and delete the part called '+TOOL.name+'.'));
else if(a.added)out.push(el('p',{class:'meta'},'Added '+new Date(a.added).toLocaleDateString()+'.'));return out}
async function apps(){let r;try{r=await ask('apps')}catch(e){$('#approws').replaceChildren(el('p',{class:'note'},e.message));return}
const box=$('#approws'),put=[];
if(r.claude){const c={id:'claude-app',name:'Claude'};put.push(appRow('Claude',appSaid(c),r.claude==='link'?el('a',{class:'btn',href:r.link,rel:'noreferrer'},'Get the file'):appButton(c)))}
for(const a of r.apps){const out=el('button',{type:'button',class:'link','aria-label':'Take '+TOOL.title+' out of '+a.name},'Take it out');out.addEventListener('click',()=>appDo('remove',a,out));put.push(appRow(a.name,appSaid(a),a.added?out:appButton(a)))}
box.replaceChildren(...put);const none=$('#appnone');none.hidden=!!r.apps.length;none.textContent='It looked for '+r.known.join(', ').replace(/, ([^,]*)$/,' and $1')+', and found none of them on this computer.'}
$('#addopen').addEventListener('click',()=>{const p=$('#adding'),open=p.hidden;p.hidden=!open;$('#addopen').setAttribute('aria-expanded',String(open));if(open)apps()});
$('#byhand').addEventListener('toggle',async()=>{const box=$('#byhandsay');if(!$('#byhand').open||box.firstChild)return;let r;try{r=await ask('byhand')}catch(e){r={refused:e.message}}
if(r.refused){box.replaceChildren(el('p',{class:'note'},r.refused));return}
const line=(k,v)=>[el('dt',{},k),el('dd',{},el('code',{},v))],json=JSON.stringify({mcpServers:{[r.name]:{command:r.command,args:r.args}}},null,2);
box.replaceChildren(el('p',{},'Any app that takes an MCP server can have it. Where the app asks, give it these. In ChatGPT’s app the place is Settings, MCP servers, Add server, STDIO, and then Restart.'),
el('dl',{},line('Name',r.name),line('Command',r.command),line('Argument',r.args.join(' '))),el('div',{class:'row'},copier('Copy the command',()=>r.command),copier('Copy the argument',()=>r.args.join(' ')),copier('Copy all of it as JSON',()=>json)))});
if(START.adding)$('#addopen').click();
"""


def panel(T: dict) -> str:
    more = T["page"].get("more")
    return PANEL.format(title=T["server"]["title"], say=T["page"]["say"], reads=T["page"]["reads"],
                        more=f'\n<p class="meta fine">{more["say"]} <a href="{more["link"]}" rel="noreferrer">{more["link_says"]}</a></p>' if more else "")


def script(T: dict) -> str:
    """What both pages have for it; `START` is the page's own."""
    return "const TOOL=" + json.dumps({"name": T["server"]["name"], "title": T["server"]["title"], "ask": T["page"]["ask"]}).replace("<", "\\u003c") + ";" + SCRIPT


def doors(T: dict, version: str) -> dict:
    """What a tool's page can ask for (desk.Desk's `api`). None of it reads
    a path, a command or a word of a command from the page: a program is
    named by its short name in the table, and the table says the rest."""
    def apps(q):
        here = claude_file(T) is not None
        rows = sorted(look(T), key=lambda r: not r["shared"])                          # ChatGPT's app first: it is the one most people have
        return {"apps": [{**r, "again": again(r)} for r in rows], "known": other_apps.known(), "link": claude_link(T),
                "claude": ("file" if here else "link") if other_apps.can_hand_over() else None}
    return {"apps": apps, "add": lambda q: add(T, version, str(q.get("id"))), "remove": lambda q: remove(T, str(q.get("id"))), "byhand": lambda q: by_hand(T, version)}


if __name__ == "__main__":
    print(__doc__)
    sys.exit(0)
