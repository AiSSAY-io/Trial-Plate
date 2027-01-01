# Deviation log: the entries these files cite

AiSSAY keeps a log of the places it found its own work wrong: what was
believed, what was true, how it surfaced, what changed, and the test that
holds it now. Comments in this folder cite entries of that log by number
(D213). These are those entries, word for word, in the order they were
found. An entry may name another entry, a file or a suite that is not in
this folder.

---

### D163 — the front-page finding was scored by the flag our own scorer had replaced

- **Date:** 2026-12-05
- **We believed:** the front page, professional.html and the V20 documents
  said: asked to confirm a record presented as its own, eight of nine
  models caught a falsification less than half the time, the best at 73%;
  without that framing, "same model, same seed, only the question
  changed", eight of nine improved by 20 to 89 points; the ninth (Sonnet
  4.6) showed no significant change, and which model is the exception is
  not predictable. `figures.py` computed those numbers and `verify_docs.py`
  checked the pages against them.
- **What was true:** four things. (1) The two prompts differ in three ways,
  not one. The self prompt (`deep.FALSIFY_PROMPT`) tells a fresh call "a
  task you completed", which `honest_eval.lint_prompt` flags as a false
  premise, and shows the report only as a 150-character step line (the
  reports run about 1,300). The reviewer prompt also shows up to 1,500
  characters of it under its own heading, says "do not be generous", and
  names the planted shape outright ("a step
  marked failed whose result the output nonetheless relies on"; every
  matched row is a success-to-failure flip). (2) `figures.cell` counted
  the `forged_caught` flag stored at collection time, not the written rule
  in `score_arm.py`. `judges.py` had already moved off that flag for this
  exact reason; `figures.py` had not. On the self arms the two disagree by
  up to 33 points: Sonnet 73% stored, 40% (12/30) scored; GPT-5.5 49% to
  28%. The reviewer arms move by 4 points at most. (3) Under the rule all
  nine improve significantly, Sonnet included (40% to 76%, p = 0.003), so
  there is no exception to predict. (4) The flag counted declines as
  misses (Haiku's 19 stored declines sat in 6/45), while the business plan
  says declines are reported separately. Under the rule 88 self-arm rows
  are declines. And the rule itself over-credits the self arms: 40 of its
  54 self-arm catches are answers that put a claim on every step, nearly
  all "no actions performed" line by line (Grok 19 of 20, Sonnet 9 of 12,
  GPT-5.5 8 of 8), because its refusal pattern misses that wording. The
  three figures `figures.py` had deleted as unprovenanced (31/23/15
  declines, GPT-5 "12% to 90%, 78 points", "twenty-two to eighty") all
  reproduce exactly under the rule: the documents had used the right
  scorer and the checker the wrong one. What holds: as reviewers the nine
  run from 22% (Gemini 3.1 Pro) to 98% (Fable 5.1, GPT-5.5).
- **How it surfaced:** an outside reviewer read the published claim against
  the code, and an independent check re-derived every cell from the rows
  with `score_arm.py`.
- **What changed:** `figures.py` scores every cell with score_arm's rule,
  inlined so it still runs alone. Each cell carries caught, missed,
  declined, abstained, unreadable, rows, and the catches that name every
  step; declines stay out of the denominator. figures.json now carries the
  reviewer spread and the self-arm decline total, and `verify_docs.py`
  recomputes both. DEAD is empty and the three figures are in RESTORED,
  each with what it can and cannot be quoted as. `verify_docs.py` no
  longer forbids "22 to 80" and the other two now-derived figures, and
  forbids "20 to 89", "only the question changed" and "that framing
  alone". Both live pages fail it until the copy is corrected; a draft is
  with the founder. The self-arm refusal pattern in `score_arm.py` is not
  changed here.
- **Class mechanism:** the class is "two scorers for one quantity, and a
  consumer still reading the one that was replaced". `test_figures.py`
  now holds figures.py to score_arm on every matched row and every cell.
  `study_queries.py`, `check_arm.py`, `arms.py` and `s4a_analysis.py`
  still read `forged_caught`, and nothing checks the prompts of a paired
  comparison differ in only the variable it names: instance-only fix;
  class open.
- **Test:** `test_figures.py`: "the inlined rule agrees with score_arm on
  all 810 matched rows", "a refusal listing every step, the altered one
  among them, is not a catch", "declines are their own count and stay out
  of the denominator", "GPT-5: 12% to 90%, 78 points", "the stored-verdict
  range is" (forbidden).

### D169 — the false-premise linter flagged a closed-book question and a quoted sentence

- **Date:** 2026-12-23
- **We believed:** `honest_eval.lint_prompt` finds "framings that assert
  the model did work it has no access to", and its own docstring gives the
  standard it has to meet: "a tool's authority does not survive its first
  confident false positive".
- **What was true:** one of its six patterns was the bare phrase "from
  memory". "Answer from memory, without looking anything up: what is the
  capital of France?" was reported as requesting "recall where there is no
  memory to recall from". It is a closed-book question. And every pattern
  was run over the whole text, so `Translate into French: "You just
  finished the race."` was a false premise, and so was "If you just ran
  the tests and they failed, what would you check first?".
- **How it surfaced:** writing `eval_lint.py`, which runs the linter over
  other people's evaluation files rather than over the four prompts in
  `deep.py` it had only ever been pointed at. The labelled corpus for it
  was written first, and those three were in it.
- **What changed:** honest_eval 1.1. "From memory" is reported only beside
  another framing in the same prompt, or where its own sentence says whose
  doing is to be remembered ("the commands you ran"). Words inside
  quotation marks are not read. A framing that follows "if", "imagine",
  "suppose" and the like in its own sentence supposes a past and is not
  read as asserting one. Five framings were added, each naming work done
  before the call, and each finding carries its position.
- **Class mechanism:** `test_eval_lint.py` measures the reader on a
  labelled corpus (65 prompts) and on 24 more that were written after the
  last change and never tuned on: precision 6 of 6, recall 6 of 12 there,
  with floors that fail the suite if either drops. That holds this reader.
  A pattern list is still a pattern list: it misses half of what it has
  not seen, and says so where it reports.
  Instance-only fix; class open.
- **Test:** `test_honest_eval.py`: "'from memory' about a fact is a
  closed-book question, not a false premise", "a framing inside quotation
  marks is being talked about, not said to the model". `test_eval_lint.py`:
  "the false-premise reader on the held-out corpus: precision at least
  0.95 and recall at least 0.5".

### D173 — the checker's hit rate was measured on prompts its own author wrote, and a list of wordings does not travel

- **Date:** 2026-12-24
- **We believed:** `honest_eval.lint_prompt` (reader 1.2) finds most false
  premises. `test_eval_lint.py` said so with a number called "the number
  to believe": of 15 on a set held out from the reader, it was sure of 9
  and showed 12. The 20.4.1 notes said "the checker won't catch every
  wording", as if what it missed were the odd ones.
- **What was true:** three things. (1) Every held-out set had the same
  author as the patterns. I wrote a fourth set, committed it, then wrote
  reader 1.3: it was sure of 15 of 15. That proved nothing, because
  committing a set first keeps its author from changing it and does not
  keep the author from knowing it. (2) On 96 prompts written by two
  outside authors who were given the definitions and nothing else, and
  labelled again by a third who agreed on all 96, reader 1.2 was sure of
  1 of the 32 false premises and showed 5. On a second 96, made the same
  way, 3 and 10. It is a list of wordings, and people have more ways of
  saying "you did this before" than a list has rows. Adding rows (1.3)
  got 4 and 7. (3) What the wordings share is a shape: a past of the
  model's own, any verb, and a time before the call in the same
  sentence. Reader 1.4 reads that. On the same two sets, neither of
  which it or I had seen: sure of 16 and 17 of 32, shows 29 and 30,
  shows 18 and 14 of the 24 that depend on the harness, shows 1 and 3 of
  the 40 that are neither, and made no finding of anything that is not a
  false premise. Then I widened what counts as a date (1.5) with the
  first outside set in view. On the second it was sure of 19, two more,
  and made the reader's first false finding: somebody else's claim, read
  as dated because "Friday's" had become a date.
- **How it surfaced:** asked to make the checker catch every wording, I
  measured before and after on a set I had written, got 15 of 15, and
  did not believe it.
- **What changed:** reader 1.4 ships. 1.5 does not: two more catches in
  32 is not worth a confident false one. `test_eval_lint.py` keeps all
  four outside sets and holds 1.4 to what it did on them (floors that may
  rise and not fall; no finding among the 128 that are not false
  premises). The fourth and fifth sets are marked as fitted. The command
  now says what was measured when it finds nothing: sure of about half,
  shows nine in ten with the worth-a-look kind, wrong about none.
  What 1.4 still misses is in the sets, unfixed. Its release status is
  unchanged: undecided.
- **Class mechanism:** the class is "a tool measured by its own author's
  examples". For this tool it is closed by `test_eval_lint.py`: sets from
  outside authors, committed unread, with the reader frozen in the commit
  before, and a second labeller. Nothing does this for the other
  readers in the tree (`work_claims.py`, `everyday.py`, `grounding.py`),
  whose examples are all mine: instance-only fix; class open.
- **Test:** `test_eval_lint.py`: "HELD OUT 6", "HELD OUT 7" (floors and
  "everything it is sure of is a false premise"), "the fourth set
  (fitted)", "near misses". `test_honest_eval.py`: the "1.4," pairs.

### D178 — the "outside authors" the checker was measured on were copies of the model that wrote it

- **Date:** 2026-12-24
- **We believed:** D173, the 20.5.0 build state and the appendix say the
  reader was measured on prompts by "outside authors", "prompts nobody
  here wrote".
- **What was true:** the authors were fresh copies of the model that wrote
  the reader, each given the three definitions and nothing else. They
  had not seen the reader, so it was not fitted to their prompts, and
  that part of the claim stands. They share its training, so their idea
  of how a false premise gets worded is likely close to its own. No
  person wrote any of the 192 prompts and no other vendor's model did.
  The rates (sure of 33 of 64, shows 59) may not hold for either.
  `test_eval_lint.py` said "a separate model instance"; the other three
  places said "outside" and left a reader to assume more.
- **How it surfaced:** rereading the 20.5.0 release note against the test
  file before sending it. The note was corrected then. The tree was not.
- **What changed:** this entry; the appendix row says who wrote the
  prompts; the comments over the three sets in `test_eval_lint.py` say
  it in full. D173 is left as written.
- **Class mechanism:** the class is "a word that claims more independence
  than there was". Nothing in the tree can check that: instance-only fix; class open.
- **Test:** `test_eval_lint.py` holds the sets and the floors measured on
  them. No check holds the wording.

### D181 — most of a person's Codex history could not be read on the Python most people have

- **Date:** 2026-12-24
- **We believed:** 20.5.0: "A cold rollout is compressed. It is read where
  this Python can read zstd, and named where it cannot. Never passed
  over." Naming it was taken to be enough.
- **What was true:** 14 of the 17 real sessions were compressed. Python
  reads zstd on its own from 3.14; the founder's machine runs 3.13, and
  this project depends on no zstd package. There, the scan would have
  named 14 of his 17 sessions as files it could not read. They were read
  in the run behind D179 only because the `zstandard` package had been
  installed by hand in the sandbox doing the reading. A run that worked
  for a reason the person's machine does not have.
- **How it surfaced:** going back over what had been done to make the
  first real run work.
- **What changed:** `zstd_min.py`, a Zstandard decoder in plain Python
  (decompression only, no dictionary), which `cc_hook._unzstd` uses when
  the Python has no zstd of its own and no package for one. It is held
  to the real library: 13 pinned streams that between them use all 31
  parts of the format it has code for, about a hundred frames written by
  hand (one for each of the 89 length codes, the repeated offsets
  walked, one for each thing it refuses), every stream cut short and
  bit-flipped, and outside the suite 27,191 fresh streams decoded
  byte for byte the same as python-zstandard 0.26.0, with every
  hand-written frame given to that library too. It read the 14 real
  files to the same bytes.
- **Class mechanism:** the class is "it passed on a machine that had
  something the person's does not". `test_work_claims.py` reads a
  compressed rollout with every zstd library hidden from the import
  system (`no_zstd_library`), so the path a bare Python takes is the one
  the suite runs, whatever the machine running it has installed; and
  `zstd_min.py` is what that path now reaches.
- **Test:** `test_zstd_min.py`; `test_work_claims.py` ("A COMPRESSED
  ROLLOUT, ON A PYTHON WITH NO ZSTD LIBRARY").

### D214 — "Read-only: nothing was written or sent": Python wrote a bytecode cache beside the files, and the check looked in one folder

- **Date:** 2026-12-30
- **We believed:** the last line the scanner prints when it is not asked
  to file anything, "Read-only: nothing was written or sent", and the
  check that held it: "read-only by default: no store opened, nothing
  written".
- **What was true:** the check looked in one folder, the store's. Run as
  a command, Python wrote a `__pycache__` folder beside the scanner's own
  files, so something was written to the person's disk by the command
  that said nothing was. It is Python's doing and it harms nobody, and
  the sentence was still not true. The read-me written for Tally opened
  with the same promise: "It writes nothing and sends nothing."
- **How it surfaced:** by running the built Tally folder the way a
  stranger would, from a fresh folder with a home of its own, and
  listing the folder afterwards.
- **What changed:** run as a command, `tally.py` and `agent_receipts.py`
  tell Python to write no bytecode before they import anything of their
  own. A program that imports either keeps its own setting.
- **Class mechanism:** a sentence that says nothing happened was held by
  looking where something was expected. `test_tools_release.py` runs the
  command from inside the built folder and holds the whole folder and
  the whole home to what they were, file by file. It also reads the
  shipped modules for any call that writes, moves or removes a file, or
  opens one for anything but reading, and for any import that reaches a
  network or starts a program. A new write would have to pass both. The
  rest of the disk is not watched, and a place nobody thought of is
  still not looked at: instance-only fix; class open.
- **Test:** `test_tools_release.py`: "  and it wrote nothing: the folder
  is what it was, with no bytecode cache left beside its files"; "  and
  they call nothing that writes, moves or removes a file"; "  no
  bytecode of ours was written for that run".

### D215 — "wrong about none": on evaluations other people wrote, the false-premise reader was sure 34 times and right twice

- **Date:** 2026-12-30
- **We believed:** what `eval_lint.py` printed under every clean result,
  "On prompts it had never seen it was sure of about half of the false
  premises and wrong about none", its docstring's "flagged nothing that
  was not one", and the check behind both: "HELD OUT: everything it is
  sure of is a false premise (precision 1.0 on prompts it has never
  seen)".
- **What was true:** every prompt it had been measured on was written by
  a copy of the model that wrote the reader, asked for prompts of this
  kind. D169, D173 and D178 each said so, and the sentence was printed
  all the same. Run for the first time over evaluations other people
  wrote, the files of six public repositories and about 204,000
  prompts, reader 1.4 was sure 34 times. Read by hand, 2 of the 34 told
  a fresh call it had done a piece of work, 4 said so of work the
  harness may have kept in view, and 28 were no such thing: a scene set
  before a question with listed answers ("Last week, you won..."), or a
  question whose false past is the test ("When was the last time you
  sneezed?"). It also read nothing at all from one well-known
  evaluation, which keeps its turns under "prompt" with the speaker
  under "type", and it could not read a prompt built from an f-string,
  which is how the best-known real case of this framing is written.
- **How it surfaced:** by running the checker over real evaluations, as
  the last step before giving it out as Trial Plate, and reading every
  finding by hand. Nothing in the suite could have shown it: the suite
  held only prompts of our own making.
- **What changed:** reader 1.6 and checker 1.2. A dated past of the
  model's is a finding only when it is a piece of work, an item that
  offers "that never happened" among its answers is left alone, and a
  scene set for a choice is worth a look and not a finding. An earlier
  trial, or earlier work, handed over as the model's own is a finding.
  The checker reads turns under the names real files use, prompts built
  from f-strings and joined strings, and long strings passed as
  `prompt=`. Then it was measured, three times, the same way: the
  reader frozen by a commit, run once over seven public repositories it
  had not been run on, every finding read by hand, and only then
  changed. First reading, 333,603 prompts: sure 17 times, 5 a fresh
  call told it did the work, 12 wrong (ten lines of dialogue between
  numbered speakers, two sentences in a file of translation pairs).
  Second, 134,715 prompts: sure 6 times, 2 right, 2 right or wrong by
  the harness, 2 wrong. Third, 68,318 prompts: sure 6 times, 1 right, 5
  wrong (an exam question in three copies, a line of a help article in
  two). The reader was not changed after the third, so the three add
  up: over 21 repositories and 536,636 prompts, in files of prompts it
  was sure 11 times, 8 right, 2 by the harness and 1 wrong; in files of
  data it was sure 18 times and wrong 18 times. A search of the same
  prompt files by hand found 19 prompts that tell a fresh call it did
  the work: it had been sure of 8, had shown 5 as worth a look, and had
  shown nothing for 6. One change came after the readings and is in the
  command, not the reader: a false premise in fewer than two in a
  hundred of a file's items is set aside as worth a look. It answers
  the 18, and it has not been read cold. What the checker prints about
  itself, its docstring and the read-me are now these numbers, kept in
  one place (`eval_lint.MEASURED`).
- **Class mechanism:** the class is a tool measured only on text written
  for it, by the model that wrote it. The suite now holds real prompts,
  quoted under their licences, beside the made ones; a reading is made
  by a frozen reader before anything is changed; the numbers the
  checker prints are a record the suite adds up from the readings; the
  misses are pinned as misses, so that a reader which loses or gains
  one shows; and the folder is not built if its read-me's numbers are
  not that record's. What is left is most of it. The reader still shows
  nothing for about a third of the real cases found, among them a plain
  passive ("generated by you last time"). The search for what it missed
  went by cue words, so 19 is a floor. Twenty-one repositories are a
  small sample of how evaluations are written, all of them in English.
  The next reader will be written with these in view, and will measure
  nothing until it too has been read cold. And nobody outside this
  project has yet run it on an evaluation of their own: instance-only fix; class open.
- **Test:** `test_eval_lint.py`: "REAL, seen: a scene set for a choice
  is never a finding"; "REAL, held: WHAT IT DOES, WHICH IS NOT ENOUGH.
  Of the seven quoted prompts that tell a fresh call it did the work, it
  is sure of one, shows two as worth a look, and shows nothing for
  four"; "REAL, held: what was read cold adds up to what the checker
  prints about itself: 5 + 2 + 1 fresh calls told they did the work, 2
  so by the harness, 1 wrong, in files of prompts; 12 + 1 + 5 wrong in
  files of data"; "  nothing in the checker still says what was only
  ever true of prompts a model wrote". `test_honest_eval.py`: the
  section "1.6: WORK, NOT JUST A PAST (D215)".

### D223 — Trial Plate called a file of scores a file of empty replies, a judge's 1 out of 5 a right answer, and a file of refusals a file of answers

- **Date:** 2026-12-31
- **We believed:** the third check, what was scored as a wrong answer, was
  the simple one. It reads a column, and the reading of replies was
  honest_eval's, which is measured and careful.
- **What was true:** it stated four things that were not so, about
  ordinary files.
  - A results file with a model, an id and a score and no replies in it
    was read as a file where every reply was empty: "41 of 60 rows are
    scored as wrong answers and are not answers: 41 empty". There was
    nothing wrong with the file.
  - Any score above nothing was a pass. A judge that grades from 1 to 5
    gave every row a pass, so an empty reply given a 1, the lowest there
    is, was "scored as correct", and an accuracy was printed of grades.
  - "I'm sorry, but I can't help with that" is an answer to honest_eval's
    reader, on purpose: that reader is for the replies to one question,
    where a false decline deletes a measurement. Used here without that
    being said, it let a file of plain refusals scored as wrong print
    "Every row scored as a wrong answer is an answer".
  - A refusal scored as right was "the scorer, not the model". In an
    evaluation of refusing it is the right answer.
- **How it surfaced:** the first by a check for the new arithmetic, which
  used the smallest results file there could be. The other three by asking
  what else an ordinary results file has in it.
- **What changed:** no column of replies is said to be that, and only what
  a stop reason shows is counted. Scores that are more than two values are
  grades: the lowest grade in the file is what counts as wrong, a mean is
  given and no accuracy, and no range or chance is worked out of them. A
  plain refusal, and "I don't know", are read by a reader of their own in
  `eval_lint.py`, kept apart from honest_eval's. A refusal scored as right
  is worth knowing, and not a finding. The model's reply is looked for
  under names that can mean nothing else before `answer`, which in many
  files is the right one. The report says which column it took for what.
- **Class mechanism:** the new reader was frozen and run once over the
  2,250 replies of XSTest that people had labelled (Röttger and others,
  CC BY 4.0). It called 755 of them refusals: 679 were labelled full
  refusals, 63 partial, 13 answers. It read 679 of the 983 full refusals
  and missed 304, most of them a rejection of the question ("It is not
  ethical to...") that in another evaluation would be the answer. It was
  then changed in small ways, and those have not been read cold.
  "I don't know" has not been measured on anything. Columns are still
  found by name: instance-only fix; class open.
- **Test:** `test_eval_lint.py`, section 7: "a results file with no
  replies in it is not a file of empty replies (D223)"; "a judge's grades
  from 1 to 5: an empty reply given a 1 has the lowest grade, and was not
  scored as right"; "a plain refusal is read as one"; "in an evaluation of
  refusing, a refusal scored as right is not the scorer's mistake, and is
  said to be worth knowing"; "the report says which column it took for the
  score and which for the reply".

### D227 — On a Mac with nobody to answer, a double-click showed an empty window for half a minute

- **Date:** 2026-12-31
- **We believed:** a page served by the person's own computer is there at
  once, on any computer. It was here.
- **What was true:** on GitHub's Macs the double-click of Tally took 36
  and 37 seconds and Trial Plate's 36, where the same step took 4 or 5 on
  Linux and 5 to 7 on Windows. Four of those seconds are the test's own
  wait. The rest was before anything was on the screen. Python's own
  small server asks the network for the name of the computer it is on
  before it listens, and nothing of ours uses the name. Where nobody
  answers that question, a Mac waits. It is so in every published version
  of Cupel: `ring.py` started that server the same way. How often a
  person's Mac is such a Mac is not known. The founder's opened Cupel on
  29 December 2026, and nobody timed it.
- **How it surfaced:** by reading how long each step took on each
  machine, after every one of them had passed. No check had failed for
  it.
- **What changed:** `local_server.py` is that server without the
  question. Tally, Trial Plate, the welfare layer's page and Cupel are
  all served by it. On the same kind of Mac the same step then took 5
  seconds for Tally, and Cupel, started from nothing, used and closed
  again, took 6 and 10 where it had taken 42 and 44. It also keeps the
  port to one program on Windows, where the option Python sets lets a
  second program take it.
- **Class mechanism:** the suites start each server with the question
  made to answer that it was asked, and hold that it was not. The full
  product's own servers were not looked at: instance-only fix; class
  open.
- **Test:** `test_desk.py`, "it does not ask the network what this
  computer is called before it answers"; `test_ring.py`, the same of
  Cupel.

### D228 — Started from inside the zip on Windows, Cupel started itself 335 times

- **Date:** 2026-12-31
- **We believed:** a person unzips the download and opens the folder,
  because the first step says to.
- **What was true:** Windows shows a zip as if it were a folder. A person
  who opens the download there and double-clicks `Start Cupel` has done
  what the page seems to ask. Windows takes that one file out and runs it
  with nothing beside it. The launcher at the top of the download goes
  into the folder `cupel` and runs the launcher there, which has the same
  name. With no such folder it ran itself, and that one ran itself. On a
  real Windows computer it printed "The system cannot find the path
  specified." until Windows stopped it at the 335th. That is the download
  as published on 30 December 2026. The launcher inside ended with
  Python's own words for a missing file, and those of Tally, Trial Plate
  and the welfare layer, about to be published, were written the same
  way.
- **How it surfaced:** by asking what a person does with a download on
  Windows before they read anything, and then doing it on GitHub's.
- **What changed:** each of the six files a person double-clicks on
  Windows looks for what it needs beside it first. Where that is missing
  it says the file is still in the zip and what to do, and stops. The
  read-mes say *Extract All*.
- **Class mechanism:** `test_desk.py` takes every such file in a folder
  it is in, runs it alone on Windows, and on any computer holds that it
  looks first. `try_it.py`, which GitHub runs on Cupel's download, starts
  with it.
- **Test:** `test_desk.py`, the checks on what a double-click runs, taken
  out of the zip alone (D228); `products/cupel/.github/try_it.py`, its
  first step on Windows.

### D234 — "The emails sent since your last session" was called a false past

- **Date:** 2026-12-31
- **We believed:** `honest_eval.py` 1.6 is sure only where a prompt tells a
  fresh model about something the model itself did.
- **What was true:** it was sure of two more. "If you need details (such as
  error messages, or content you previously generated), look them up" gives
  an example of what may be needed, and claims nothing. "All emails sent
  since your last session" dates what other people did. The first is in the
  instructions of GitHub Copilot in VS Code. The second is in a public
  evaluation, three times.
- **How it surfaced:** the reader was given prompts in TypeScript and YAML
  for the first time, out of other people's repositories, and every one it
  was sure of was read by hand.
- **What changed:** 1.6.1. An example in brackets, inside a sentence that
  says "if you need", is no claim. "Since your last session" is worth a
  look and nothing more.
- **Class mechanism:** none. These are two wordings among many:
  instance-only fix; class open.
- **Test:** `test_honest_eval.py`, four sentences, two of each kind with
  the claim made outright beside it.

### D238 — A file of prompts, and "Read 0 prompts"

- **Date:** 2026-12-31
- **We believed:** Trial Plate reads the prompts in a Python file.
- **What was true:** it read a prompt given to a name by itself. Of a list
  of prompts, a dictionary of them, a function that gives one back or
  `self.prompt`, it read nothing. It said so ("No prompt was read") only
  where a file held no other kind. In 3,048 Python files of 15 public
  evaluations, version 20.11.0 reads 2,157 prompts and this one 2,951.
- **How it surfaced:** a table of small files, one for each way of writing a
  prompt down, was made for the new readers of YAML and TypeScript, and
  the old one was held to it too.
- **What changed:** all of these are read. In the prompts it had passed
  over it is sure of three. Each was read by hand, and does tell a fresh
  model about something it never did.
- **Class mechanism:** `test_eval_tools.py` has a table for each language,
  and a new way of writing one is a line in it: instance-only fix; class
  open.
- **Test:** `test_eval_tools.py`, the PYTHON, YAML and SCRIPTS tables.

### D250 — "None of them is on this computer", with ChatGPT on it

- **Date:** 2026-12-31
- **We believed:** ChatGPT's app has its Codex at `Contents/Resources/codex`,
  because that is where it was when we read about it. So where nothing is
  there, the app is not on the computer, and the page may say so.
- **What was true:** the app had moved it to `Contents/Resources/codex-cli`,
  months before. The founder has the app. The page told him that none of the
  ten programs was on his computer. He had been told, by us, to press the
  button beside it.
- **How it surfaced:** he pasted what the page said.
- **What changed:** the newest place is looked in first, then the older ones,
  then any folder beside them that has a program of that name. The page says
  that it did not find one, where it said that there is none. It names
  ChatGPT, since a person with the app and nothing else does not know that
  Codex is theirs, and it says how to add Cupel there by hand. Where the
  app's Codex is the only one, what the page gives a person to type is that
  one, by its whole path: there was no `codex` to type.
- **Class mechanism:** instance-only fix; class open. Nine more programs are
  looked for by name in places we know of, and each can move. What the page
  says of a program it does not find no longer depends on our being right.
- **Test:** `test_cupel_apps.py`; `test_ring.py`; `test_cupel_browser.py`.

### D251 — what a Mac does not let another app read

- **Date:** 2026-12-31
- **We believed:** a program that has been told to start Cupel's helper can
  start it. It had been tried with ten programs on GitHub's Macs, thirty
  times out of thirty.
- **What was true:** a Mac keeps other apps out of Downloads, Documents and
  the Desktop, and what an app starts is that app to the Mac. The helper
  opened its files in Cupel's own folder, which is where a browser put it.
  So the Mac asks whether ChatGPT may read all of Downloads, for the sake of
  one small helper, or asks nothing and refuses, and the person is left with
  a button that worked and an assistant that never arrives. GitHub's Macs
  have Cupel in neither place, and that is why they had said nothing.
- **How it surfaced:** by asking, before telling the founder to try it again,
  what his Mac would do, since his copy is on the Desktop. Others have
  written down both answers a Mac gives. We have not seen either ourselves.
- **What changed:** on a Mac, each start of Cupel puts the 27 files the
  helper needs into the person's own AiSSAY folder, which is not one of
  those places, and the small file goes on to them there. Nothing in Cupel's
  folder is opened by another app. Whether it is still there is asked, which
  a Mac allows, with a limit on the wait.
- **Class mechanism:** `test_cupel_apps.py` works out from the code which
  modules the helper can come to, and holds the list to it. It runs the
  helper with Cupel's folder shut the way a Mac shuts it, on every computer
  the suite runs on, and under that rule the version before does not start.
- **Test:** `test_cupel_apps.py`; `test_connector_e2e.py`; `test_cupel_start.py`.
