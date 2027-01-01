#!/usr/bin/env node
// Copyright © 2026 AiSSAY, Inc. All rights reserved.
// Use is governed by the LICENSE file that ships with this copy.
//
// tools_connector.cjs — the half of Tally's and Trial Plate's connector that Claude's desktop app starts (20.14.0).
//
// Claude's app speaks MCP to this program over its standard input and output, and brings the Node that runs it. For every
// tool call this runs the tool once, on the Python that is on this computer, hands it the call as one line of JSON and hands
// the answer back. What a tool does, and every word it says, is the Python half's; what a tool is called and what it is
// for is in connect.json. Nothing about either is said here.
//
// WHAT IT HOLDS TO
//   - It loads nothing but Node itself: four built-in modules, no package to fetch and none to trust.
//   - It opens no connection to anything, writes no file and installs nothing.
//   - Where there is no Python it says so in plain words, with what to do, and looks again at the next call: a person who
//     then installs it does not have to start Claude again.
//   - What is asked to stop is stopped: a call that is cancelled ends the program that was answering it.
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');

const HERE = __dirname;
const PROTOCOLS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05'];         // newest first; all begin with `initialize`
const TABLE = JSON.parse(fs.readFileSync(path.join(HERE, 'connect.json'), 'utf8'));
const VERSION = fs.readFileSync(path.join(HERE, 'VERSION'), 'utf8').trim();
const WORKER = path.join(HERE, TABLE.worker);
const MAX_LINE = 8 * 1024 * 1024;        // one message in: a pasted file is the longest thing a tool takes
const MAX_ANSWER = 16 * 1024 * 1024;
const TIMEOUT_MS = Math.max(0.2, Number(process.env.AISSAY_CONNECT_TIMEOUT) || 230) * 1000;     // the app itself gives up a little later
const AT_ONCE = 4;
const WINDOWS = process.platform === 'win32';

const TOOLS = TABLE.tools.map((t) => ({
  name: t.name,
  title: t.title,
  description: t.description,
  inputSchema: t.input,
  annotations: { title: t.title, readOnlyHint: true, destructiveHint: false, openWorldHint: false },
}));
const NAMES = new Set(TOOLS.map((t) => t.name));

function log(line) {
  try { process.stderr.write('[' + TABLE.server.name + '] ' + line + '\n'); } catch (e) { /* nowhere to say it */ }
}

function send(message) {
  try { process.stdout.write(JSON.stringify(message) + '\n'); } catch (e) { /* the app has gone */ }
}

// Every character past plain ASCII as \uXXXX, so that no computer's own character set can change it on the way.
function ascii(text) {
  return text.replace(/[\u007f-\uffff]/g, (c) => '\\u' + ('000' + c.charCodeAt(0).toString(16)).slice(-4));
}

// Run something small and say how it went: { ok, out }. It never throws, and never waits long.
function small(command, args, ms) {
  return new Promise((resolve) => {
    let out = '';
    let child;
    try {
      child = spawn(command, args, { stdio: ['ignore', 'pipe', 'ignore'], windowsHide: true });
    } catch (e) { resolve({ ok: false, out: '' }); return; }
    const timer = setTimeout(() => { try { child.kill(); } catch (e) { /* gone */ } }, ms);
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', (d) => { if (out.length < 4096) out += d; });
    child.on('error', () => { clearTimeout(timer); resolve({ ok: false, out: '' }); });
    child.on('close', (code) => { clearTimeout(timer); resolve({ ok: code === 0, out: out.trim() }); });
  });
}

// ---- which Python ------------------------------------------------------------------------------------------------------
// The same places as "Start Tally" and "Start Trial Plate" look in, and in the same order: what this program has been told
// of (its PATH), then where a Python from python.org or Homebrew lands, because a program started from the Dock is told of
// very little. AISSAY_START_PLACES puts other places in their stead, for a machine that tests this.
const ASK = 'import sys; print(sys.executable) if sys.version_info >= (3, 9) else sys.exit(1)';

function inFolder(folder, pattern, rest) {
  try {
    return fs.readdirSync(folder).filter((n) => pattern.test(n))
      .sort((a, b) => b.localeCompare(a, 'en', { numeric: true })).map((n) => path.join(folder, n, ...rest));
  } catch (e) { return []; }
}

function candidates() {
  const own = process.env.AISSAY_START_PLACES;
  if (WINDOWS) {
    const e = process.env;
    const there = own !== undefined ? own.split(';') : [
      ...inFolder(path.join(e.LOCALAPPDATA || '', 'Programs', 'Python'), /^Python3/i, ['python.exe']),
      ...inFolder(e.ProgramFiles || 'C:\\Program Files', /^Python3/i, ['python.exe']),
      ...inFolder('C:\\', /^Python3/i, ['python.exe'])];
    return [['py', '-3'], ['python'], ['python3'], ...there.filter((p) => p && fs.existsSync(p)).map((p) => [p])];
  }
  const on = [];
  for (const name of ['python3', 'python']) {
    for (const d of (process.env.PATH || '').split(':')) if (d) on.push(path.join(d, name));
  }
  const usual = own !== undefined ? own.split(' ') : ['/usr/local/bin/python3', '/opt/homebrew/bin/python3',
    ...inFolder('/Library/Frameworks/Python.framework/Versions', /^3\.\d+$/, ['bin', 'python3']),
    path.join(os.homedir(), '.local', 'bin', 'python3'), '/usr/bin/python3'];
  return [...new Set([...on, ...usual])].filter((p) => { try { fs.accessSync(p, fs.constants.X_OK); return fs.statSync(p).isFile(); } catch (e) { return false; } }).map((p) => [p]);
}

let python = null;                       // the one that was found, by its whole path; looked for again if it goes away

async function findPython() {
  if (python && fs.existsSync(python)) return python;
  python = null;
  let tools = null;
  for (const [command, ...args] of candidates()) {
    // On a Mac /usr/bin/python3 is a stand-in until Apple's developer tools are installed, and running it only brings up an
    // offer to install them. So the tools are asked about first, and the stand-in is never run.
    if (process.platform === 'darwin' && /^\/usr\/bin\/python/.test(command)) {
      if (tools === null) tools = (await small('/usr/bin/xcode-select', ['-p'], 5000)).ok;
      if (!tools) continue;
    }
    const r = await small(command, [...args, '-c', ASK], 20000);
    const at = r.ok ? r.out.split('\n').pop().trim() : '';
    if (at && fs.existsSync(at)) { python = at; return at; }
  }
  return null;
}

// ---- one call, one run of the tool ---------------------------------------------------------------------------------------
const running = new Map();               // the id of a call → what stops it

function run(id, tool, args) {
  return new Promise((resolve) => {
    const stop = { child: null, asked: false };
    running.set(id, stop);
    const settle = (answer) => { if (running.get(id) === stop) running.delete(id); resolve(answer); };
    findPython().then((py) => {
      if (stop.asked) { settle(null); return; }
      if (!py) { settle({ text: TABLE.not_ready, isError: true }); return; }
      let out = '';
      let err = '';
      let child;
      try {
        child = spawn(py, [WORKER, '--call'], { cwd: HERE, stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true, env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
      } catch (e) { python = null; settle({ text: TABLE.failed, isError: true }); return; }
      stop.child = child;
      const timer = setTimeout(() => {
        log('no answer in ' + (TIMEOUT_MS / 1000) + ' s; stopped');
        try { child.kill(); } catch (e) { /* gone */ }
        settle({ text: TABLE.too_long, isError: true });
      }, TIMEOUT_MS);
      child.stdout.setEncoding('utf8');
      child.stderr.setEncoding('utf8');
      child.stdout.on('data', (d) => { if (out.length < MAX_ANSWER) out += d; });
      child.stderr.on('data', (d) => { err = (err + d).slice(-2000); });
      child.on('error', () => { clearTimeout(timer); python = null; settle({ text: TABLE.failed, isError: true }); });
      child.on('close', (code) => {
        clearTimeout(timer);
        if (stop.asked) { settle(null); return; }
        let a = null;
        try { a = JSON.parse(out.trim().split('\n').pop()); } catch (e) { a = null; }
        if (a && a.ok === true && typeof a.text === 'string') { settle({ text: a.text, isError: a.is_error === true }); return; }
        // the last line of what it said goes to the app's own log, for whoever is asked to help; never to the chat
        log('ended with code ' + code + ': ' + (err.trim().split('\n').pop() || '(it said nothing)'));
        settle({ text: TABLE.failed, isError: true });
      });
      child.stdin.on('error', () => { /* it ended before it read the call; `close` says the rest */ });
      child.stdin.end(ascii(JSON.stringify({ tool: tool, arguments: args })));
    }, () => settle({ text: TABLE.failed, isError: true }));
  });
}

// A few at once: one of them may be waiting for an agent to say something while the person asks another thing.
let busy = 0;
const waiting = [];

async function callTool(id, name, args) {
  if (busy >= AT_ONCE) await new Promise((go) => waiting.push(go));
  busy += 1;
  try { return await run(id, name, args); } finally { busy -= 1; const next = waiting.shift(); if (next) next(); }
}

// ---- the protocol ----------------------------------------------------------------------------------------------------------
const isId = (v) => typeof v === 'string' || (typeof v === 'number' && Number.isFinite(v));
const result = (id, value) => ({ jsonrpc: '2.0', id: id, result: value });
const failure = (id, code, message) => ({ jsonrpc: '2.0', id: id, error: { code: code, message: message } });

async function answer(msg) {
  if (msg === null || typeof msg !== 'object' || Array.isArray(msg)) return failure(null, -32600, 'Invalid Request');
  if (typeof msg.method !== 'string') {
    if ('result' in msg || 'error' in msg) return null;
    return failure(isId(msg.id) ? msg.id : null, -32600, 'Invalid Request');
  }
  const p = msg.params !== null && typeof msg.params === 'object' && !Array.isArray(msg.params) ? msg.params : {};
  if (!('id' in msg)) {                                    // a notification: nothing is owed, whatever it says
    if (msg.method === 'notifications/cancelled' && running.has(p.requestId)) {
      const stop = running.get(p.requestId);
      stop.asked = true;
      try { if (stop.child) stop.child.kill(); } catch (e) { /* gone */ }
    }
    return null;
  }
  if (!isId(msg.id)) return failure(null, -32600, 'Invalid Request');
  const id = msg.id;
  switch (msg.method) {
    case 'initialize':
      return result(id, {
        protocolVersion: PROTOCOLS.includes(p.protocolVersion) ? p.protocolVersion : PROTOCOLS[0],
        capabilities: { tools: { listChanged: false }, prompts: { listChanged: false } },
        serverInfo: { name: TABLE.server.name, title: TABLE.server.title, version: VERSION },
        instructions: TABLE.instructions,
      });
    case 'ping':
      return result(id, {});
    case 'tools/list':
      return result(id, { tools: TOOLS });
    case 'prompts/list':
      return result(id, { prompts: TABLE.prompts.map((x) => ({ name: x.name, title: x.title, description: x.description })) });
    case 'prompts/get': {
      const x = TABLE.prompts.find((y) => y.name === p.name);
      if (!x) return failure(id, -32602, 'Unknown prompt: ' + String(p.name).slice(0, 80));
      return result(id, { description: x.description, messages: [{ role: 'user', content: { type: 'text', text: x.text } }] });
    }
    case 'tools/call': {
      if (typeof p.name !== 'string' || !NAMES.has(p.name)) return failure(id, -32602, 'Unknown tool: ' + String(p.name).slice(0, 80));
      const args = p.arguments === undefined || p.arguments === null ? {} : p.arguments;
      if (typeof args !== 'object' || Array.isArray(args)) return failure(id, -32602, 'The arguments of a tool call are an object.');
      const r = await callTool(id, p.name, args);
      return r === null ? null : result(id, { content: [{ type: 'text', text: r.text }], isError: r.isError });
    }
    default:
      return failure(id, -32601, 'Method not found: ' + msg.method.slice(0, 80));
  }
}

async function onLine(line) {
  let msg;
  try { msg = JSON.parse(line); } catch (e) { send(failure(null, -32700, 'Parse error')); return; }
  try {
    if (Array.isArray(msg)) {                               // a batch: the 2025-03-26 version of the protocol allows one
      if (msg.length === 0) { send(failure(null, -32600, 'Invalid Request')); return; }
      const replies = (await Promise.all(msg.map(answer))).filter((r) => r !== null);
      if (replies.length) send(replies);
      return;
    }
    const reply = await answer(msg);
    if (reply !== null) send(reply);
  } catch (e) {
    log('could not answer a message: ' + (e && e.message ? e.message : String(e)));
    send(failure(msg && isId(msg.id) ? msg.id : null, -32603, 'Internal error'));
  }
}

let buffer = '';
let pending = 0;
let ended = false;

function maybeExit() {
  if (ended && pending === 0) process.exit(0);
}

process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => {
  buffer += chunk;
  let at;
  while ((at = buffer.indexOf('\n')) >= 0) {
    const line = buffer.slice(0, at).trim();
    buffer = buffer.slice(at + 1);
    if (!line) continue;
    pending += 1;
    const done = () => { pending -= 1; maybeExit(); };
    onLine(line).then(done, done);
  }
  if (buffer.length > MAX_LINE) {                           // a message with no end: answered once, and begun again clean
    buffer = '';
    send(failure(null, -32700, 'Parse error'));
  }
});
process.stdin.on('end', () => {
  ended = true;
  maybeExit();
});
process.stdout.on('error', () => {                          // the app closed its end: nobody is left to answer
  for (const stop of running.values()) { try { if (stop.child) stop.child.kill(); } catch (e) { /* gone */ } }
  process.exit(0);
});
log('connector ' + VERSION + ' ready');
