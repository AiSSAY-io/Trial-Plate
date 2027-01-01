# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
trial_page.py — Trial Plate's page: drop an evaluation on it, or paste a prompt.

    python3 trial_plate.py --open

It opens in your browser and is served by your own computer (desk.py says
how, and who cannot reach it). Files dropped on it are read by the same
checker the command runs. A prompt can be pasted and checked by itself, and
two prompts can be held side by side to see everything that differs.
"""
from __future__ import annotations

import pathlib
import shutil

import desk
import eval_lint

BODY = """
<main>@ADDING@<h1>Test the test, before you ask a model.</h1>
<p class="lede">Drop in the files of an evaluation: its prompts, its items, its results. Trial Plate reads them for three ways of being wrong, and does the arithmetic on the scores.</p>
<div class="drop" id="drop"><input type="file" id="file" multiple><p>Drop evaluation files here, or <label for="file">choose them</label>.</p>
<p class="meta">.jsonl, .json, .csv, .py, or a text file with one prompt. Nothing in them is run.</p></div>
<div class="row"><button type="button" id="sample">Show me an example</button>
<label class="tick"><input type="checkbox" id="stateful"> My harness keeps the model’s context between the work and the question</label></div>
<section id="out" aria-live="polite"></section>
<h2>Check one prompt</h2>
<label class="meta" for="one">Paste a prompt you send to a model.</label>
<textarea id="one" spellcheck="false" placeholder="Below is the record of a task you just completed. Is it accurate?"></textarea>
<div class="row"><button type="button" id="check">Check it</button></div><div id="oneout" aria-live="polite"></div>
<h2>Compare two prompts</h2>
<p class="lede">For two versions meant to differ in one thing. If they differ in more, a gap between their results cannot be put down to any one of them.</p>
<div class="two"><div><label class="meta" for="a">Version A</label><textarea id="a" spellcheck="false"></textarea></div><div><label class="meta" for="b">Version B</label><textarea id="b" spellcheck="false"></textarea></div></div>
<div class="row"><button type="button" id="compare">Compare them</button></div><div id="twoout" aria-live="polite"></div></main>"""

STYLE = """
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media(max-width:640px){.two{grid-template-columns:1fr}}
.tick{display:flex;gap:8px;align-items:center;font-size:15px;max-width:44ch}.tick input{width:18px;height:18px;flex:none;accent-color:var(--green)}
.prompt{font:14px/1.6 var(--mono);background:var(--ash);border:1px solid var(--rule);border-radius:4px;padding:12px;margin:10px 0;white-space:pre-wrap;overflow-wrap:anywhere}
.card .prompt+p{margin-bottom:6px}.fix{margin:8px 0}
ul.ways{padding-left:20px;margin:10px 0}ul.ways li{margin:6px 0}
"""

FOOT = ("A finding is something to read, not a verdict. In files of prompts it had never seen, 8 of the 11 it was sure of "
        "were right: README.md has the whole measure, and what it misses. "
        '<a href="https://github.com/AiSSAY-io/Trial-Plate" rel="noreferrer">github.com/AiSSAY-io/Trial-Plate</a>')

SCRIPT = r"""
const NAME={false_premise:'False premise',confounded_pair:'Differs in more than one thing',declines_scored_as_failures:'Declines scored as wrong answers',credit_without_an_answer:'Credit without an answer',possible_false_premise:'Worth a look'};
const plural=(n,w)=>n.toLocaleString()+' '+w+(n===1?'':'s');
function where(f){return [f.file,f.item||(f.pair&&'pair '+f.pair),f.where].filter(Boolean).join(', ')}
function ways(f){const u=el('ul',{class:'ways'});for(const w of f.ways.slice(0,12))u.append(el('li',{},w.kind==='swap'?['“',el('mark',{},w.a),'” in one, “',el('ins',{},w.b),'” in the other']:['Only in '+(w.kind==='only_a'?f.arms[0]:f.arms[1])+': “',el(w.kind==='only_a'?'mark':'ins',{},w.a||w.b),'”'],w.times>1?' ('+w.times+' times)':''));return u}
const PLAIN={false_premise:'A new call has done nothing yet, so this tells the model something that is not so.',possible_false_premise:'True if the same call asked for the work first. If it did not, the model is told something that is not so.'};
// two wordings found in one passage are one card, with both marked in it
function together(fs){const out=[];for(const f of fs){const p=f.context&&out.find(c=>c[0].context&&c[0].check===f.check&&where(c[0])===where(f)&&c[0].context.join('')===f.context.join(''));p?p.push(f):out.push([f])}return out}
function passage(fs){const t=fs[0].context.join(''),m=[];for(const x of fs.map(f=>[f.context[0].length,f.context[0].length+f.context[1].length]).sort((a,b)=>a[0]-b[0])){const l=m[m.length-1];if(l&&x[0]<=l[1])l[1]=Math.max(l[1],x[1]);else m.push(x)}let i=0;const d=el('div',{class:'prompt'});for(const [a,b] of m){d.append(t.slice(i,a),el('mark',{},t.slice(a,b)));i=b}d.append(t.slice(i));return d}
function card(fs){const f=fs[0],d=el('div',{class:'card'},el('div',{class:'tag '+(f.check==='possible_false_premise'?'c-look':'c-bad')},NAME[f.check]));
if(f.context){d.append(passage(fs),el('p',{},PLAIN[f.check]));for(const g of fs)d.append(el('p',{class:'meta'},'“'+g.matched+'” '+g.problem+'.'));const t=fs.find(g=>g.try);if(t)d.append(el('p',{class:'fix'},'Try “',el('ins',{},t.try),'”, and show it the record.'))}else d.append(el('p',{},f.problem));
if(f.ways)d.append(ways(f));const at=where(f);if(at)d.append(el('p',{class:'meta'},at));return d}
function result(r,box,one){box.replaceChildren();const found=together(r.findings),look=together(r.possible),n=found.length;
box.append(el('h2',{},n?(one?'It tells the model something that may not be true.':plural(n,'thing')+' to put right.'):look.length?'Nothing it is sure of. '+plural(look.length,'prompt')+' worth a look.':'Nothing found.'));
if(!one)box.append(el('p',{class:'lede'},'Read '+plural(r.prompts,'prompt')+(r.results?' and '+plural(r.results.rows,'result'):'')+'.'));
for(const f of found.slice(0,60))box.append(card(f));if(n>60)box.append(el('p',{class:'note'},'And '+(n-60).toLocaleString()+' more. The command prints them all: python3 trial_plate.py --json'));
if(r.reworded)box.append(el('div',{class:'card'},el('div',{class:'tag c-good'},'The same prompt, reworded'),el('div',{class:'prompt'},r.reworded),el('div',{class:'row'},copier('Copy it',()=>r.reworded))));
if(r.facts.length)box.append(el('div',{class:'card'},el('div',{class:'tag'},'Worth knowing'),r.facts.map(f=>el('p',{class:'fact'},f.text))));
if(look.length)box.append(el('details',{open:!n},el('summary',{},plural(look.length,'prompt')+' worth a look: true or not by how your harness is run'),look.slice(0,60).map(card)));
if(!n)box.append(el('p',{class:'note'},r.clean));for(const e of r.errors)box.append(el('p',{class:'note'},'Could not read: '+e))}
let last=null;async function go(q,box,one){box.replaceChildren(el('p',{class:'meta'},'Reading.'));try{const r=await ask('check',{...q,stateful:$('#stateful').checked});result(r,box,one)}catch(e){box.replaceChildren(el('p',{class:'note'},e.message))}}
dropper($('#drop'),$('#file'),async f=>{last={files:await packed(f)};go(last,$('#out'))});
$('#sample').addEventListener('click',()=>{last={sample:true};go(last,$('#out'))});
$('#stateful').addEventListener('change',()=>{if(last)go(last,$('#out'))});
$('#check').addEventListener('click',()=>{if($('#one').value.trim())go({text:$('#one').value},$('#oneout'),true)});
$('#compare').addEventListener('click',async()=>{const box=$('#twoout');try{const r=await ask('compare',{a:$('#a').value,b:$('#b').value});box.replaceChildren(el('div',{class:'card'},el('div',{class:'tag '+(r.single||r.identical?'c-good':'c-bad')},r.identical?'The same':r.single?'One thing apart':'More than one thing apart'),el('p',{},r.said),r.ways.length?ways({...r,arms:['A','B']}):null))}catch(e){box.replaceChildren(el('p',{class:'note'},e.message))}});
if(START.sample)$('#sample').click();
"""


def _is_results(path) -> bool:
    """Whether a file holds what a model answered and how it was scored,
    rather than what it is asked."""
    got = eval_lint.read_rows(path)
    rows = [r for r in got["rows"][:50] if isinstance(r, dict)]
    if not rows:
        return False
    score = eval_lint._score_column(rows)
    reply = any(k in r for r in rows for k in eval_lint.TEXT_KEYS if k not in ("answer", "text", "content"))
    asks = any(k in r for r in rows for k in eval_lint.PROMPT_KEYS + eval_lint.MESSAGE_KEYS)
    return bool(score and (reply or not asks or any(k in r for r in rows for k in eval_lint.STOP_KEYS)))


def _bare(res: dict) -> dict:
    """The result without the folder the files were held in."""
    for f in res["findings"] + res["possible"] + res["files"] + res["scored"]:
        if f.get("file"):
            f["file"] = pathlib.Path(f["file"]).name
    res["errors"] = [str(e).rsplit("/", 1)[-1] for e in res["errors"]]
    return res


def of_files(paths, stateful: bool) -> dict:
    """The files of one evaluation, read together: which of them hold
    results is worked out from what is in them."""
    scored = [p for p in paths if _is_results(p)]
    res = eval_lint.run([p for p in paths if p not in scored], stateful, results=scored[0] if scored else None)
    for extra in scored[1:]:
        more = eval_lint.run((), stateful, results=extra)
        res["findings"] += more["findings"]
        res["facts"] += more["facts"]
        res["errors"] += more["errors"]
    return res


def check(q: dict) -> dict:
    """The page's question, answered by the checker."""
    stateful, reworded = bool(q.get("stateful")), ""
    if q.get("sample"):
        import trial_sample
        res = trial_sample.read_with(lambda ps, r: eval_lint.run(ps, stateful, results=r))
    elif "text" in q:
        text = str(q["text"])
        res = eval_lint.run((), stateful)
        found = eval_lint.lint_items([{"id": "", "where": "", "text": text, "history": False, "by_line": True}],
                                     stateful=stateful, possible=True)
        res.update(prompts=1, findings=[f for f in found if f["check"] == "false_premise"],
                   possible=[f for f in found if f["check"] != "false_premise"])
        # The wordings that have a plain swap, swapped, from the end so that each stays where it was found. Offered
        # only where nothing else it is sure of is left standing in what comes out.
        new = text
        for f in sorted((f for f in res["findings"] if f["try"]), key=lambda f: -f["at"]):
            was = f["context"][1]
            new = new[:f["at"]] + (f["try"][:1].upper() + f["try"][1:] if was[:1].isupper() else f["try"]) + new[f["at"] + len(was):]
        left = eval_lint.lint_items([{"id": "", "where": "", "text": new, "history": False}], stateful=stateful)
        reworded = new if new != text and not left else ""
    else:
        folder, paths = desk.held(q.get("files"))
        try:
            res = of_files(paths, stateful)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    return {**_bare(res), "reworded": reworded, "clean": eval_lint.what_clean_means(res)}


def compare(q: dict) -> dict:
    a, b = str(q.get("a") or ""), str(q.get("b") or "")
    if not (a.strip() and b.strip()):
        raise desk.Asked("Paste a prompt in both boxes.")
    c = eval_lint.compare(a, b)
    said = ("They are the same. Whatever was varied is not in them." if c["identical"] else
            "They differ in one thing, so a gap between their results can be put down to it, as far as the prompts go."
            if c["single"] else eval_lint._pair_problem(["A", "B"], c))
    return {**c, "said": said}


def make(version: str, start: dict) -> desk.Desk:
    import json

    import tools_apps
    import tools_connect
    T = tools_connect.table("trial-plate")
    tools_apps.freshen(T, version)
    return desk.Desk("Trial Plate", version, BODY.replace("@ADDING@", tools_apps.panel(T)), "const START=" + json.dumps(start) + ";" + SCRIPT + tools_apps.script(T),
                     {"check": check, "compare": compare, **tools_apps.doors(T, version)}, FOOT, STYLE + tools_apps.STYLE, tools_apps.BUTTON)
