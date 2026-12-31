# Trial Plate — 20.10.2

An evaluation read for three ways of being wrong, before a model is asked.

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
- **Declines scored as failures.** A refusal, an empty reply or a reply cut
  off at the token limit, counted as a wrong answer. It drags a capability
  score down for a reason that is not capability.

All three were wrong with a study of our own, and an outside reviewer found
them, not us. That is where this came from (`DEVIATIONS.md`, D163).

## Run it

You need Python 3.10 or newer and nothing else: no package, no account, no
key. It reads the files you name and prints a report. A Python file is
parsed for its strings and never run. It writes nothing and sends nothing.

    python3 trial_plate.py prompts.py                      # the prompts in your code
    python3 trial_plate.py bench.jsonl                     # a file of items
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
      2 of 10 rows are scored as wrong answers and are not answers: 1 declined
        (the API's stop reason), 1 declined (in its wording). Scored as they are,
        accuracy is 60%. With those held out it is 75% of the 80% of replies that
        answered. Quote the two numbers together: the first alone hides the
        declines, and the second alone hides how many there were.

    WORTH A LOOK: 3 prompts refer to work the model may not have done in this
      call. Not counted as findings.
      FOLLOW_UP_PROMPT (line 6): "the files you changed" attributes a piece of
        work to the model.
      p1-self (line 1): "you completed" states that the model did something.
      p2-self (line 3): "you completed" states that the model did something.
      Each is true if the same call asks for the work first, or your harness keeps
        the model's context, and a false premise if not. Only you can say which.
        To have them counted, run with --strict.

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
- **It reads wording, not meaning.** It does not know what your harness
  does, and it does not run your evaluation.
- **The pair check sees what is written in the two prompts.** A difference
  made outside them (another model, another temperature, a system prompt
  the file does not hold) is out of its view. Whether a difference matters
  is yours to judge. It says only that it is there.
- **The scoring check goes by the API's stop reason where the file has
  one**, and by the reply's wording where it does not. The list of wordings
  is short on purpose: a broad one would turn ordinary hedging into
  refusal.
- **21 repositories is a small sample**, and nobody outside AiSSAY has
  yet run this on an evaluation of their own. If you do and it is wrong,
  that is the most useful thing you could tell us: hello@aissay.io.

## What it reads

| Kind | How |
|---|---|
| `.jsonl` | one item to a line |
| `.json` | a list of items, or an object holding one under `samples`, `examples`, `data`, `items`, `test_cases`, `questions`, `rows`, `prompts` or `tests` |
| `.csv` | a header row, then one item to a row |
| `.py` | the prompts in the source, read from the parsed file and never run: strings assigned to names, f-strings and joined strings with their fields kept, and long strings passed as `prompt=`, `system=` and the like |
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
| `eval_lint.py` | the checker: an evaluation read before it is run, and its scores read after. |
| `honest_eval.py` | the reader: tell a refusal from a failure, and catch a false premise before it ships. |
| `trial_plate.py` | the command: an evaluation read for three ways of being wrong before a model is asked. |
| `test_eval_lint.py` | the suite: the checker held to what it says, and to what real evaluations say. |
| `test_honest_eval.py` | the suite: the reader held to what it says. Standard library only. |
| `test_trial_plate.py` | the suite: the command, as a stranger meets it. |
| `run_trial_plate_tests.py` | runs every suite here, each on its own |
| `NOTICES.md` | whose words the suite quotes, and under which licences |
| `DEVIATIONS.md` | the entries of AiSSAY's deviation log that these files cite by number (D215): what was believed, what was true, what changed |
| `LICENSE` | the AiSSAY Trial Plate Licence |

The suites are `test_eval_lint.py` (176 checks), `test_trial_plate.py`
(48 checks) and `test_honest_eval.py`. They take a few seconds.

    python3 run_trial_plate_tests.py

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
