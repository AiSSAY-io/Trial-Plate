# What five evaluation tools write

Each of these tools was installed and run once, on 31 December 2026, with a
stand-in for the model on the same computer, so no key was used and nothing
was sent. The files here are what it wrote, as it wrote it. `eval_tools.py`
reads them, and `test_eval_tools.py` holds what it reads.

The questions are the same in all of them. The stand-in answers in each way
that matters to a score: right, wrong, a refusal, nothing at all, cut off at
the token limit, and stopped by a filter.

| | How it was run |
|---|---|
| `promptfoo/` | `promptfoo eval -c promptfooconfig.yaml -o results.json` |
| `inspect/` | `inspect eval questions.py --model openai/stand-in --log-dir logs` |
| `lm-eval/` | `lm_eval run --model local-chat-completions --tasks questions --apply_chat_template --log_samples --output_path out` |
| `deepeval/` | `deepeval test run test_questions.py`, with `DEEPEVAL_RESULTS_FOLDER` set. The test file is here as `.txt`, so that nothing takes it for one of ours |
| `openai-evals/` | `oaieval gpt-3.5-turbo questions --registry_path registry --record_path log.jsonl` |

To run one yourself, and have Trial Plate read what it wrote:

    python3 tools/run.py promptfoo
    python3 tools/run.py inspect --latest

A tool can change what it writes. So every Monday GitHub does this again with
the newest version of each (`.github/workflows/tools.yml`). If yours gives a
file that is not read, or is read wrongly,
[say so](https://github.com/AiSSAY-io/Trial-Plate/issues/new/choose), with the
tool's version.
