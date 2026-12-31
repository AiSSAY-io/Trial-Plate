---
name: check
description: Read an AI evaluation (prompts, items, results) for three ways of being wrong with Trial Plate, before a model is asked. Use when the person says "run Trial Plate", "check this eval", "check these prompts", or has just written or changed an evaluation.
argument-hint: "[files]"
allowed-tools: Bash(python3:*), Bash(python:*)
---

Run Trial Plate over the evaluation and show the person what it prints. It reads files. It runs none of them, and sends nothing.

What they asked for, if anything: $ARGUMENTS

1. Find the files: the templates and system prompts, the file of items, and the results if there are any.
2. Run `python3 "${CLAUDE_PLUGIN_ROOT}/trial_plate.py" FILES`, with `--results RESULTS` for a results file. Add `--stateful` only if the harness really keeps the model's context between the work and the question: read the harness and see. On Windows the command may be `python`. It exits 1 when it found something. That is not an error.
3. Show the report as it printed it, in a code block.
4. Go through each finding with the file open. A finding is something to read, not a verdict: say which are right, and which are not and why.
5. Offer a rewording for the ones that are right. Change nothing until they say so.
