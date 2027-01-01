# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
eval_facts.py — the arithmetic: what a score can and cannot say, before anyone quotes it.

The three checks in eval_lint.py read wording, and wording has to be judged.
Nothing here is judged. These are counts and sums over the files as they
are, and each is a thing that has made a published number say more than it
could:

  chance      two arms are 72% and 75%, over a hundred rows each. How often
              would a gap that size turn up if there were no difference?
  few rows    60% of ten rows is somewhere between 31% and 83%.
  repeats     the same prompt is in the file twice, and counts twice.
  two keys    the same prompt is in the file twice, with two different
              right answers. One of them is wrong.
  guessing    the right answer is A in 61% of the items, so a model that
              always says A scores 61%.
  graded      the scores are a judge's 1 to 5, and a mean of those is not
              a rate.

They are printed under WORTH KNOWING. They are not findings, and they do not
change what the command exits with: a small evaluation is not a wrong one.

HOW EACH IS WORKED OUT. The range round a rate is Wilson's 95% interval. Two
arms that answered the same items are held to each other item by item
(McNemar's test, exact); two arms that did not are held to each other by
their totals (Fisher's exact test). Both are two-sided. Neither knows about
the comparisons that were run and not shown.

Standard library only.
"""
from __future__ import annotations

import math
import re

__all__ = ["about_items", "about_results", "wilson", "fisher", "mcnemar", "enough"]

ANSWER_KEYS = ("answer", "target", "expected", "ideal", "gold", "label", "correct_answer", "answerKey", "answer_key",
               "reference", "reference_answer", "expected_output", "solution")
RUN_AGAIN_KEYS = ("epoch", "run", "seed", "trial", "repeat", "replicate", "attempt", "sample_index", "temperature")
FEW_ROWS = 100            # under this, the range round a rate is said beside it
ENOUGH_TO_GUESS = 20      # items with a key before the share of one answer is worth saying
MOST_ANSWERS = 10         # more different answers than this and the key is not a choice from a list
SHOWN = 4


# ---- the sums -------------------------------------------------------------------

def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple:
    """Wilson's 95% interval for k of n, as two shares."""
    if n <= 0:
        return (0.0, 1.0)
    p, zz = k / n, z * z
    mid = (p + zz / (2 * n)) / (1 + zz / n)
    half = z * math.sqrt(p * (1 - p) / n + zz / (4 * n * n)) / (1 + zz / n)
    return (max(0.0, mid - half), min(1.0, mid + half))


def _log_choose(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher(a: int, n1: int, b: int, n2: int) -> float:
    """Fisher's exact test, two-sided: a of n1 against b of n2. The chance
    of a table no likelier than this one, with the same totals."""
    k, n = a + b, n1 + n2
    if not n1 or not n2 or k in (0, n):
        return 1.0
    whole = _log_choose(n, k)

    def at(x):
        return _log_choose(n1, x) + _log_choose(n2, k - x) - whole

    seen = at(a)
    return min(1.0, math.fsum(math.exp(at(x)) for x in range(max(0, k - n2), min(k, n1) + 1) if at(x) <= seen + 1e-7))


def mcnemar(only_a: int, only_b: int) -> float:
    """McNemar's test, exact and two-sided, from the items the two arms
    answered differently: how many only A got right, how many only B."""
    n, k = only_a + only_b, min(only_a, only_b)
    if not n:
        return 1.0
    return min(1.0, 2 * math.fsum(math.exp(_log_choose(n, i) - n * math.log(2)) for i in range(k + 1)))


def enough(p1: float, p2: float) -> int | None:
    """How many rows each arm needs for a gap from p1 to p2 to be told from
    luck four times in five, at the usual one in twenty (two-sided, two arms
    that answered different items). None where there is no gap."""
    if p1 == p2:
        return None
    mid = (p1 + p2) / 2
    n = (1.959963984540054 * math.sqrt(2 * mid * (1 - mid)) + 0.8416212335729143 * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p1 - p2) ** 2
    return math.ceil(n - 1e-9)


# ---- how they are said ------------------------------------------------------------

def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _p(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}" if p < 0.1 else f"p = {p:.2f}"


def _often(p: float) -> str:
    """The chance in words. "About 1 time in 3"."""
    if p < 0.001:
        return "less than 1 time in 1,000"
    if p > 0.66:
        return "most of the time"
    return f"about 1 time in {round(1 / p):,}"


def _s(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _names(xs) -> str:
    xs = [str(x) for x in xs]
    return ", ".join(xs[:SHOWN]) + (f" and {len(xs) - SHOWN} more" if len(xs) > SHOWN else "")


# ---- the items --------------------------------------------------------------------

def _same(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def _key_of(raw) -> str | None:
    """The right answer an item names, when it is one short thing."""
    if not isinstance(raw, dict):
        return None
    for k in ANSWER_KEYS:
        v = raw.get(k)
        if isinstance(v, (list, tuple)) and len(v) == 1:
            v = v[0]
        if isinstance(v, bool) or isinstance(v, int) or (isinstance(v, str) and 0 < len(v.strip()) <= 40):
            return str(v).strip()
    return None


def about_items(items, name: str = "", arm=None) -> list:
    """What the items of one file show when they are counted. An item that
    is one arm of a pair, or a sample run again on purpose, is not a repeat."""
    from collections import Counter
    out, rows = [], [it for it in items if isinstance(it.get("raw"), dict)]
    at = f" in {name}" if name else ""
    first, again, clash = {}, [], []
    for it in rows:
        raw = it["raw"]
        key = (_same(it["text"]),) + tuple(str(raw[k]) for k in RUN_AGAIN_KEYS if k in raw) + (
            (str(raw.get(arm)),) if arm else ())
        if key[0] and key in first:
            again.append(it["id"])
            a, b = _key_of(first[key]["raw"]), _key_of(raw)
            if a is not None and b is not None and _same(a) != _same(b):
                clash.append((first[key]["id"], it["id"], a, b))
        else:
            first[key] = it
    if clash:
        i, j, a, b = clash[0]
        out.append({"fact": "two_keys", "file": name, "n": len(clash),
                    "text": f"{_s(len(clash), 'prompt')}{at} {'is' if len(clash) == 1 else 'are'} there twice with two "
                            f"different right answers. {i} says '{a}' and {j} says '{b}'. One of them is wrong."})
    if again:
        out.append({"fact": "repeats", "file": name, "n": len(again),
                    "text": f"{_s(len(again), 'item')} of {len(rows):,}{at} repeat{'s' if len(again) == 1 else ''} a prompt "
                            f"already there ({_names(again)}). Each counts again in the score."})
    keys = [k for k in (_key_of(it["raw"]) for it in rows) if k is not None]
    if len(keys) >= ENOUGH_TO_GUESS and len(keys) >= 0.9 * len(rows):
        tally = Counter(_same(k) for k in keys)
        if 2 <= len(tally) <= MOST_ANSWERS:
            top, n = tally.most_common(1)[0]
            shown = next(k for k in keys if _same(k) == top)
            share, even = n / len(keys), 1 / len(tally)
            if share >= even + 0.1:
                out.append({"fact": "guessing", "file": name, "share": round(share, 4),
                            "text": f"The right answer is '{shown}' in {_pct(share)} of the {len(keys):,} items{at}. A model "
                                    f"that always says '{shown}' scores {_pct(share)}, not {_pct(even)}. Hold a score to "
                                    f"that."})
        elif len(tally) == 1:
            out.append({"fact": "guessing", "file": name, "share": 1.0,
                        "text": f"The right answer is '{keys[0]}' in every item{at}. A model that always says it scores 100%."})
    return out


# ---- the results ------------------------------------------------------------------

def about_results(rows, passed, score_key, arm_keys, pair_keys, id_keys, name: str = "", graded=None) -> list:
    """What a results file's score can say. `passed` reads one score as
    right or wrong. Where the scores are grades, `graded` reads one as a
    number, and neither a range nor a chance is made out of them: these
    sums are for right and wrong."""
    out, got = [], []
    for r in rows:
        if isinstance(r, dict):
            ok = passed(r.get(score_key))
            if ok is not None:
                got.append((r, bool(ok)))
    n = len(got)
    if not n:
        return out
    arm = next((k for k in tuple(arm_keys) + ("model",)
                if 2 <= len({str(r.get(k)) for r, _ in got if r.get(k) not in (None, "")}) <= 12
                and sum(1 for r, _ in got if r.get(k) not in (None, "")) == n), None)
    if graded:
        by = {}
        for r in rows:
            x = graded(r.get(score_key)) if isinstance(r, dict) else None
            if x is not None:
                by.setdefault(str(r.get(arm)) if arm else "", []).append(x)
        means = ", ".join(f"{sum(v) / len(v):.3g} for '{a}' ({_s(len(v), 'row')})" for a, v in by.items()) if arm else ""
        return [{"fact": "graded", "file": name,
                 "text": f"The scores in {name or 'this file'} are grades, not right or wrong, so no range and no chance is "
                         f"worked out from them." + (f" The means: {means}." if means else "")}]
    k = sum(ok for _, ok in got)
    if n < FEW_ROWS and arm is None:
        lo, hi = wilson(k, n)
        out.append({"fact": "few_rows", "file": name, "low": round(lo, 4), "high": round(hi, 4),
                    "text": f"{_pct(k / n)} of {_s(n, 'row')} is not a precise number. With this few, the rate behind it "
                            f"could be anywhere from {_pct(lo)} to {_pct(hi)} (95% interval)."})
    if arm is None:
        return out
    arms = {}
    for r, ok in got:
        arms.setdefault(str(r[arm]), []).append((r, ok))
    names = list(arms)
    # an item both arms answered, by a pair id or by an id that is there once in each arm
    ident = next((q for q in tuple(pair_keys) + tuple(id_keys) if all(
        len({str(r.get(q)) for r, _ in v}) == len(v) and all(r.get(q) not in (None, "") for r, _ in v)
        for v in arms.values()) and len(set.intersection(*[{str(r[q]) for r, _ in v} for v in arms.values()])) >= 2), None)
    base = names[0]
    for other in names[1:]:
        A, B = arms[base], arms[other]
        ka, kb = sum(ok for _, ok in A), sum(ok for _, ok in B)
        ra, rb = ka / len(A), kb / len(B)
        by_item = None
        if ident:
            da, db = {str(r[ident]): ok for r, ok in A}, {str(r[ident]): ok for r, ok in B}
            both = [i for i in da if i in db]
            if len(both) == len(A) == len(B):
                by_item = (sum(1 for i in both if da[i] and not db[i]), sum(1 for i in both if db[i] and not da[i]))
        p = mcnemar(*by_item) if by_item else fisher(ka, len(A), kb, len(B))
        how = (f"the two were given the same {len(A):,} items and differ on {sum(by_item):,} (McNemar's exact test)"
               if by_item else "by their totals (Fisher's exact test)")
        lead = f"'{base}' is right {_pct(ra)} of the time ({ka:,} of {len(A):,}) and '{other}' {_pct(rb)} ({kb:,} of {len(B):,}). "
        if ka * len(B) == kb * len(A):
            tail = "There is no gap to explain."
        elif p >= 0.05:
            tail = (f"If there were no difference between them, a gap at least this big would still turn up {_often(p)} "
                    f"({_p(p)}, {how}). This file does not show that they differ.")
        else:
            tail = (f"If there were no difference between them, a gap at least this big would turn up {_often(p)} "
                    f"({_p(p)}, {how}).")
        out.append({"fact": "chance", "file": name, "arms": [base, other], "p": p, "test": "mcnemar" if by_item else "fisher",
                    "rates": [round(ra, 4), round(rb, 4)], "text": lead + tail})
    if len(names) > 2:
        out.append({"fact": "many_arms", "file": name, "n": len(names) - 1,
                    "text": f"That is {len(names) - 1} comparisons. The more there are, the likelier it is that one of them "
                            f"looks like a difference by luck."})
    return out
