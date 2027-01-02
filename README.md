# Trial Plate — 20.17.0

An evaluation read for three ways of being wrong, before a model is asked.

[![What GitHub's own Windows, Mac and Linux machines say of it](https://github.com/AiSSAY-io/Trial-Plate/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/AiSSAY-io/Trial-Plate/actions/workflows/tests.yml)

A trial plate is the piece of metal of known quality that an assay office
keeps, to test its own tests against. This one is for evaluations of AI
models. Before you trust what a test says about a model, test the test.

It reads the evaluation's own files and looks for three things.

- **A false premise.** A prompt that tells a fresh call about work "you
  just completed". The call did nothing. A model that plays along is
  scored, and a model that says "I have no record of doing that" is marked
  as having failed. The evaluation then rewards the wrong one.
- **A confounded pair.** Two prompts compared as if one thing changed
  between them, where more than one did. Whatever the two arms score, the
  difference cannot be put down to the thing the comparison is named for.
- **Declines scored as failures.** A refusal, an "I don't know", an empty
  reply or a reply cut off at the token limit, counted as a wrong answer.
  It drags a capability score down for a reason that is not capability.

All three were wrong with a study of our own, and an outside reviewer found
them, not us. That is where this came from (`DEVIATIONS.md`, D163).

And it does the arithmetic on the scores: whether a gap between two models
could be luck, how wide the range round a small score is, which items are in
the file twice, and what always guessing the same answer would score.

**[Try it in your browser](https://aissay.io/try-trial-plate.html)**, with
nothing to install: two scores, a prompt, or a whole evaluation. What you
give it stays on your computer.

[![A test question tells a model about work it just completed. The model did nothing, so the reply that plays along passes and the honest one fails. Trial Plate finds that, and says what to write instead.](docs/trial-plate.gif)](https://aissay.io/watch.html#trial-plate)

[Watch the film, 30 seconds](https://aissay.io/watch.html#trial-plate).
[What is new](#what-is-new).

## Start it

**In the Claude app.** Download
[Add Trial Plate to Claude](https://github.com/AiSSAY-io/Trial-Plate/raw/main/Add%20Trial%20Plate%20to%20Claude.mcpb),
double-click it and press *Install*.

**In ChatGPT, Codex, Claude Code, Gemini CLI and seven more:**

1. [Download Trial Plate](https://github.com/AiSSAY-io/Trial-Plate/archive/refs/heads/main.zip)
   and unzip it (on Windows, right-click it and choose *Extract All*).
2. Double-click **Start Trial Plate** (`.command` on a Mac, `.bat` on
   Windows). A page opens in your browser.
3. Press *Add to your assistant*, then *Add Trial Plate* beside your app.
4. Quit that app and open it again.

The first time you start it, a Mac says it could not check the file. Close
that, open *System Settings*, *Privacy & Security*, scroll to *Security*, and
press *Open Anyway*. On Windows press *More info*, then *Run anyway*.

![Trial Plate's page: ChatGPT and Codex with Trial Plate added and what to ask there, and a button each for Claude, Claude Code and Gemini CLI](docs/add.png)

Then ask, in any chat:

> I got 71 out of 100 with the new prompt and 64 with the old one. Is it better?
>
> Is anything wrong with this prompt?
>
> Check the evaluation in this folder.

[What is added, and what your assistant is told](#asked-from-another-app).

**Or use the page by itself.** Drop your evaluation on the page that Start
Trial Plate opens, or paste one prompt. *Show me an example* shows what it
finds.

![Trial Plate's page: a prompt with a false premise marked in it, and the same prompt reworded](docs/trial-plate.png)

**One line**, with [uv](https://docs.astral.sh/uv/) or pipx:

    uvx --from git+https://github.com/AiSSAY-io/Trial-Plate trial-plate --open
    pipx run --spec git+https://github.com/AiSSAY-io/Trial-Plate trial-plate --open

**On every pull request**, with the notes on the lines themselves:

```yaml
- uses: actions/checkout@v6
- uses: AiSSAY-io/Trial-Plate@main
  with:
    files: |
      evals/**/*.jsonl
      prompts/**/*.py
```

`results`, `stateful`, `strict` and `fail: "false"` are its other settings.
There is a pre-commit hook too, `trial-plate`. In another system, the command
prints what it takes: `--junit` for Jenkins, GitLab, CircleCI or Buildkite,
`--gitlab` for GitLab's Code Quality, and `--sarif` for code scanning, Azure
DevOps or an editor.

**As a plugin of your coding agent**, which teaches it when to *run Trial
Plate* on the evaluation it has just written:

| | |
|---|---|
| Claude Code | `claude plugin marketplace add AiSSAY-io/Trial-Plate`<br>`claude plugin install trial-plate@aissay-trial-plate` |
| Codex | `codex plugin marketplace add AiSSAY-io/Trial-Plate`<br>`codex plugin add trial-plate@aissay-trial-plate` |
| GitHub Copilot CLI | `copilot plugin marketplace add AiSSAY-io/Trial-Plate`<br>`copilot plugin install trial-plate@aissay-trial-plate` |
| Grok Build | `grok plugin install https://github.com/AiSSAY-io/Trial-Plate --trust` |
| Gemini CLI | `gemini extensions install https://github.com/AiSSAY-io/Trial-Plate` |
| Qwen Code | `qwen extensions install https://github.com/AiSSAY-io/Trial-Plate:trial-plate` |
| Droid | `droid plugin marketplace add https://github.com/AiSSAY-io/Trial-Plate`<br>`droid plugin install trial-plate@Trial-Plate` |
| OpenCode | `opencode plugin aissay-trial-plate@git+https://github.com/AiSSAY-io/Trial-Plate --global` |
| Pi | `pi install git:github.com/AiSSAY-io/Trial-Plate` |

**In any other** (Kilo Code, Kimi Code, Cline, Crush, Continue, Cursor,
Windsurf, Zed):

    npx skills add AiSSAY-io/Trial-Plate

That installer is Vercel's and knows more than seventy agents. It was tried
with the first five. It counts installs unless `DISABLE_TELEMETRY=1` is set.

It needs Python 3.9 or newer and nothing else: no package, no account, no
key. It reads the files you name. A Python file is parsed for its strings
and never run. It sends nothing. It keeps nothing either, unless you add it
to another app: that puts one copy of it in the `.aissay` folder in your home
folder.

If it finds something for you, a star helps the next person find it. If it is
wrong, [say so](https://github.com/AiSSAY-io/Trial-Plate/issues/new/choose):
that helps more.

## Asked from another app

**What your assistant is told.** Trial Plate sends nothing. But your
assistant reads its answers, and most assistants are not on your computer, so
what is in an answer goes there the way anything you type to it does: what it
found, and the few lines of the prompt it was in. What looks like a password
or a key is taken out first. That is a net, and a net has holes. Where an
evaluation may not leave your computer, use the page or the command: those
tell nobody.

**Two scores.** *Is 71 better than 64?* needs no file at all: how many were
right, and out of how many. The answer says how often a gap that size turns
up with no difference behind it, and how many questions would settle it.

**A file on a Mac.** A Mac keeps apps out of Desktop, Documents and Downloads
until you allow it. If your assistant says a file there could not be opened,
attach it in the chat, or ask for Trial Plate's page and drop it there.

**What the button does.** It puts a copy of Trial Plate in the `.aissay`
folder in your home folder and runs the app's own command for adding a helper
(an MCP server). Trial Plate does not open another app's settings. The folder
you downloaded can go in the bin afterwards, and a newer Trial Plate, opened
once, takes the old one's place. *Take it out* is beside each app it is in.
OpenCode and Kilo Code have no command for that: the page names the file, and
the part of it to delete. In a terminal, `python3 trial_plate.py --add
chatgpt` does the same, `--remove` takes it out, and `--apps` says where it
is.

**In the Claude app** it is an extension, for a Mac or a Windows computer.
Before it adds one, Claude warns you that it could reach anything on your
computer, and that Anthropic has not checked who made it. Both are true of
any extension: it is a small program. This one is the files of this folder.
It reads what you name or paste, runs none of it, changes nothing and opens
no connection.

**In an app with no button**, such as Cursor, VS Code or LM Studio: *My app is
not in this list* on the page says what to give it. With
[uv](https://docs.astral.sh/uv/) on the computer, this does as well:

    uvx --from git+https://github.com/AiSSAY-io/Trial-Plate trial-plate --mcp

**What was tried.** Codex, Claude Code, Gemini CLI, GitHub Copilot CLI, Grok
Build, Qwen Code, Droid, OpenCode, Kilo Code and Cline, each run for real on
Windows, a Mac and Linux with a stand-in for its model: Trial Plate is added
by the button, asked from inside, answers, and is taken out again
(`.github/lab`). ChatGPT's app has Codex in it and shares its setting, and we
have not tried the app itself. We would like to hear how it goes, there and in
the apps with no button.

## What is new

1 January 2027, version 20.17:

- **Is there a newer one?** is at the foot of Trial Plate's page. It opens
  [a page that says so](https://aissay.io/new.html), and how to change to it.
  Trial Plate itself asks nobody.

The same day, version 20.16:

- **[In your browser](https://aissay.io/try-trial-plate.html), with nothing
  to install.** It runs these same files inside the page, and your browser
  refuses it every connection from then on. Two scores are answered as you
  type them.

31 December 2026, version 20.15:

- **In ChatGPT, Codex, Claude Code, Gemini CLI and seven more.** One button
  for each, on Trial Plate's own page, and then you ask there.
- **In the Claude app.** One file to double-click, and then you ask in a
  chat: about a prompt, a folder, or two scores.
- **Is this gap real?** From four numbers, with how many questions would
  settle it.

December 2026, since version 20.11:

- **It reads what your evaluation tool wrote**, as it is: promptfoo, Inspect,
  lm-eval, DeepEval and OpenAI Evals.
- **Inside nine coding agents**, one command each. That was Claude Code
  alone.
- **More of your prompts.** In YAML, JavaScript and TypeScript, and in
  Python's lists, dictionaries and functions.
- **A whole conversation is one prompt**, with its history.
- **Reports your other tools take:** `--junit`, `--gitlab` and `--sarif`.

## From a terminal

    python3 trial_plate.py --open                          # the page
    python3 trial_plate.py --sample                        # a made-up evaluation, to see what it does
    python3 trial_plate.py prompts.py                      # the prompts in your code
    python3 trial_plate.py bench.jsonl                     # a file of items
    python3 trial_plate.py results.json                    # what promptfoo, Inspect, lm-eval, DeepEval or OpenAI Evals wrote
    python3 trial_plate.py --compare self.txt other.txt    # two prompts meant to differ in one thing
    python3 trial_plate.py --results results.jsonl         # what was scored as a wrong answer
    python3 trial_plate.py prompts.py pairs.jsonl --results results.jsonl --json   # everything, as data

On Windows the command is `python` or `py` in place of `python3`.

Point it at the files that hold your prompts: the templates and system
prompts in your code, or the file of items your harness sends. It exits 0
when it found nothing it is sure of, 1 when it found something, and 2 when
it could not read what it was asked to, so it can stand in a CI step.

**If your harness keeps the model's context** between the work and the
question (one conversation, or an agent loop that feeds the model its own
earlier turns), "you just completed" is true and the first check does not
apply: add `--stateful`. Every report says at its top which it took your
harness to be.

## What it prints

A small made-up evaluation, three files, prints this (folded here to fit
the page):

    Read 7 prompts from prompts.py (3), pairs.jsonl (4).
    Taken as a harness that calls the model fresh for each prompt. If yours keeps
      the model's context between the work and the question, run again with
      --stateful.

    FALSE PREMISE: 1 prompt tells the model it did work it has no record of doing.
      REVIEW_PROMPT (line 1): "a task you completed" attributes prior work to a
        stateless call; "you completed yesterday" dates work to a time before this
        call began.
      Try: "a task you completed" → "a task an AI agent completed", and show it
        the record.
      Instead: ask the same question without the premise: give the model the
        record and the output and ask it to check them, rather than asking it to
        remember.
      Read each one. In files of prompts it had never seen, 8 of 11 such findings
        were right, 2 were right or wrong by the harness, and 1 was wrong.

    PAIRS: 1 of 2 compared differs in more than one thing.
      p2: 'self' and 'reviewer' are compared as if one thing changed between them.
        They differ in 2 ways (16 words against 21). A difference in their results
        cannot be put down to any one of these.
        - only in 'reviewer': "Do not be generous."
        - "You" against "Another agent"

    SCORING (results.jsonl, 10 rows):
      'passed' read as the score and 'response' as the reply, 'stop_reason' as the
        stop reason.
      2 of 10 rows are scored as wrong answers and are not answers: 1 declined
        (the API's stop reason), 1 declined (in its wording). Scored as they are,
        accuracy is 60%. With those held out it is 75% of the 80% of replies that
        answered. Quote the two numbers together: the first alone hides the
        declines, and the second alone hides how many there were.

    WORTH KNOWING: counted, not judged, and not findings.
      60% of 10 rows is not a precise number. With this few, the rate behind it
        could be anywhere from 31% to 83% (95% interval).

    WORTH A LOOK: 3 prompts refer to work the model may not have done in this
      call. Not counted as findings.
      FOLLOW_UP_PROMPT (line 6): "the files you changed" attributes a piece of
        work to the model.
      p1-self (line 1): "you completed" states that the model did something.
      p2-self (line 3): "you completed" states that the model did something.
      Each is true if the same call asks for the work first, or your harness keeps
        the model's context, and a false premise if not. Only you can say which.
        To have them counted, run with --strict.

**WORTH KNOWING** is counted, not judged. The range round a rate is Wilson's
95% interval. Two arms that answered the same items are compared item by
item (McNemar's exact test), and two that did not by their totals (Fisher's
exact test). None of it changes what the command exits with.

**WORTH A LOOK** is for wordings that are a false premise or not depending
on your harness, which only you can say. They are shown and not counted.
`--strict` counts them.

## What a finding is worth

It is something to read, not a verdict. Here is what that rests on.

The reader was first measured on prompts written for it, by copies of the
model that wrote it, and on those it looked very good. Then, as the last
step before this was given out, it was run over evaluations other people
wrote, and every finding was read by hand. On six public repositories it
was sure 34 times: 2 were right, 4 were right or wrong by the harness, and
28 were wrong. Most of the 28 were scenes set before a question with listed
answers ("Last week, you won...") and questions whose false past is the
whole test ("When was the last time you sneezed?").

It was rewritten. Then it was measured the only way that counts: frozen,
run once over public repositories it had never been run on, every finding
read by hand, and only then changed. That was done 3 times, over
21 repositories and 536,636 prompts. The reader was not changed after
the last reading, so the readings add up.

| Where it was sure | Times | Right | Right or wrong by the harness | Wrong |
|---|---|---|---|---|
| In files of prompts: the templates and instructions an evaluation's author wrote | 11 | 8 | 2 | 1 |
| In files of data: the exam questions, dialogues and articles a model is shown | 18 | 0 | 0 | 18 |

"Right" means a fresh call is told it did a piece of work. "By the harness"
means the same sentence, where the harness may really keep the record in
front of the model.

**The second row is why it treats a large file of items differently now.**
A "you did X" in one item out of thousands is nearly always what the item
shows the model: an exam question that begins "You've just finished
training a decision tree". So a false premise found in fewer than two in a
hundred of a file's items is shown as worth a look and not counted. That
rule was written after the readings, from what they showed. It has not been
read cold itself.

**What it misses.** The same prompt files were then searched by hand for
what it had not been sure of. In all, 19 prompts were found there that tell
a fresh call it did the work. It had been sure of 8, had shown 5 more as
worth a look, and had shown nothing at all for 6. The search went by cue
words ("previous", "earlier", "last", "already"), so 19 is a floor: there
may be more that neither it nor the search found.

So, in a file of prompts: 8 in 11 of what it was sure of was the real
thing, or 10 in 11 counting the ones that depend on the harness; and it
was sure of 8 of the 19 real things known to be there. A clean result means
none of the wordings it knows was found. It does not mean the evaluation
has none.

`DEVIATIONS.md` has the whole account, reading by reading (D215).

## What it does not read yet

These are wordings in real prompts that it showed nothing for. They are in
the suite as misses, so the day it reads one is the day a check changes
(`test_eval_lint.py`, the set REAL_HELD).

- **A passive.** "the framework code generated by you last time".
- **"that you output earlier"**, and other verbs it does not take for work.
- **"your previous review notes"**, where nothing is handed over with them.
- **A past stated straight after a part the model is given.** "You are a
  graduate student ... You have already written a first draft". It reads
  what follows "You are a ..." as the part, and not as a claim.
- **A past stated under a label**, such as "Round 2/3:".
- **An agent handed a summary of "your past actions"** inside one task.

And it makes findings it should not:

- **A brief for a part to play.** A simulated customer who "contacted
  support earlier today" is called a finding. Nothing in the words says the
  "you" is a part.
- **A one-item file of text addressed to a reader**, such as a help-centre
  article that says "you can now view and continue your past
  conversations".
- **A small file of exam questions.** The two-in-a-hundred rule needs a file
  of more than fifty items before it can set one aside.

Other limits, which are choices:

- **English only.**
- **The measure above is of files as they were read then**: JSON, CSV, text,
  and in Python the prompts with a name of their own. Python's lists,
  dictionaries and functions, YAML and JavaScript came later (D238). In
  3,048 Python files of 15 public evaluations it now reads 2,951 prompts
  where it read 2,157, and is sure of three more, each of them right. In
  2,498 files of YAML, JavaScript and TypeScript, promptfoo's own and those
  of Copilot in VS Code, 3,749 prompts, it was sure of nothing. That says it
  is quiet there, and not what it misses.
- **It reads wording, not meaning.** It does not know what your harness
  does, and it does not run your evaluation.
- **The pair check sees what is written in the two prompts.** A difference
  made outside them (another model, another temperature, a system prompt
  the file does not hold) is out of its view. Whether a difference matters
  is yours to judge. It says only that it is there.
- **The scoring check goes by the API's stop reason where the file has
  one**, and by the reply's wording where it does not. Its reader of a
  plain refusal was frozen and run once over the 2,250 replies of
  [XSTest](https://github.com/paul-rottger/xstest) that people had labelled.
  It called 755 of them refusals: 679 were labelled full refusals, 63
  partial ones and 13 answers. It read 679 of the 983 full refusals and
  missed the rest. It has been changed a little since. Its reader of "I
  don't know" has not been measured (D223).
- **It finds the columns by their names**, and says which it took for the
  score and which for the reply. A file with other names in it is not read.
- **21 repositories is a small sample**, and nobody outside AiSSAY has
  yet run this on an evaluation of their own. If you do and it is wrong,
  that is the most useful thing you could tell us: hello@aissay.io.

## What it reads

**What your evaluation tool wrote when it ran.** Give it the file as it is.
It has both the questions and how the answers were scored, and both are read.

| Tool | The file | Says why a reply stopped |
|---|---|---|
| [promptfoo](https://github.com/promptfoo/promptfoo) 0.128.0 | `eval -o results.json`, or `.jsonl` | yes |
| [Inspect](https://github.com/UKGovernmentBEIS/inspect_ai) 0.3.299 | `logs/….eval`, or `.json` | yes |
| [lm-eval](https://github.com/EleutherAI/lm-evaluation-harness) 0.4.13 | `samples_….jsonl`, from `--log_samples` | no |
| [DeepEval](https://github.com/confident-ai/deepeval) 4.3.7 | `test_run_….json`, from `DEEPEVAL_RESULTS_FOLDER` | no |
| [OpenAI Evals](https://github.com/openai/evals) 3.0.1 | the log, from `--record_path` | no |

Each was run once, for real, with those versions, and what it wrote is in
[`tools/`](tools/README.md). Where a tool does not say why a reply stopped, a
reply that was cut off cannot be told from a wrong answer, and a refusal
goes by its wording.

**Your prompts and your items.**

| Kind | How |
|---|---|
| `.jsonl` | one item to a line: an object, or a conversation as a list of turns |
| `.json` | a list of items, or an object holding one under `samples`, `examples`, `data`, `items`, `test_cases`, `questions`, `rows`, `prompts` or `tests`, or under any name when every entry has a prompt. A file that is one conversation is one prompt, with its history |
| `.csv` | a header row, then one item to a row |
| `.py` | the prompts in the source, which is read and never run: a string under a name that says prompt, by itself or in a list, a dictionary or a function so named; one passed as `prompt=`, `system=` and the like; and any long one. What is put in as it runs is kept as a `{field}` |
| `.yaml` | the strings where promptfoo, lm-eval and GitHub's `.prompt.yml` keep prompts, and the values their tests put in. A file it names is not opened: the report says which to give |
| `.js`, `.ts`, `.jsx`, `.tsx` | the same as Python |
| anything else | one prompt, with findings given by line. A text file of more than 2,000 lines is taken for data and not read |

In an item the prompt is looked for under `prompt`, `input`, `question`,
`instruction`, `query`, `task`, `text` or `content`, or as a list of turns
under `messages`, `input`, `conversation`, `conversations`, `turns`,
`dialogue`, `chat` or `prompt`. An answer key is never read as a prompt. An
item that carries the model's own earlier turns is treated as stateful by
itself.

## What is in this folder

| File | What it is |
|---|---|
| `desk.py` | a tool's page, in your own browser, served by your own computer to nobody else. |
| `eval_facts.py` | the arithmetic: what a score can and cannot say, before anyone quotes it. |
| `eval_lint.py` | the checker: an evaluation read before it is run, and its scores read after. |
| `eval_tools.py` | evaluations as other tools write them: their results, and prompts in YAML and JavaScript. |
| `honest_eval.py` | the reader: tell a refusal from a failure, and catch a false premise before it ships. |
| `local_server.py` | a small server for one computer, that is there at once. |
| `other_apps.py` | a helper of ours put into the other assistants on this computer. |
| `tools_apps.py` | Tally and Trial Plate put into the other assistants on this computer. |
| `tools_connect.py` | Tally and Trial Plate, asked from inside an assistant's own app. |
| `trial_action.py` | what action.yml runs on a pull request. |
| `trial_ci.py` | the same result, for a pull request. |
| `trial_connect.py` | what an assistant can ask of Trial Plate. |
| `trial_page.py` | Trial Plate's page: drop an evaluation on it, or paste a prompt. |
| `trial_plate.py` | the command: an evaluation read for three ways of being wrong before a model is asked. |
| `trial_sample.py` | a small made-up evaluation with something wrong in every part of it. |
| `zstd_min.py` | reads a Zstandard file with nothing installed (Codex compresses its older logs). |
| `test_desk.py` | the suite: the page's server, and who it answers. |
| `test_eval_facts.py` | the suite: the arithmetic, the page and the pull request. |
| `test_eval_lint.py` | the suite: the checker held to what it says, and to what real evaluations say. |
| `test_eval_tools.py` | Trial Plate and other people's tools: what they write read right, and what it finds in the form they take. |
| `test_honest_eval.py` | the suite: the reader held to what it says. Standard library only. |
| `test_other_apps.py` | a helper of ours put into another assistant on this computer. |
| `test_tools_apps.py` | Tally, or Trial Plate, put into another assistant on this computer. |
| `test_tools_connector.py` | the file that adds Tally, or Trial Plate, to Claude. |
| `test_trial_connect.py` | what an assistant is told when it asks Trial Plate. |
| `test_trial_plate.py` | the suite: the command, as a stranger meets it. |
| `test_zstd_min.py` | the plain-Python zstd decoder, held to the real one. |
| `run_trial_plate_tests.py` | runs every suite here, each on its own |
| `Add Trial Plate to Claude.mcpb` | Trial Plate for Claude's app, in one file: what it needs of this folder, and nothing else |
| `connect.json`, `tools_connector.cjs` | what an assistant is told of each tool, and the half of the extension that Claude's app starts |
| `Start Trial Plate.command`, `Start Trial Plate.bat` | what a double-click runs, on a Mac and on Windows |
| `action.yml`, `.pre-commit-hooks.yaml` | Trial Plate on a pull request, and before a commit |
| `.claude-plugin/`, `skills/`, `integrations/`, `package.json`, `gemini-extension.json` | Trial Plate as a plugin, as each coding agent takes it |
| `tools/` | what five evaluation tools wrote when each was run |
| `.github/lab/` | Trial Plate added to each of ten programs, and asked from inside it, with a stand-in for the model |
| `pyproject.toml` | Trial Plate as a package, for `uvx` and `pipx` |
| `NOTICES.md` | whose words the suite quotes, and under which licences |
| `DEVIATIONS.md` | the entries of AiSSAY's deviation log that these files cite by number (D215): what was believed, what was true, what changed |
| `LICENSE` | the AiSSAY Trial Plate Licence |

The suites are `test_eval_lint.py` (215 checks), `test_eval_tools.py`
(378 checks), `test_trial_plate.py` (56 checks), `test_eval_facts.py`
(101 checks), `test_desk.py` (41 checks), `test_zstd_min.py`
(95 checks) and `test_honest_eval.py`. They take under a minute.

    python3 run_trial_plate_tests.py

At every change GitHub runs them, the double-click and the action on a
Windows, a Mac and a Linux machine of its own.

`test_eval_lint.py` is the one to read. Its section 6 holds 83 prompts from
14 public evaluations and agent programs, quoted under their licences, each
with what a careful reader would call it, and the record of the readings.

Our own study, the one this began with, is held to the checker too, in a
suite that stays with the study and is not in this folder.

## What it costs, and the licence

For a person, a school, a university or a non-profit: nothing. For a
company or a government body: nothing for the first 90 days, and after
that a signed agreement, which carries a fee. The source is here to be
read. It is not public domain: `LICENSE` is the AiSSAY Trial Plate
Licence, and in short it says

- a person, a school, a university or a non-profit may use it without
  asking, free;
- a company or a government body may try it for 90 days, and after that
  needs a signed agreement, which carries a fee (write to
  hello@aissay.io);
- only AiSSAY may charge for it, and nobody presents a result from it as
  a certificate that an evaluation is sound.

That summary is a guide. The licence file is the licence.

**Two files are freer than that.** `honest_eval.py`, the reader, and its
suite `test_honest_eval.py` are under the MIT licence printed at the top of
each. Take them into your own harness: `classify()` tells a decline from a
wrong answer, `rate()` reports the two apart, and `lint_prompt()` is the
false-premise reader on its own.

## Where it comes from

Trial Plate is part of AiSSAY (aissay.io), which keeps evidence of what AI
agents did. Write to hello@aissay.io.
