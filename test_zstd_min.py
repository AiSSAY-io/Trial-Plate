#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""test_zstd_min.py — the plain-Python zstd decoder, held to the real one.

zstd_min.py exists so that a compressed Codex session can be read on a
Python that has no zstd of its own (session_reader._unzstd, D181). A decoder that
is nearly right is worse than none: it would hand back a session that is
nearly what was written. So it is held to the real library four ways.

1. PINNED STREAMS. Thirteen streams made by the real library
   (python-zstandard 0.26.0), chosen so that between them they use every
   part of the format the decoder has code for: all thirty-one things it
   can report having used (kinds of block, of literals, of table, of
   repeated offset, an overlapping match, the checksum, a frame to skip).
   Each must decode to bytes this file rebuilds on its own, from a recipe,
   and the list of thirty-one is checked against what the streams used, so
   a part of the decoder with no stream through it fails here rather than
   passing unseen.

2. DAMAGE. Every stream cut short at every length, and with bits changed,
   must be refused with ZstdError or decode to bytes: never another
   exception, never a hang. With a checksum in the frame, no changed bit
   decodes to anything but the data.

3. FRAMES WRITTEN BY HAND, for what the real compressor never writes or
   cannot be made to write on demand: a block of 32,512 sequences; one
   frame for each of the 89 length codes, checked against a second copy of
   the tables; the three repeated offsets walked in every order; and one
   frame for each thing the decoder refuses, wrong in that one place, with
   the words it must say.

4. THE REAL LIBRARY, WHERE THERE IS ONE. On a Python that has a zstd
   (3.14's own, or the zstandard package) fresh data is compressed at
   several levels and must come back exactly. Where there is none, that
   part says it did not run; the pinned streams still do.

When this was written the same comparison was run at length outside the
suite, and every hand-written frame was given to the real library too: see
BUILD_STATE.md, 20.5.2.
"""
import base64
import contextlib
import hashlib
import io
import os
import pathlib
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zstd_min as Z                       # noqa: E402

FLOOR = 95   # 96 where this Python has a zstd library to compare against
RAN, fails = [], []


def check(name, got, want=True):
    RAN.append(name)
    ok = (got == want) if want is not True else bool(got)
    print(("  ok  " if ok else " FAIL ") + name + ("" if ok else f": got {got!r} want {want!r}"))
    if not ok:
        fails.append(name)


# ---- the data the streams hold, rebuilt here from nothing --------------------
WORDS = ("the of and to in is that it was for on are as with his they at be this from have or by one had not but what all "
         "were when we there can an your which their said if do will each about how up out them then she many some so these").split()


def stream(seed, n):
    """n bytes that look random and are the same on every Python: SHA-256 of a counter."""
    out, i = bytearray(), 0
    while len(out) < n:
        out += hashlib.sha256(f"{seed}:{i}".encode()).digest()
        i += 1
    return bytes(out[:n])


def words(seed, n):
    return " ".join(WORDS[b % len(WORDS)] for b in stream(seed, n // 3 + 2)).encode()[:n]


def skewed(seed, n, alphabet=40):
    return bytes(((b & 15) * (b >> 4) * alphabet) // 226 for b in stream(seed, n))


def far(seed, n, gap):
    a = stream(seed, n)
    return a + b"\0" * gap + a


# everything zstd_min can say it used (its `seen`)
EVERYTHING = (
    "a match that overlaps what it writes", "checksum verified", "compressed block", "frame",
    "lengths: a table of its own", "lengths: one code", "lengths: the last table",
    "lengths: the predefined table", "literals as they are", "literals in four streams",
    "literals in one stream", "literals of one byte repeated", "literals with a tree",
    "literals with the last tree", "matches: a table of its own", "matches: one code",
    "matches: the last table", "matches: the predefined table", "offsets: a table of its own",
    "offsets: one code", "offsets: the last table", "offsets: the predefined table", "raw block",
    "run-length block", "skippable frame", "the last offset again", "the last offset less one",
    "the offset before last", "the third offset back", "tree, weights as they are",
    "tree, weights compressed",
)

# (name, what it holds, SHA-256 of that, what decoding it must use, the stream)
VECTORS = [
    ("empty, level 3", "b''",
     "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
     ("frame", "raw block",),
     (
        "KLUv/SAAAQAA"
     )),
    ("one byte, level 3", "b'a'",
     "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb",
     ("frame", "raw block",),
     (
        "KLUv/SABCQAAYQ=="
     )),
    ("words 300, level 3 sum", "words('a', 300)",
     "8f19e6598d97fbe82f16f1796cd52df485a0ba661b1c132ad9574db532ddfa15",
     ("checksum verified", "compressed block", "frame", "lengths: the predefined table",
      "literals in one stream", "literals with a tree", "matches: the predefined table",
      "offsets: the predefined table", "tree, weights compressed",),
     (
        "KLUv/WQsAF0FAKKJGBSgpS0GhCQavFySFloSs///V/+9Bpcc4wYTqC7b88gKyhWTgZWQBIGU4mxLyJ0DSMMjx8P8pNneee8UY9mqXsmr"
        "0Fq2hfnSa4L1kC7bxZGOt57eazKgBdmE0DWkDjCX6XoWHAANOyBvCchoSAVhrAg2bjXM5qMZ6FUO1gAsBL4Z5mgMFgdqWEDHjJhdrIVB"
        "tKiWEeA0sprBBEtjoJZJCSII86+EBRrmE5jwaJA="
     )),
    ("skewed 3k, level 3", "skewed('d', 3000)",
     "bb520e7e77486924adc412bcd96d70e52903fd3ed20a316a99d772b9255c7e4c",
     ("compressed block", "frame", "lengths: the predefined table", "literals in four streams",
      "literals with a tree", "matches: one code", "offsets: the predefined table",
      "tree, weights compressed",),
     (
        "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"
     )),
    ("zeros 300k, level 3", "b'\\0' * 300000",
     "886715e4051e827f4fe215df3053af3f85ad0d352db2c829c7487af6d78efe30",
     ("a match that overlaps what it writes", "compressed block", "frame",
      "lengths: the predefined table", "literals as they are", "matches: the predefined table",
      "offsets: the predefined table", "run-length block", "the last offset again",),
     (
        "KLUv/aDgkwQAVAAAEAAAAQD7/znAAgIAEAADnwQA"
     )),
    ("random 1k, level 3", "stream('h', 1000)",
     "255218e47e040536535c4e98a51d2a851eaa65278a81bad01dda7979c6e35886",
     ("frame", "raw block",),
     (
        "KLUv/WDoAkEfAHDBxesAFH9CfR6vquWB1oJ1VbRqIlccsJfQPb+3dY/u+3xLGyojGFfcwuk6EZYHmUDRo/pme+PEJ5gepFfNBAOT9l12"
        "X2XFc1gCYiwnQK8qssfE/FGGk0Dt3UIIGW6SXiWwAUw6FqO6RKDneYsrE/H8+Lifvx0hZ7xBG1DAS7puBdpjC1tAanOLkWGlALq2ewVs"
        "uQF9//CaDv9ZDoSo65q1288rLRe3iONYqFCDbWwO59MGNEYsOwnf8lya0y2MAJTbQVk5QKIjBYpMLrbDWiBIqKilly52vDYN1lc7ABgj"
        "C3bM2TJrKlLgpaYvYh3YjrXLnHaV03RIs/h74TWEyYvbLpxGeN3fJCtt+8gy1mmvGvYmFtizPbc2Z0XeGAySNflDc+C0y22tfQ+FPz4I"
        "Fmn9EtcAbuT6IGMa8+pXHNjvpVBMrYnmX+GVTPgf4zhLDlOHvrnOyphq7cc41aymNUF7aJ0oDb3OBmzDD00Zg8JossvIp5vflFIID9Nq"
        "KiNe3UWtrxUazBiC3PA/vOGiQ3xLaE5eBs7reu2wzoWqLCVBdily0KAE8TK8OTOwLSifaWte3LPUAQR+Aw6Og1c2N8CttRkKsYRjpvis"
        "rYnQJaDb2edPvwCVwryIK2o0bSoBNGFfd5JnJq3SS761Jep38vyhSouqlS+Jp8yBAHsvxtqKux8j4/ArwF1m5Z0KWC8O+KypvoaM2nlM"
        "etXggWoQPcyVMasDqaH/fxUn1/nc2SaJtFCLKRgwgir9V8WR8nFyuUoyV0KxjWRxGO8Mi+T4yZ3GxHHOvFUK4L+sEFkLu+4LftvRYNm9"
        "btC/wjuv04X0lZTLEJ8yFVcMymf9zf8/7totzOyI0ccXUUXlpeLULf+kccxRTsOV+Rj4Ci9mUyV183i5Ogegd/5MiWyDsfPiT/AaCCm7"
        "dM44vPWP4kXQSSTWpgKNvFUjdni45ujuIYC7L2JSxS3i1wtXSo0N62E5Fmt4LljHr73fE3EEIw3B6LkmP55oTKEGnQYyZnGR4sWP9toq"
        "wwqhzGuhOaAQn5RLda467fI2vswibvheiCw5HeKNJk3DVgNeYV1qTnKEySpzdZy7vrBDYMzkHHvu+ynkAIBozZ9fTIc9onSmRrBfPORu"
        "F+R5tcYal6FlaWBf2vOOQ8VdSMKxl7dmX8+r1Vyo2EIZltXBNGi7EH3iH5RHbu3kijI66tMbgIgnQgfvMqYrZsiCH7QiEcBO61CQoZCW"
        "H/Aq0ULAzfoO+h6NpN5TXNNKO7nieRX83OS8rFSUKSWdQ9HGBnPe4wgLluDg/isObvay3CwMXTphT0CrCqKsII88KghmRi8jnWg="
     )),
    ("far match, level 19", "far('j', 3000, 200000)",
     "e39fdbecb2c0fa89813554675e98ec74b62ba062d92a8279216d1fc1604c8c01",
     ("a match that overlaps what it writes", "compressed block", "frame",
      "lengths: the predefined table", "literals as they are", "matches: the predefined table",
      "offsets: the predefined table", "the last offset again", "the offset before last",),
     (
        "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"
     )),
    ("two frames and one to skip", "words('r', 700) + skewed('s', 900)",
     "0051ea0989ea3c29991e74a3ed1aa0a87a5a3ac055d0fff930c46b4779ae19bc",
     ("checksum verified", "compressed block", "frame", "lengths: a table of its own",
      "literals in four streams", "literals in one stream", "literals with a tree",
      "matches: a table of its own", "offsets: a table of its own", "skippable frame",
      "tree, weights compressed",),
     (
        "KLUv/WS8AfUJAGKOIhWgJWkDgHyvDT7tzLuIbJb+/3f/VQ32zpVTkjmzk4+8FT0E5mK2KkbTaOJFs+xJHpiK9SzMQ4uhJPVSFivdl6wW"
        "QxDKgZrdCqtD0CcxOsPR5o6dUgCi5toglUV37OkLgpvEhzuERZd7mkqDMnb4kXuvhkqv7qTllFUKFJXODWWtOudSVukEmEoBT1uowaVG"
        "MyQpZdgNEBwFVXoQeHebMV6MNvemv0Ae8J54cdMfkFy0x3vmvrDEBgyHOX4+CFHWLVrNAsVtSv89DwNJhJAGS9nUaBZOn1PRN9WU4Rj4"
        "fC+SuCRnYXbzMI3Y9HERYwGY8gapMejDsjLqjEEVd5z8lB52T+zcm/e9ACrV+k3bYFMK6uHSRNMPetCy77l8jlHzEjdmdQfHUSu+CNB0"
        "hUA23BS+N9xZGv/DjQVKFUpFlPVTKk0YBQAAAG5vdGVzKLUv/QAA7RAARniGEWDk3G7sSQ1eSlBoKxAjVe4UgQB+AH4AieTyFITkcX4d"
        "a6pArseYBHUKObZoMHPCJ1rx5rutFnMSNGQ4oTiGBKDQDWhKPdBJCYXnovTxsQ8uSYVFwLGemR9FTtRMEeIfrSlHb5cwXef7WyfDBdYe"
        "cyrh2ayrsliO6hSoTnkhr+cyp4++JDZTGYsbeFFnpxLJD/lpClOyYt8OSR7eIDc7nSiEaxw1rG4plvsGm8Nrp8fhnnpjtnqi+xo7Dija"
        "sLae6i0vnyPiAqzF9YA5QrZMt4VU/XGe+EwmK86u1AAFjahyY5ueBuZFRFnm5M1jH8tnNaTadj5VhbqGT1+lsf5EvnM/Gx1YMfRorKnF"
        "rTbr+Llgk+bPhAz43kMdjePhWYyHTFhgOJ2KEFXOOK2WDkR70Dy2a9aYwj5a7vJcD0aMfSQTfVNbCyOTg2ClbF8aO9VO6B0nXk6m3O0+"
        "HAlK1thj4pTYuYZWlozmNgtSQFDzgErz9iVnc/IaEtGnvjpyoYizvRtmgD+rZVq0jfRymXP3+9oO2nx9+0DiFAhWuuSOqvpStp4bP8dZ"
        "NWDnjwsdZlSgLephjfJgrezZP8CxcIKelDmLUZvGHIx+vGvi5aqCiaQgVg4U5D8C+kjb91TFmHig24VKeEUFn+V1Ramcj5ee5w3Qp/BC"
        "wgIPCCkIFxI90WS4MZLsyzhp91xkGtUIn4uPdTvgOIeQGdwEAA=="
     )),
    ("words 30k, level 19 pieces", "words('c', 30000)",
     "19691fd95bf0a8e1d7412227216079db434617d6544a56b9473be4d543282eb7",
     ("a match that overlaps what it writes", "compressed block", "frame", "lengths: a table of its own",
      "lengths: the last table", "literals in four streams", "literals in one stream",
      "literals with a tree", "literals with the last tree", "matches: a table of its own",
      "matches: the last table", "offsets: a table of its own", "offsets: the last table", "raw block",
      "the last offset again", "the offset before last", "the third offset back",
      "tree, weights compressed",),
     (
        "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"
     )),
    ("skewed 20k of 8, level 5 min3 w17", "skewed('f', 20000, 8)",
     "c37c9eba998947c76f06abfb67856fe24bdcc480fe797fb81ceba508b325a9d4",
     ("a match that overlaps what it writes", "compressed block", "frame", "lengths: a table of its own",
      "literals in one stream", "literals with a tree", "matches: a table of its own",
      "offsets: a table of its own", "the last offset again", "the last offset less one",
      "the offset before last", "the third offset back", "tree, weights as they are",),
     (
        "KLUv/WAgTYX9ANIPGYYREREQqaTs9/71/9jNtXt8J7VxEulRO0vfYWvklrPqbl8vAmyPoVq6Yb329Q16amvNBGSY7WoWEYYL5Ufx0cRH"
        "KDSK5KVWTJONy65mUdh9sSokIeMpnlx0CcRgBBtRg9YhRt6XH6gkHwegKENwwBDZnFwm72JaAAR4bE8AF02xH8bKyuLMXTUIDnbvaZjg"
        "+PJcLE5g41/JtbyG8aQysBLZV+BP9jj7EjqiMoy9e6JUUmcmskq2G1x0/T4oxyERMiDl9UvoULQoVsjoVvL7g4Mqm3Y7MKxRJVyIwKiZ"
        "GM1IEguRlkDr3RddW5Dh/dNL2B2MJsTJOa7jUw/NZoYZPUtSmwC1uqn2xkog7DfV/QBgsacbwq76SPtYgbniv3ltTVxhATjYr1EV63Mf"
        "F4lMUGJPofNmEa/DhgC1uRmEvxYGBQ5MR0QPCAk4UMWjG+7ciDvA0lKkIIQM2x5ovDfmo3oL5hWbDqbgqm/xYG2dWkiCzNSKLoyCqkkU"
        "7uQxZmDTB6H4fXZJZT3Mzdu9pw0LpTS2H/zcyrk264SA0MVt4ZU9yM68WhwSXrcMumP6vOKWJNuNBEv2zt3PZSFKWCP2og8DJbtcSG//"
        "78UPUE1ptIdVCDbfupsNpNMXuSbvn/GveeADRWtBBZJHZilg9m3A3JwNVl5KpqBCoYDjQO3gv6Nc6IgMAa5bae7WqLDAI1h2snX5rUsQ"
        "DQTB9z8Gq86376gAlmc2rR1rZyG7zrOSjMd2qiUnVBgkgqqAY2oUfuxdVRDz6eF1e/lVEmKNHNOzvL0JtPqioDPadOyS/XvQK5TuqAOG"
        "A+FES7HIQglc9OKjv4S8xJ7frAQcnL3w/ap3tK7YzvF5tM9sU3k3fWUQ4oYPk3hJHM9QTRt4cSyBYoZ1tzxPmc9IqJPCIF8nqH2N/HBm"
        "6x89mEe5oDBxYLCWuhNmJJ3YWSOoeqtArhnPwMJBVYsbagdO91YDvmVv5aFKJX4Ust0JYVWcIrJqX4u20smGjQFeEocw+H+9c8WdmKM8"
        "5P0b9BmrqDRI0UwRbKGakihuBjyI6PUyfSIkh8Invw/P4EmXoFwYrI2t9JRB4AiXKdTX8LrFvpNel/H1ZmKALK/DRYvGy35gu0J82Ss9"
        "aZhj+nGII2uPcYTCWGkVeeAG5thxhAHkj3ggB4eGMSuCui1xnIJ6MyjPHZ6cYIqxAaFFzhrzfRI+hqtwARxlkn8IdxRrl23sMKC3tq4z"
        "JDHZCYfTmfDLsUQRpJUvFPjc9/HRypuB797/6/KuUrrAT/dwUZd9pgFrrtrMffJNrTDxf6YoEYkDmVDYKIxRSBH71nGF13qFg5TQ6+gu"
        "uWNMZB7bKFRdKLIGXJXISXL7UnCJq+IOfM2M6Ga6HasXRDdoo7QoOwBNYhrFPL94+qGqEY9WJUAEPjNV7W91E5hIF38aRF+rIc91puOF"
        "+YqrvIGZO0BWJCwd38pIRp/wOHHXjy4Y8U9MvVkmwPreuV0ceQIzAzJBnAdESaC8aRfflWZEKOdQKsYCEL4Q1cjAW3tIkl1LWCfnXYLG"
        "WgpkVE25CoM1cP6NA/5e3j3OwDBR8dBHkk/9Ybkk8LahSZCspPKt7X7TIlUTh2fc6r8Yx/5A0Le4dV1zgkoM5ormIBOhnMt9q6I+jAAv"
        "PgjITH+bFSsGPA0fxzKd3pi5ST4eXrEfcytwZB2lJVtVeBFUA7h8C5H/QuXlXqXg6JkC/uUficRdBC616AIQxHpWDCpodZ7gOsQuVSz0"
        "QVo45R+O1wl0G5Ko8L3KLSCK3wzHHYQwsdHU4wti5QOIQcgrHtvdGidqtd3q8SrgFhPvq+gd6r5PD4+cqowf/cQVeWnv5MLO1w6otyhb"
        "Vin3qTLBFs3m6eIkaT1vBqBQ/3ruH3GzYSJU8czAFzCxNrLIZ6NAK2c3CvpYleAmTbl/nmAoQ3tLUHopUU3k8l7yQs3KzL7Wox9T3KI9"
        "hwa/3EEPFzDqYnZzSrZrkqBQE3rBtfUFKRwYxIxshWxUHlg/AXL5ENrAEsOivVy+dEX0MQSqb+2e3w43pCQTZGkBB6YiPVfw94YNAGFf"
        "cSj9efSykBntZhXxKs5A/trOntjmDllpBYyaoA8RlImRbqjcskurpu+rbSx3KMQgWroi6Q8In4iLQKe9hD0pDIT3fQwErkMQpsQWp4YM"
        "6IwhbeRIPD4Rwui4n0lkmmR6VsZ5MsCGp44TUq/ALBti1QU1L6aDBPAqsGB9aAEYL31l1Fj2c5pQjm5XCY+Kd1J+hyjKpLvcNt3oFfBE"
        "CRetcwg4obi3hI6QUuJaUZetXbUQiWloEXpkVE0o5Q7K8BBm4VoxU726Y02NtyVrOZIqyffCWDzVqrrQ4R7TSId2LuG2UNG5S9Zr6cRb"
        "VOuqWVgcolo50kWhdRof3QQBtYsJxXSCoDGzis7rfcEgK5EbrGfKuDfARPuZFR02xESNM4yG0B4hgH05hjS/p2tilMYZlhY8n8bBlXzZ"
        "wbzO7lO1O+tCc/9eG0D/mgm1HfvbuVlBFyiqFyHBwgUPBCjbSBr4xwyTL9DaAcKQi1kAxH5kGEdTSDbnDDCxuamkbWnoTKbIvBh46qBu"
        "ZawAgGugWtpuwyN32FMNl/OqiDb5a99103pqn0ZKdNhVy9E8anxrJmYBKJcGVS8Utbw8XR9a5NvIUbxWcl4zhk/TZB8c/JysdBJ2pGFY"
        "nuKLtc7FBh5uGgBnE695PBjZroIEiHKakYSdLXQTkSQkA1D2/0GdpXZqdLwhXjYTiQY5tSNuygkxN0gQcZygltgblSx432AoCU92jaBC"
        "YXJPTFMr6hs4s3TbubbcHC4x/kc5xc2iM5pouCF6X7tKYCRLKq9naiuzhrpgHqpE0t4T+BwSVOj/f0rlklUV8HoAsZ8rk/+Sm5qPOmrj"
        "R9tA/mOQwCXk3JQIGGIoCBgSngVwLF0YqT11+0Fgdnk87ihs/FBfqWHJnoRdTKogLv2tD5KJCiW7KSZAIrlzAcs9nqgtq5WP3AwJVHgz"
        "h/etmMhjRUxoj4fqQnH2LQ0H7BHr6wEQ0yz7RPaDFCxrTjdFeTwVlKcpFhSTUuvDpaCHhUhZlZHQBRAVrMkRi9nlOojFTqxyrozNRh9R"
        "dXW/Gi0KSFs3vgB35JDnSzzxj9L6D0WMUGXV6RyEJA4OMXD7xwkad2Pbg30g5qJo2/kGeadWgEXFKauLdlxPo6ipk9xc7Eokzc4a4M8L"
        "+yevST1vOvKYcFWW5wDD/1sVNZWN7kEqmOsiZAtUC47hsll4a1IOaRQk9ysLiQNhRCSE7fkladGeeSzuT9Yff48rNiDZDdjUV0/tAXGV"
        "nEo2wkhNe/VTZ3BmZX2l8gIERW0dkrmNxpSsefcdsRK7Jbftj49IDKsFBteCHKjrGx1yBL2b1BPvOuZu+uF/7zInNK4kYReEMgCkTFtw"
        "6SADib2NFiIYz+mSPYgEJpQFpTYsoQdxxTdpysZ+7ldsQqNtXkR6d+ZAUyUgI6yC2AYz9VEaEXg5MOtVFDDgBtgicf+gieeKuAoz2kUI"
        "zYlSpJziiK7LYdY1pbFSakPcLINEbaZY6AQY+9Z9nAq8bZbtcGNlDBjquCtFIW01necp/7GUAdXf8MbSS0X8fRYBmFJ4SeYdeHLCpM6T"
        "dwToUmFELGBlwcU+WwIBKNzWZGbvy50dP3D2gsegESAN0HOv99rog3xEqgplMIc722lHeRqUKQVYrYv7H14OUYZNgtvmKGvrHalMNnHg"
        "6NS9xxSWqbynAE4nkcYjpAZoulBVMgtZicLrGWPIqlfCwcoXhM/bPU/syL0TT9oBZ1kC80reTd43SePhB9lkpR6E5M5boAug4C6wKHv5"
        "o0K4xVgRSH+K1b6vhmXxXvmG4U7E0TtlssmOfGgBuYKugTPLyxy0JY9OQEXUQaWHs30FK36KdYvbEhJzIGjRMGHn7NMviWQGlQNrk3zk"
        "WFHDcLDVBXP0dnH7+rJNNhRgv6fhJvsLvDXGgZzBm3EDpuwV9qWDJ2AswDk3hZkOmjaChJdVIQiEKcKM5JX2oNse8FsvWPq4wIwmwIpq"
        "la2Nhg6YBa1Z+QVIGNJC3MiCcqAjgxG8HBHgew/+0t2hY+TdIuO4A9dcsOnoBwWJuNyur1qSBylMW9fJi+PxBDboCDJMQZigd6H3oYab"
        "4E9rKRnhwvED4DLhDB3pKRzjmb/c4AdQyZtX2deIw5LDAIDG8Hbarsk0nutl/EIgnZQVO0Uj5jyQDmVLMLISpwOTmSsDjCt+82I3B2Nb"
        "Vn3BQWwhI2TijiMB+RADD0tV7HYNMctfIi5da4TxZGIx4V7rXnrAI6yIZXQotseRmpnfK4KLHtLkbqI0PJGX9pv1PyXcomcaH0aMEpNi"
        "S8hQ930+LtS6OVgwNwP4LsySRrXQ+0KkcCBGHsUA0Rd1/fPBFO2m5h2FJ014ZV1R3iLfyhg093mLwlI6qhW+eyATIaCxAJUy2pXubtdE"
        "azSEBvmrUFtnKNDDOQSADAUsXnEEHaN4M6lGRtL4Ur7GeSIA4gvApq7bNYdJcIBzNIagFEs2QpXbOU6G/1lJUjkBqhCquOjbKt59FHQe"
        "Xw2Zl3G5X5rwnfHDcZt3KR0l5i2LNnEBUbm4n69vQdaK+q1e93wlFuIJ2A9FOT/kAd4aEEIWe0mrS4JWzbpQQ3MwCIYLm4WBrvIYeoTk"
        "V1iUXScyZSue39oKgDwJIRwRYJz0saaKEk2xoEyByIkqQEwgM6qSKApqr5mBhuW1qJGcQfWVG5j3/VqjGFgN7UygrACgOEC2StyFiYgu"
        "IXy12ReX0lM6MlQmPqIFCqKRIC80uqGDk36tbpzJWG35LjhUBSQOkjw6etmkv7MScgbTOgHZAxlQS8cjyBWqXZQ0ZSJGxCADO2dQCe9P"
        "qoQ3fMCHj0D6anptdRHhNbjG0cQjmGi1riomxVrTRZX+21kSXoNQ1b/Waeo4Ua84CIQEJDLHccD3mFDfux9dgxpnolqNwOoUTDYXoET2"
        "PeR5Dnh0jRDcJehcA9Bms7BzeIln5B9V+SLQSVSaN9Qflhwf/pBByr3rJ1htH1xatdYOgOZS58i0LGMAaNmXywkd+LBnHig8TN213036"
        "SDua7Ltti68vNsALSkdyShZnTLCKTjYCYFQg3sdQjZlCOTauGhA+cxdfB/OmIuI+u27rcxuU2n/9IhPlxBvvNUEYuEtGC4edmS42z3xU"
        "CBzxKCaB/wq0viUhVvZgYnQZP5dvYjQiMVyHllWxU1pNliHQTtF4AhfBEzGw3pGHZfaWbBMEghIIIZRzEdegYVDHUAKpPHKviKOJAO4K"
        "MFvJk28GdHkztWy+Fz2uCYwTTaP+t4RWWFfBAfl+84BvpllpO5RvCeHpUE5JHHUYOoWkswNQSZsqeuAsXCU8CO1IYUlFQmuE/CrtcDzi"
        "HKVogBZQCB665bB02LLHTEDxHNZTVNXk9q8TmxFxu9PxWVZtQboW08Ddr3rb3B+weH50nWp2BFGO0ammIfilh2jipTxfssgkdD2sgKsE"
        "zhHEWQzl7m1BN3Fw7jRkoWQDfPB3GkRCriTp5AMqaqB5R8dcwwKoqE2EWGuo9y3EHBij7e3BWJQkJyNP9QZCsy6lme899TAuBNY1AfFd"
        "cdAQcYh/CZCMy8C3PABV0b2QWbt3OctUpnlfz4lAG5bWPpuZZ80Js2wKGhx4DzVE1Gp89GiO68SDm2xxZ5FdDRcaoHnWKeKqtSNehTL7"
        "jJjkfIrGJronJH5dN9I+rHcwCRugq9L5LAKg2rdJCjQVaQ1ymZClYGbvUIfdYl6ZxfW21OcStkjLpHxxWcOxe2HTF+J6FjbR/jXJrLyA"
        "XHRZTYaMESXyLQzsdpkSjSGDUb7PfQAG1S0Q3xdhlQ4OVH5YHJSgFsFCGEpR3IQt2OvbOQ8P4cPH+mE4tF2NcrCszvyoNJ0go33hJCIZ"
        "1IavGdRPQE+hgtHZIxPMTXeUPo0YvNwlzVXjwjUMpFwMHwyjlzjb8FTg0ZNYOjdprVYM7qWELFL89qxnSwk/g+GrZsoYcgtegLvdoncV"
        "YKQLwQ/YAFFRnRaByrAGjgE/WZLYrI5g0bL6ygxMB3IKNPvV+gOnRtAIZA9X0ZAkwUe9Lm6+nxySiY7mxgpwR1MRFnuzk+cuDRUnJJ1n"
        "cbxstvRWbS/UuURPBUIsHVzthR9doiOiB0B+4AYfFWpfM3nFIc/HbgMNqG3AQcYpIZDr3tAYtFaLsgPnWxHiU2yaO1RRcKUGX3EtCj7N"
        "AkNVJtjI7LR5O0zjazwRuFjTw1yf+JxMcCaVDONS4qQtnZPy2Q9kx6Nckmbu21z3G3nbS2rLyuBp+hXbWeZtEvKLgXdakczIQqcC9sOY"
        "BWudkrTuJGSrZDMNYRNyOZni23STEaWP+/ck6YBWT3+fLd5wXbt6cHO0K+Jj79vsKKkZMZhY5pEGl8OFaO+IGRU1ZQbWs5koJaqpw/Qk"
        "OLLS6CbhYOMYueB4/H6f1bDY9cEdncIiS8ZCahc8rZ850mVYpWJRxMKlEttCuDXXSok3hYdSb+QHB8rH60YqjpossaiEHuDutFDKHXHG"
        "7mOqcwypkVGLsRfQBNRRKwtyAKIN1M5KT3+oqIfxSkajE9RFAVpel5mOtTshsNUiMTybF/nyVR8F3vqtffhRQUeYToIszvwt3/IQsZDr"
        "84XTdkeh4oiJaI+qvid3gmS5dOtMk6GO8Txjtw0JTMEkbCgrT4hTohFNCwnou4cljtQLcnwCI6gXhPK/S2C0cvdyopMDWwykw2h2t66o"
        "oq6lvJSSoeUC5qRGigdohpyAigeR0aBAA4P/xg3246duHuZJxY7pAGDP6KPakxiMjwtGck1eAIBWUcYlV40N0uSdd4aTrgtO4QJ9iheW"
        "RrYa8rBuPnJ9Aif4mCmDXLGc1xVBThop/hLkmpfM43mB+SK8pWFwFQZLm75IipBWJFXZZ1D2AmfbJlFGgwmQmd9y9xgsGyk5+HouzTf9"
        "N0QgNHHUUENAiKRi1O9jZNT6To2WHP/YtafgoA7pN6ScpTiIIpuIcG3Qbx5XqGyy8KjTAXd8h8RlkCURT8uyxVVJw0Cm0ilTkCYxLWf4"
        "qh/kRJvpTjRW41UYmy99YQ0RZe5JjQMGwQmAqD66O005AkMl2dXBIv+J/4k7EEnnorEnSbtRhPED2woH2XtYWcvXyJHluP8N7GhqeKmO"
        "SqfC5dqG6dB7Jm75uwTt/OaWHZB+NQs+GSwMQonrkiFKGL8LT4cArP2jhv3dmOuAarev+W/zUbXuhRdwlSB35A69PW5avnkPGhzfDI0I"
        "qhUtbbIcWqzSA40tUbkAj8Zr/9d7JEbRcYJoQSyPbCnrai2qGSGiI86MeSoOQNC2Bh/Jb7cxOwDHYGlZCO4qCMSmsnJCGsQ4gcBQR7BH"
        "DCaiDFJqmyTd4E+hG/rXf4/SGRHTGIXNokV/qN5vmVAX1PyTFe/hGKYqgDucm2I+1Xi1/PZq5teWw4trogRowYR7QgV5wwor8rI/U/DC"
        "VvGd5esl8hBOOsjBDkuPEIpxzKcCKH/NRrQKaSXkaAy6JKF3DSQzgmYldUNYAbvO25w/YAjO1bH63qywiJJtR+RXs1ex+IjyF/8j5ZJ1"
        "7HsfEJC10lVeRdSPA1NDyOF0B8GJZtqkGPeIH3jBf+rEixbfKGt0FBLABXrHkNoyesSx+YTyCRnozdUZZ5k2wSR14GNK1hXvi4cs377Y"
        "eEqiAAjpAjmb/X7RsrmTVnPFCycFjRXaSooJBgJu6Rs5xTPDYTTOpQj5ksQndyT6t9DeCWMQWrdI0DMSpqmmvS/JoAlAc4G4w0Pg938h"
        "ES/klIqLvZkfGrPzUQ1odQNJ0pncmlQTclBVywM79SGTNGa6hYI6nE/3uSxl3lbrT0oQyMFeMtXgBwwKMJaA47BbBE8/Qg1I+bcYQQ5I"
        "s4BFt3VKN1QYVIxpaCECKZ7nlc1klNSTlYDEFLQkyP5mHa+vsV5kHg0qToqLDia5cTeP5+0c1hM2xmYrVSDgYIADJpW4L9gXcxFo5PNa"
        "S1WewNsw0mZgfhfW+4GHspfm8STfzEHRY94WSBlfIE3NkvFRjHB1DGC8vuQ9W0JTEJj88tG00e0wJErbxV3Y7owSuAmgdgpvUSfZIF0v"
        "3MeeZ2XkAYsFY0ovFtbO1YIZPyBz+ewT4Av0ElBq5JwyLfnBQ6pPOND+KK0A9Wi7wKjtTa7cncItKcvKZKuolBXzcwjDwZhAJ4pHBJuM"
        "V9zo3IKIQczPpau2xEnOL5oNl3NwQbYDV1eKlfrka4w69DnhxJfEbS4tUpHKTjxB755sB/cUdHA+BaZILRRpWwRwGUW9CoHhTMX4R6Ad"
        "ThMtB49+I2UnP4mp99OrAtiKjLFrcedUr8DkqXaSHJMHcbGVo5+1G6CzBbNYgWyBB02lJnhPZ7Cx3Fyc9rWldpLWCVLrRFHsZFISa7TE"
        "XpiV2mVwDHPbtGUQOKZgO74O6sHbEhGBSYdz7Pn0+RAQLIxWPcLphMpRfffIXLI3DPyxB76Vn/nG2S61P8eWI1WPAEygWkW28BkRnQs1"
        "j1G7BrxCY8rqf7Pc4GRD7GqilMoLGuDIPLOj/yDAJiMGxwHAt0Ioju0gzZDzHCgUQv9Djv6UkOk9IpmGC8gkxFjioNTqAL2ZBCu4edsF"
        "+VPWuj2nhXwHJMjQkJcT8IiJHNwwfWlk2Js/XXWlSIH+OzcMRG9u7xeE3L3rBj+nX/ey0kGu4fGU1qL54tUw5DZAi9PlNcyk/AgKJlaV"
        "JCw8TQkvFHwrBJoul9JyeRFAOFv5T4RhHqejSMpdX5XCBe0AO5A2vASuwNCusTVFYkUOXghf8fOSwRuzx7gZ2zHCSVf87lN+rnPC3CQc"
        "hxksIgM/lNfm5hqojTeITi+JhC4LeWLcuxgoeMzZDOrx8tTbFiWiwPBszr7FyqfmxDRG10K0gAZ1rhCoIFpjfDxb3ikYhSFVVTbExYOf"
        "4PNIo4kKTA+8CBqCQqPMYY6YS1T6o6oP3MIZVq25M6bFdfdjiIKO/XZUozgFPFLbOJNewkxjJIderXEGMFZyJ3AGJpafiHNHHxZ8rOai"
        "o+UgdYkH2Ucm+Bx0gdJ3gp/EaCEa9D0U7BAXGyWwJUUzH6CvCqeYW3UHWByg0bMQI3uXihaQeCm321o+OtRW5zoQ/hKM8nmXqAUSeo5s"
        "g609pS/JRS+CB2+SDIK7yGmOYzReDywgho5BAE1f7bfHGjg6KuswPitc1Q4w7XEM8n14WCUBnkpB0W5QmHTPoiCnA6K4uyWF2HaSxq/I"
        "CpQsIQOdyjqER/ZHlVbrKds5nFgIkKwM3eMUb4191QDLR9j2gWDnbxCBRgQUQ8sWbN0+aPrOlQKU59AUQBeTOgH6G9E1SM7IMpQs3fqH"
        "0I323AReiEsWtYP94QNsEM/BLPB5df+GsRb2w5ZAV5dMV8Grkgo9wpvbqvlP3RepR9ssMC6QZcx7tpNcswyAvLHSZRknxZXIYJYkSuOy"
        "+e8r2Bs4/UJVsbDTPthsQR93vFZFcOOENdywDGwh3rCA/XSJ9XrSPgn58QDIU1Y9jR8R9FjWvEQZnjtsOS+n3kAm6wopmQGLZ6uuBEpC"
        "uMZPULbKSNEGz3uSP4uDFBQ2TpA24vAZbkIN9JsdqAXjtAaSowD1JmvNJe1LR42j57rSJMP0aKsFY4rPodObXObapcXpgDVmeSGck3BP"
        "dbNF0FDJWJHLpAcbY4LSHEEhhmDZj6b9sHQlBpxNVxAWoIRSdwizyNzE27VSK20azKCE/zr9nLhzqAMR5/AEPffa0tFnETTdtoRgS1NS"
        "+YKhyi0agCqDpV97g6qzX5pk4zs2sJ3aKTc7b6lOfcCD9wa3zwsGoaEvCunZ+UITJAIjLHbyZwCCj3qjrBusmP/wKlvBBpavhaPBbjq1"
        "/oG+4aSBMbpx987rarLQFzvTetniWPZ5z3x+DtBb5iE9iQZco+pgWpxipfkAeck3SY+fS/cMMaJamrAzMmaNaJw1IhZewCb84JEzpxxr"
        "T3R+4vlTBm3CUmbyYJ1UAjpX5OzVwmx0ugeExpPQAtMhemfUT0iPCAHPioZVypbldf9XnXHJJQfrBWGoKYFyTDZzZAaMEATUP78ul4Xi"
        "cpoSzsFCMmVCQoyIQtbrTwFKV3xDoHPChsxMMnyrZdGoyHKoXwbCKBG0oBRcxQsd8uKGVYg5UzVDIotS1nJPczaby+2BDEAfjvKwpVow"
        "CjZk+0KvrC4C6FGk6ECCIPkcQpBJUo+IEz+eYJzuVqk98/hNAhPg6PahofRbcXFPREh9BV2SrWqDNdr/0Rlyio4w7qL8O4a7jcUw+kUC"
        "IdkBD4Ah0cSkGKDUv/zmKISVppBVZ6N/lPIAuZ1NquTFrBP9zGYWvx9cdCs9uL9itQB0JobgGPYzIWlWSBR7v+tZKGbLmJm8Zf3ukTBS"
        "nOk7bYYq/0KDxMFhd6brNFW33fTzipqZPljXqTv3zbgQFlFEnO1OL9QiGun+o8FXsEfzpfv1UJmdEMpJEHM4ctsoXFAC1PywAYLqc3OT"
        "70NU9gh6BrcO4QNImGQd9oK+/S1E98JDCe6MgiKW6sgpZlo0KHpJ4Itv6wgx0PwvLnYNSukUBUvCLY/UEIsc0zuiKZNjWzGJxsYFBaOj"
        "OTIP7FLPP5Dvx73HBOqWjmtcjlD+hK5i9ctnoCAeMSonQbyO3XrDq7M0V5xApA1rjHbLaWboWFpSlORV1FmAtZwl/33bxHlQI4kF9oq0"
        "YLib1AC9fZNs35FRqbf6x82v7hcIPSA+YggusZI/nsPewXlvVnoC9mvMn8T//G6MiV/7dltNzzlBVQvF/uc3GJ0XNVoB5H/+RnElqT9j"
        "+GNEBkLr32XkPw=="
     )),
    ("words 300, level 3 pieces", "words('a', 300)",
     "8f19e6598d97fbe82f16f1796cd52df485a0ba661b1c132ad9574db532ddfa15",
     ("a match that overlaps what it writes", "compressed block", "frame",
      "lengths: the predefined table", "literals as they are", "matches: the predefined table",
      "offsets: one code", "offsets: the predefined table", "raw block",),
     (
        "KLUv/QBYUAEAaGlzIHNoZSB1cCBzb21lIGFsbCBoYWQgYWJvdXQgaXMgYWxsIGhpcyBpUAEAbiBzYWlkIHRoZSBhbmQgdGhpcyBidXQg"
        "YXQgb25lIHNvbWUgdGhlc2UgUAEAdGhlIGFyZSBvciBhdCBpcyBvciBhcyB1cCB0aGVuIGRvIGl0IHdpdGggDAEAuGhvdyBvbiBpb2Yg"
        "bWFueSB3aWxsdGggAwAtlPTL6RCCHAEAqHdlZG9hbmRhcm4gY2FuIHdlIGFzIAQAOwLTOCP2h/s2YAEMAQCweW91ciB0aGVpciBvbmJl"
        "b2Ygd2hlbgMARzPQqxwwK18sAQDQdGhlIGVhY2ggdGhlbWlmaGlzIGluIGFib3UDEAakYNR9cQgCMAAAdCBmb3IgAQAA"
     )),
    ("pieces of noise, x between, level 19", "stream('t', 400) + b''.join(b'x' * (3 + i % 4) + stream('t', 400)[7 * i % 300:7 * i % 300 + 20 + i % 9] for i in range(60))",
     "aece9ee04f148c744a21a6f27395e9fc18c251156ba674802686c987a3ebf43c",
     ("a match that overlaps what it writes", "compressed block", "frame", "lengths: a table of its own",
      "literals of one byte repeated", "matches: a table of its own", "offsets: a table of its own",
      "raw block", "the last offset again", "the offset before last", "the third offset back",),
     (
        "KLUv/QBogAwAb4jAdoAE52CGjgB8D7ynF40LeEL55I64o6/Nk15okcs580ZD8YZ1Pd7ItP5tzfvQbi8l+iZwRxZ6RzyZriFH4DL9GiZe"
        "hQpWoqNoFiAe1ZRkUiZ+NfGZZwRKRtHCjNJHJ6nKjFltyDblLEfKydiLUO1nHY41ZD2IkP+60gVN7lQb26P3cfO/tMVHvNSkNzfcs0qm"
        "R+YeCDRSbRnL5+Ggj+FnHCNwq+9bHSDV/JvsJy0COSYaptbtPrEIfMKS3mXFj17BuVQ2+yxNqSxd9Xn/8nWz3sfITupJ8Ht5Pt4XTUOw"
        "NmSUuY2kBh9Nr3AIFeEsFvxO2ZF5t2r/VE0HcKR7BeUw3DFt8ARN7mU1BInopKivbp4SsRGL6wKW7Vh4DuibYd9bQfr9L+zEyvo+12Vh"
        "TSG5zdnVWGZXCpJF5cDPAGKAG1sjccjNV6UJSEoKaBYutUVAX6xIsBdjh4BMU05dMYRwsPnZh8YxQZ0BKpJEpSc/UEx8fL5HHDTqsmuw"
        "jW4vKMXYuNNbgAUGrE5R179AMDUFANUOeESoUEqA7g4giAhISOsBMRBE+C8555xzd8o0yShmhn5GTxqE3h0znrE8ZIRjRiuzNzMMmuCZ"
        "pTmGs1+WBkWq+/HRWVZNAcx2K8m7jxBEDdlSyDyMQ2GRYLB/MPtxPgj+G7UdOR1fTtnFUOmeeSwhdPe/+Dl40YZcokfRHwHrc7DwpKEQ"
        "SOzwIXEi5fYcNFhZ93d9SNzh5yvco2sJTk5xQ5Hl8Ew="
     )),
    ("pieces of noise, nothing between, level 9", "stream('u', 400) + b''.join(stream('u', 400)[11 * i % 300:11 * i % 300 + 12 + i % 23] for i in range(90))",
     "a4fec2f179b142cd2d37621741d79a7cd3287f29f80fe518d259a60714a27e20",
     ("compressed block", "frame", "lengths: one code", "literals as they are",
      "matches: a table of its own", "offsets: a table of its own", "raw block",),
     (
        "KLUv/QBggAwAaP1/uDHhaxEq4NBHoBGH8I8Y1XpETFQuAKTS+st3XhUn3A2fZhM6A7cA2kdbMB8Jl0rCEHBA/4GonP50cpSpHoti7Lji"
        "klWo1XZaDRPBidCYtsvRKGWAUti8zAG+5Dyd0Mp1rivN+uFn8B5FEtxmozfX39lA8Q5iwSp6UCEgA8h7g0oADBOLUwzE+SrwKgccrNEz"
        "ouso7ffWkJ6siIx1jMZJIsh7GKH3OOz5MHQsO2pXBkL1thkBgY13ijLw0TL/XvfUTauJEuhs1uDSZyoLFuVNvP/MlEzPnuT3efI1JCCk"
        "5LJSs3WEDggbSZl2EYkw82VrdlHaQ46goAOV95cXLmYUQ42HAj0IPk+0YocgjKLNgtFaqSXXTXCpzwiRVWkBfvyvgVqrQ2x8cEdQV5g3"
        "0BtvpbhC96JoWjGm7z+LBgBYWYpCKvOZHCVWpOkR4YB4hy7OdXZ+7xRjVnbHFpkyXzYm6i/6GyVNG0j0d6eK8qJ8IQg+PUQL3QG3p6uP"
        "w6VdFO0kvmgmClOA+AHHWkLU210GAABaaAAQRgRN4gcRvARBkEEIIYQQQoaIiNslSYrIjj/C2bGxjehl7ONF3BVF3XPagNeU6u6LyQzT"
        "BqMTJMOzwyACNVGmAMSrvmi5U7TGV5xVsWm96Men7iYRJq4yUJICyRcyB3r8XHuEZHp2GkShps4UgGbVBS1lisT4gbMhtqiX+HjQXSBC"
        "wBUEClAA8PvP9x56V7wwlq+Vo0pEpZgCIFX1RMuUojQ+4iyKDekFPf67u0V4XE2gPAW23zZfeahbUcPOXibHckhpNgmU"
     )),
]


def built(recipe):
    return eval(recipe, {"stream": stream, "words": words, "skewed": skewed, "far": far})   # noqa: S307 (recipes are this file's own)


def decoded(blob, **kw):
    """The bytes, or the error's class and words."""
    try:
        return Z.decompress(blob, **kw)
    except Z.ZstdError as e:
        return ("ZstdError", str(e))
    except Exception as e:                           # noqa: BLE001
        return (type(e).__name__, str(e))


# =============================================================================
# 0. THE PIECES THAT HAVE KNOWN ANSWERS
# =============================================================================
check("XXH64 of nothing, of 'a' and of 'abc' are the published values",
      [Z.xxh64(b""), Z.xxh64(b"a"), Z.xxh64(b"abc")], [0xEF46DB3751D8E999, 0xD24EC4F1A98C6E5B, 0x44BC2CF5AD770999])
check("  and past one 32-byte stripe, with a tail of every length, it matches the frames' own checksums below",
      len({Z.xxh64(stream("x", n)) for n in range(0, 80)}), 80)
check("the predefined distributions add up to their tables: 64 states for lengths and matches, 32 for offsets",
      [sum(abs(p) for p in d) for d, _log, _max, _n in Z._KINDS], [64, 32, 64])
check("  and have one entry for each code there is: 36 lengths, 32 offsets (29 predefined), 53 matches",
      [(len(d), n) for d, _log, _max, n in Z._KINDS], [(36, 36), (29, 32), (53, 53)])
check("the tables of base values end where the format says: a length of 65536 and a match of 65539, 16 more bits each",
      (Z._LL_BASE[-1], Z._LL_BITS[-1], len(Z._LL_BASE), Z._ML_BASE[-1], Z._ML_BITS[-1], len(Z._ML_BASE)),
      (65536, 16, 36, 65539, 16, 53))

# =============================================================================
# 1. PINNED STREAMS FROM THE REAL LIBRARY
# =============================================================================
used = {}
BLOBS = {}
for name, recipe, digest, features, b64 in VECTORS:
    blob = base64.b64decode("".join(b64))
    want = built(recipe)
    BLOBS[name] = (blob, want)
    seen = {}
    got = decoded(blob, seen=seen)
    check(f"{name}: {len(blob)} bytes decode to the {len(want)} the recipe builds",
          got if got != want else "the same", "the same")
    check("  the recipe still builds what was compressed", hashlib.sha256(want).hexdigest(), digest)
    check("  and decoding it used what this stream was chosen for", sorted(set(features) - set(seen)), [])
    for k in seen:
        used[k] = used.get(k, 0) + seen[k]
check("EVERY PART OF THE DECODER HAS A STREAM THROUGH IT: the thirty-one things it can report using were all used",
      sorted(set(EVERYTHING) - set(used)), [])
check("  and it reports nothing this list does not have (a new part needs a stream of its own)",
      sorted(set(used) - set(EVERYTHING)), [])
_src = (HERE / "zstd_min.py").read_text(encoding="utf-8")
check("  the list is the decoder's: each entry is written in zstd_min.py",
      [k for k in EVERYTHING if k.split(": ")[-1] not in _src], [])
check("the streams are the kinds asked for: one starts further back than a block is long, one is two frames",
      (len(BLOBS["far match, level 19"][1]) > 200000, decoded(BLOBS["two frames and one to skip"][0])
       == words("r", 700) + skewed("s", 900)), (True, True))

# =============================================================================
# 2. DAMAGE
# =============================================================================
ONE_FRAME = [n for n in BLOBS if n != "two frames and one to skip"]
bad = []
cuts = 0
for name in ONE_FRAME:
    blob, want = BLOBS[name]
    step = 1 if len(blob) <= 1100 else max(1, len(blob) // 400)
    for k in list(range(0, len(blob), step)) + list(range(max(0, len(blob) - 40), len(blob))):
        cuts += 1
        r = decoded(blob[:k])
        if not (isinstance(r, tuple) and r[0] == "ZstdError"):
            bad.append((name, k, r if isinstance(r, tuple) else f"{len(r)} bytes"))
check(f"CUT SHORT anywhere ({cuts} places across {len(ONE_FRAME)} streams), a stream is refused: never part of the data, "
      f"never another error", bad[:3], [])
check("  the words say what happened", decoded(BLOBS["words 300, level 3 sum"][0][:50]),
      ("ZstdError", "the data ends partway through"))

flips = other = wrong = 0
bad = []
t0 = time.time()
for name in ONE_FRAME:
    blob, want = BLOBS[name]
    picks = stream("flip:" + name, 240)
    for i in range(0, len(picks), 3):
        at = int.from_bytes(picks[i:i + 2], "big") % len(blob)
        b = bytearray(blob)
        b[at] ^= 1 << (picks[i + 2] % 8)
        flips += 1
        r = decoded(bytes(b), limit=4_000_000)
        if isinstance(r, tuple) and r[0] != "ZstdError":
            bad.append((name, at, r))
        elif not isinstance(r, tuple) and r != want:
            wrong += 1
check(f"ONE BIT CHANGED ({flips} changes): refused, or decoded; never any other error, and never without end",
      (bad[:3], time.time() - t0 < 120), ([], True))
blob, want = BLOBS["words 300, level 3 sum"]
slipped, same = [], 0
for at in range(len(blob)):
    for bit in range(8):
        b = bytearray(blob)
        b[at] ^= 1 << bit
        r = decoded(bytes(b))
        if isinstance(r, tuple):
            if r[0] != "ZstdError":
                slipped.append((at, bit, r))
        elif r == want:
            same += 1                                # a bit the format does not use
        else:
            slipped.append((at, bit, f"{len(r)} other bytes"))
check(f"WITH A CHECKSUM IN THE FRAME, none of the {len(blob) * 8} single-bit changes decodes to anything but the data: "
      f"each is refused, or changed a bit the format does not use", slipped[:5], [])
check("  and nearly all are refused: the bits that change nothing are a handful", 0 < same < 24)


def changed(blob, at, bit=None, add=0):
    b = bytearray(blob)
    b[at] = (b[at] ^ (1 << bit)) if bit is not None else (b[at] + add)
    return decoded(bytes(b))


check("  a change that still decodes, to other bytes, is refused by the checksum, in those words",
      changed(blob, 110, 4), ("ZstdError", "the data does not match its own checksum"))
# This stream is one block: its literals' header is at byte 10 (one Huffman
# stream of 154 bytes from 98), the tree is described from byte 13.
check("  literals that do not come to the size their header gives are refused: the header says 155, the stream holds 154",
      changed(blob, 10, add=0x10), ("ZstdError", "a block's literals are not the size its header gives"))
check("  a Huffman stream that ends between two symbols is refused",
      changed(blob, 36, 1), ("ZstdError", "a Huffman stream does not end where it should"))
check("  and so is a tree whose description is damaged", changed(blob, 20, 0)[0], "ZstdError")

# =============================================================================
# 3. WHAT IT REFUSES, AND SAYS
# =============================================================================
check("nothing at all, text, and a gzip file are not Zstandard data, and are called that",
      [decoded(b""), decoded(b"hello, world"), decoded(b"\x1f\x8b\x08\x00" + b"\0" * 20)],
      [("ZstdError", "this is not Zstandard data")] * 3)
check("a frame that needs a dictionary says a dictionary is what is missing",
      decoded(b"\x28\xb5\x2f\xfd" + bytes([0x21, 7, 1]) + b"\x09\x00\x00a"),
      ("ZstdError", "the data was compressed with a dictionary, which is not here"))
check("a header bit the format reserves is refused",
      decoded(b"\x28\xb5\x2f\xfd" + bytes([0x28, 1]) + b"\x09\x00\x00a"),
      ("ZstdError", "the frame header uses a bit the format reserves"))
check("a block of the kind that does not exist, and a block longer than a block may be, are refused as that",
      [decoded(b"\x28\xb5\x2f\xfd" + bytes([0x20, 1]) + b"\x0f\x00\x00a"),
       decoded(b"\x28\xb5\x2f\xfd" + bytes([0x00, 0x00]) + (((200000 << 3) | 3).to_bytes(3, "little")) + b"a")],
      [("ZstdError", "a block is of a kind or a size the format does not allow")] * 2)
check("the smallest frame there is, one raw block of one byte, decodes",
      decoded(b"\x28\xb5\x2f\xfd" + bytes([0x20, 1]) + b"\x09\x00\x00a"), b"a")
check("a header that promises more than the blocks hold is refused: the size it gives is checked",
      decoded(b"\x28\xb5\x2f\xfd" + bytes([0x20, 2]) + b"\x09\x00\x00a"),
      ("ZstdError", "the data does not decompress to the size its header gives"))
blob, want = BLOBS["zeros 300k, level 3"]
check("A LIMIT IS A LIMIT: thirty bytes that decode to 300,000 are refused at a limit below that, and read at it",
      (decoded(blob, limit=299_999), decoded(blob, limit=300_000) == want),
      (("ZstdError", "the data decompresses to more than the 299999 bytes allowed"), True))
bomb = b"\x28\xb5\x2f\xfd" + bytes([0x00, 0x58]) + (((131072 << 3) | 2).to_bytes(3, "little") + b"\0") * 4000 + b"\x01\x00\x00"
t0 = time.time()
r = decoded(bomb, limit=1_000_000)
check("  and a file built to expand without end stops at the limit, at once",
      (r[0], time.time() - t0 < 5), ("ZstdError", True))
two = BLOBS["two frames and one to skip"][0]
check("frames one after another are one stream, and bytes after the last frame that are not a frame are refused",
      (decoded(two + BLOBS["one byte, level 3"][0]) == BLOBS["two frames and one to skip"][1] + b"a",
       decoded(two + b"tail")[0]), (True, "ZstdError"))

# =============================================================================
# 3b. FRAMES WRITTEN BY HAND
#
# The real library's compressor does not write every stream the format
# allows, and writes none that are wrong in one chosen place. These are
# written out byte by byte. Each was given to the real library when this
# file was written (python-zstandard 0.26.0): it decodes the three that are
# valid to the same bytes, and refuses each of the others.
# =============================================================================
HEAD = bytes.fromhex("28b52ffd0058")                  # a frame with no size, no checksum, no dictionary


def block(content, kind=2, last=1):
    return ((len(content) << 3) | (kind << 1) | last).to_bytes(3, "little") + content


def cblock(hexes, last=1):
    """A compressed block, from its bytes written out in hex."""
    return block(bytes.fromhex(hexes.replace(" ", "")), 2, last)


ABCD = block(b"abcd", kind=0, last=0)                 # four bytes for a match to reach back into


def by_hand(n):
    """What n sequences of "no literals, a match of 3, the offset before
    last" make after 'abcd', worked out a byte at a time."""
    out = bytearray(b"abcd")
    rep = [1, 4, 8]
    for _ in range(n):
        off = rep[1]
        rep[1], rep[0] = rep[0], off
        for _ in range(3):
            out.append(out[-off])
    return bytes(out)


_many = decoded(HEAD + ABCD + cblock("00 ff0000 54 000000 01"))
check("32,512 SEQUENCES IN ONE BLOCK (the count takes three bytes), every table one code, no bits in the stream at all: "
      "decoded to what working it out a byte at a time gives",
      (len(_many), _many == by_hand(32512), hashlib.sha256(by_hand(32512)).hexdigest()[:16]),
      (97540, True, "a4dcd0edefd41c58"))
check("  one sequence the same way is 'abcd' and its first three bytes again",
      decoded(HEAD + ABCD + cblock("00 01 54 000000 01")), b"abcdabc")
check("  and a block with literals and no sequences is its literals", decoded(HEAD + cblock("107879 00")), b"xy")
for what, frame, words_ in (
    ("a table of one code that names a code there is none of", HEAD + ABCD + cblock("00 01 54 002800 01"),
     "a sequence table names a code that does not exist"),
    ("a match that starts before the data does", HEAD + cblock("00 01 54 000000 01"),
     "a match reaches back before the start of the data"),
    ("a match at a distance of nothing", HEAD + ABCD + cblock("00 01 54 000100 03"), "a match has no distance"),
    ("a sequence that copies five literals from a block that has two", HEAD + ABCD + cblock("107879 01 54 050000 01"),
     "a block copies more literals than it has"),
    ("sequences that leave bits unread", HEAD + ABCD + cblock("00 01 54 000000 80"),
     "a block's sequences do not end where they should"),
    ("a block with no sequences and a byte left over", HEAD + cblock("107879 00 00"),
     "a block with no sequences has bytes left over"),
    ("a sequence mode that does not exist", HEAD + ABCD + cblock("00 01 55 000000 01"),
     "a block uses a sequence mode that does not exist"),
    ("Huffman weights that make no tree", HEAD + cblock("12c000 8131 01 00"), "a Huffman tree's weights do not make a tree"),
    ("a Huffman tree thirteen bits deep", HEAD + cblock("12c000 80d0 01 00"), "a Huffman tree's weights do not make a tree"),
    ("a table more precise than the format allows", HEAD + ABCD + cblock("00 01 94 05 0000 0000 01"),
     "a table is more precise than the format allows"),
    ("a table whose description runs out before it adds up", HEAD + ABCD + cblock("00 01 94 04" + "00" * 42 + "01"),
     "a table's description does not add up"),
):
    check(f"REFUSED, in words: {what}", decoded(frame), ("ZstdError", words_))
# ---- every length code there is, one frame each ------------------------------
# The two tables of lengths are 89 rows typed in from the format's text. A
# wrong row decodes wrongly only for a match or a run of literals of that
# one size, which no handful of real streams is sure to hold. So: one frame
# for each row, against a second copy of the tables typed in again here, and
# a decoder of these frames written out the long way.
LL2 = [(i, 0) for i in range(16)] + [(16, 1), (18, 1), (20, 1), (22, 1), (24, 2), (28, 2), (32, 3), (40, 3), (48, 4),
       (64, 6), (128, 7), (256, 8), (512, 9), (1024, 10), (2048, 11), (4096, 12), (8192, 13), (16384, 14), (32768, 15),
       (65536, 16)]
ML2 = [(i + 3, 0) for i in range(32)] + [(35, 1), (37, 1), (39, 1), (41, 1), (43, 2), (47, 2), (51, 3), (59, 3), (67, 4),
       (83, 4), (99, 5), (131, 7), (259, 8), (515, 9), (1027, 10), (2051, 11), (4099, 12), (8195, 13), (16387, 14),
       (32771, 15), (65539, 16)]


def bits_stream(fields):
    """[(value, width)] in the order they are read, as a stream read from its top."""
    v, n = 1, 0
    for value, width in fields:
        v, n = (v << width) | value, n + width
    return v.to_bytes(n // 8 + 1, "little")


def one_code_frame(prefix, literals, ll_code, of_code, ml_code, steps):
    """A raw block `prefix`, then one compressed block in which every table
    is one code; steps = [(offset bits, match bits, literal bits)], one a
    sequence. `literals` is bytes, or (byte, count) for one byte repeated."""
    if isinstance(literals, tuple):
        lit = ((literals[1] << 4) | 0x0c | 1).to_bytes(3, "little") + bytes([literals[0]])
    elif len(literals) < 32:
        lit = bytes([len(literals) << 3]) + literals
    else:
        lit = ((len(literals) << 4) | 0x0c).to_bytes(3, "little") + literals
    fields = []
    for ofb, mlb, llb in steps:
        fields += [(ofb, of_code), (mlb, ML2[ml_code][1]), (llb, LL2[ll_code][1])]
    body = lit + bytes([len(steps), 0x54, ll_code, of_code, ml_code]) + bits_stream(fields)
    return HEAD + block(prefix, 0, 0) + block(body)


def the_long_way(prefix, literals, ll_code, of_code, ml_code, steps):
    out = bytearray(prefix)
    lits = bytes([literals[0]]) * literals[1] if isinstance(literals, tuple) else literals
    rep, at = [1, 4, 8], 0
    for ofb, mlb, llb in steps:
        ll, ml, ofv = LL2[ll_code][0] + llb, ML2[ml_code][0] + mlb, (1 << of_code) + ofb
        if ofv > 3:
            off = ofv - 3
            rep = [off, rep[0], rep[1]]
        else:
            which = ofv - 1 + (1 if ll == 0 else 0)
            if which == 0:
                off = rep[0]
            elif which == 1:
                off, rep = rep[1], [rep[1], rep[0], rep[2]]
            elif which == 2:
                off, rep = rep[2], [rep[2], rep[0], rep[1]]
            else:
                off, rep = rep[0] - 1, [rep[0] - 1, rep[0], rep[1]]
        out += lits[at:at + ll]
        at += ll
        for _ in range(ml):
            out.append(out[-off])
    return bytes(out + lits[at:])


def agrees(*args):
    return decoded(one_code_frame(*args)) == the_long_way(*args)


check("the second copy of the tables is the decoder's, row for row (a difference is a typing error in one of them)",
      (LL2 == list(zip(Z._LL_BASE, Z._LL_BITS)), ML2 == list(zip(Z._ML_BASE, Z._ML_BITS))), (True, True))
check("EVERY MATCH-LENGTH CODE, 53 of them, each in a frame of its own with its extra bits set: the match is that long",
      [c for c in range(53) if not agrees(b"abcd", b"", 0, 0, c, [(0, (1 << ML2[c][1]) * 2 // 3, 0)])], [])
check("EVERY LITERAL-LENGTH CODE, 36 of them, the same way: that many literals, then the match",
      [c for c in range(36) if not agrees(b"abcd", (0x71, LL2[c][0] + (1 << LL2[c][1]) * 2 // 3), c, 0, 0,
                                          [(0, 0, (1 << LL2[c][1]) * 2 // 3)])], [])
check("  a frame of this kind is what it looks like: code 37 with two more is a match of 49",
      decoded(bytes.fromhex("28b52ffd0058200000616263643d000000015400002506")), (b"abcd" * 14)[:53])
_w1 = [(1, 0, 0), (1, 0, 0), (0, 0, 0), (1, 0, 0), (0, 0, 0), (0, 0, 0), (1, 0, 0), (1, 0, 0), (1, 0, 0), (0, 0, 0)]
_w2 = [(0, 0, 0), (0, 0, 0), (1, 0, 0), (0, 0, 0), (1, 0, 0), (0, 0, 0), (0, 0, 0), (1, 0, 0)]
check("THE LAST THREE OFFSETS, WALKED: ten sequences that each reuse the one before last or the third back, with a "
      "literal between", (agrees(b"abcdefghijkl", bytes(range(0x30, 0x3a)), 1, 1, 0, _w1),
                          the_long_way(b"abcdefghijkl", bytes(range(0x30, 0x3a)), 1, 1, 0, _w1)),
      (True, b"abcdefghijkl0fgh1fgh2fgh33334fgh55556555755588889555"))
check("  eight with no literal between, where the choices are the third back and the last less one",
      (agrees(b"abcdefghijkl", b"", 0, 1, 0, _w2), the_long_way(b"abcdefghijkl", b"", 0, 1, 0, _w2)),
      (True, b"abcdefghijklefglefleffglflefleglfefl"))
check("  and four offsets given outright, each pushing the others back",
      (agrees(b"abcdefghijklmnop", b"WXYZ", 1, 3, 2, [(5, 0, 0), (2, 0, 0), (7, 0, 0), (0, 0, 0)]),
       the_long_way(b"abcdefghijklmnop", b"WXYZ", 1, 3, 2, [(5, 0, 0), (2, 0, 0), (7, 0, 0), (0, 0, 0)])),
      (True, b"abcdefghijklmnopWhijklXWhijkYhijklZijklZ"))
for what, frame, words_ in (
    ("three matches of 65,539 bytes in one block, more than a block may hold",
     HEAD + ABCD + block(bytes.fromhex("000354000034") + bits_stream([(0, 16)] * 3)),
     "a block decodes to more than a block may hold"),
    ("a sequence table reused before any was given", HEAD + ABCD + cblock("00 01 d4 0000 01"),
     "a block reuses a sequence table that was never given"),
    ("a Huffman tree reused before any was given", HEAD + cblock("134000 01 00"),
     "a block reuses a Huffman tree that was never given"),
):
    check(f"REFUSED, in words: {what}", decoded(frame), ("ZstdError", words_))
t0 = time.time()
r = decoded(HEAD + cblock("12c001 05 f003 000001 01 00"))
check("A TABLE THAT WOULD NEVER RUN OUT (its states read no bits) is refused at once, not followed for ever",
      (r, time.time() - t0 < 5), (("ZstdError", "a Huffman tree has more symbols than there are bytes"), True))

# =============================================================================
# 4. FROM A SHELL
#
# main() is called here in this process, with its output caught: what
# `python3 zstd_min.py FILE` does, without this suite needing a child
# process to see it.
# =============================================================================
def from_a_shell(path):
    out, err, keep = io.BytesIO(), io.StringIO(), sys.stdout
    wrap = io.TextIOWrapper(out, encoding="utf-8", write_through=True)
    sys.stdout = wrap
    try:
        with contextlib.redirect_stderr(err):
            rc = Z.main([str(path)])
    finally:
        sys.stdout = keep
    wrap.flush()
    wrote = out.getvalue()
    wrap.detach()                                    # or closing the wrapper closes what it wrote into
    return rc, wrote, err.getvalue().strip()


with tempfile.TemporaryDirectory(prefix="zstd-min-") as d:
    p = pathlib.Path(d) / "words.zst"
    p.write_bytes(BLOBS["words 30k, level 19 pieces"][0])
    rc, out, err = from_a_shell(p)
    check("python3 zstd_min.py FILE writes the data and answers 0",
          (rc, out == BLOBS["words 30k, level 19 pieces"][1], err), (0, True, ""))
    p.write_bytes(b"not zstd")
    check("  on a file that is not zstd it writes nothing, says why, and answers 1",
          from_a_shell(p), (1, b"", "zstd_min: this is not Zstandard data"))
    check("  on a file that is not there it says so and answers 1",
          (lambda r: (r[0], r[1], r[2].startswith("zstd_min: ")))(from_a_shell(pathlib.Path(d) / "absent.zst")),
          (1, b"", True))


def usage(args):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        rc = Z.main(args)
    return rc, err.getvalue().strip()


check("  and with no file named, with two, or with --help, it says how it is used and answers 2",
      [usage(a) for a in ([], ["--help"], ["a", "b"])], [(2, "usage: python3 zstd_min.py FILE.zst > FILE")] * 3)

# =============================================================================
# 5. THE REAL LIBRARY, WHERE THIS PYTHON HAS ONE
# =============================================================================
real = None
try:
    from compression import zstd as _cz           # Python 3.14
    real = ("Python's own compression.zstd", lambda data, level: _cz.compress(data, level=level))
except ImportError:
    try:
        import zstandard as _zs
        real = (f"zstandard {_zs.__version__}", lambda data, level: _zs.ZstdCompressor(level=level).compress(data))
    except ImportError:
        pass
if real is None:
    print("  --  NOT RUN: this Python has no zstd library to compare against (none in the standard library before 3.14, "
          "and the zstandard package is not installed). The pinned streams above are what was checked.")
else:
    n = miss = 0
    for seed in range(40):
        for make in (lambda s: words(s, 50 + 997 * (seed % 9)), lambda s: skewed(s, 20 + 613 * (seed % 11), 3 + 7 * (seed % 30)),
                     lambda s: stream(s, 5 * seed) + words(s, 900) + stream(s, 5 * seed) + b"\0" * (37 * seed),
                     lambda s: (words(s, 11 + seed) * 50)[:1500 + 31 * seed]):
            data = make(f"real:{seed}")
            for level in (1, 3, 9, 19):
                n += 1
                if decoded(real[1](data, level)) != data:
                    miss += 1
    check(f"AGAINST {real[0]}: {n} fresh streams at four levels all come back exactly", miss, 0)

if len(RAN) < FLOOR:
    fails.append(f"only {len(RAN)} checks ran; this suite has at least {FLOOR}")
if fails:
    print("failed:", fails)
print(f"ALL ZSTD_MIN TESTS PASS ({len(RAN)} checks)" if not fails else f"FAIL: {len(fails)}")
sys.exit(1 if fails else 0)
