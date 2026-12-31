#!/usr/bin/env python3
# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
zstd_min.py — reads a Zstandard file with nothing installed (Codex compresses its older logs).

Codex compresses a session log nobody has touched for a while
(rollout-….jsonl.zst). Python reads zstd on its own only from 3.14 on; before
that it takes the `zstandard` package, which this project does not depend
on. So on the Python most people have, the reader named most of a person's
Codex history as files it could not read: 14 of the 17 real sessions it was
first run on (24 December 2026). They were read then only because the
package had been installed by hand on the machine doing the reading.

This is the decoder for that case: the Zstandard frame format (RFC 8878),
decompression only, in plain Python. session_reader uses whatever faster decoder
the Python has first, and this last.

    import zstd_min
    data = zstd_min.decompress(open(path, "rb").read())

What it reads: any number of frames one after another, skippable frames,
raw, run-length and compressed blocks, every literals and sequence mode,
repeated offsets, and the content checksum, which is verified when the
frame carries one.

What it does not: a frame that needs a dictionary (it says so), and
compression. It is slow next to the C library: measured at about 5 MB of
JSON text a second, and about 1.5 MB where the data is nearly all literals
(Python 3.13, one core). That is why it comes last.

It never guesses. Input that is not zstd, ends early, or does not decode to
what its own header promises raises ZstdError; nothing partial is returned.
`limit` stops the work once the output passes that many bytes and raises,
so a small file cannot be made to cost unbounded memory or time.

    python3 zstd_min.py FILE.zst > FILE       # the same thing, from a shell
"""

from __future__ import annotations

import struct
import sys

MAGIC = 0xFD2FB528
BLOCK_MAX = 128 * 1024          # no block regenerates more than this (RFC 8878 3.1.1.2.4)
_M64 = (1 << 64) - 1


class ZstdError(ValueError):
    """The input is not a Zstandard stream this can read, with why."""


# ---- the content checksum: XXH64, seed 0, low 32 bits ------------------------

_P1, _P2, _P3 = 11400714785074694791, 14029467366897019727, 1609587929392839161
_P4, _P5 = 9650029242287828579, 2870177450012600261


def _rotl(x: int, r: int) -> int:
    return ((x << r) | (x >> (64 - r))) & _M64


def _round(acc: int, lane: int) -> int:
    return (_rotl((acc + lane * _P2) & _M64, 31) * _P1) & _M64


def xxh64(data, seed: int = 0) -> int:
    """XXH64 of `data`, as an integer."""
    data = bytes(data)
    n = len(data)
    p = n - n % 32 if n >= 32 else 0
    if n >= 32:
        v1, v2, v3, v4 = (seed + _P1 + _P2) & _M64, (seed + _P2) & _M64, seed & _M64, (seed - _P1) & _M64
        for a, b, c, d in struct.iter_unpack("<QQQQ", data[:p]):
            v1, v2, v3, v4 = _round(v1, a), _round(v2, b), _round(v3, c), _round(v4, d)
        h = (_rotl(v1, 1) + _rotl(v2, 7) + _rotl(v3, 12) + _rotl(v4, 18)) & _M64
        for v in (v1, v2, v3, v4):
            h = ((h ^ _round(0, v)) * _P1 + _P4) & _M64
    else:
        h = (seed + _P5) & _M64
    h = (h + n) & _M64
    while p + 8 <= n:
        h = (_rotl(h ^ _round(0, int.from_bytes(data[p:p + 8], "little")), 27) * _P1 + _P4) & _M64
        p += 8
    if p + 4 <= n:
        h = (_rotl(h ^ ((int.from_bytes(data[p:p + 4], "little") * _P1) & _M64), 23) * _P2 + _P3) & _M64
        p += 4
    while p < n:
        h = (_rotl(h ^ ((data[p] * _P5) & _M64), 11) * _P1) & _M64
        p += 1
    h ^= h >> 33
    h = (h * _P2) & _M64
    h ^= h >> 29
    h = (h * _P3) & _M64
    return h ^ (h >> 32)


# ---- the code tables (RFC 8878 3.1.1.3.2.1.1) ---------------------------------

_LL_BASE = tuple(range(16)) + (16, 18, 20, 22, 24, 28, 32, 40, 48, 64, 128, 256, 512, 1024, 2048, 4096, 8192,
                               16384, 32768, 65536)
_LL_BITS = (0,) * 16 + (1, 1, 1, 1, 2, 2, 3, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)
_ML_BASE = tuple(range(3, 35)) + (35, 37, 39, 41, 43, 47, 51, 59, 67, 83, 99, 131, 259, 515, 1027, 2051, 4099,
                                  8195, 16387, 32771, 65539)
_ML_BITS = (0,) * 32 + (1, 1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)
# the distributions used when a block says "predefined" (3.1.1.3.2.2)
_LL_DEFAULT = (4, 3) + (2,) * 11 + (1, 1, 1) + (2,) * 9 + (3, 2) + (1,) * 5 + (-1,) * 4
_ML_DEFAULT = (1, 4, 3) + (2,) * 6 + (1,) * 37 + (-1,) * 7
_OF_DEFAULT = (1,) * 6 + (2,) * 3 + (1,) * 15 + (-1,) * 5
# for each of literal lengths, offsets, match lengths:
# (default distribution, its accuracy, the highest accuracy allowed, how many codes there are)
_KINDS = ((_LL_DEFAULT, 6, 9, 36), (_OF_DEFAULT, 5, 8, 32), (_ML_DEFAULT, 6, 9, 53))


# ---- FSE ----------------------------------------------------------------------

def _fse_header(data: bytes, pos: int, end: int, max_log: int, max_syms: int) -> tuple:
    """(distribution, accuracy, where it ends) of an FSE table written at
    `pos`: read forwards, lowest bit first."""
    bit = 0

    def take(n: int) -> int:
        nonlocal pos, bit
        v = (int.from_bytes(data[pos:pos + 4], "little") >> bit) & ((1 << n) - 1)
        bit += n
        pos += bit >> 3
        bit &= 7
        return v

    log = take(4) + 5
    if log > max_log:
        raise ZstdError("a table is more precise than the format allows")
    remaining = 1 << log
    norm = []
    while remaining > 0 and len(norm) < max_syms:
        bits = (remaining + 1).bit_length()
        val = take(bits)
        lower = (1 << (bits - 1)) - 1
        threshold = (1 << bits) - 1 - (remaining + 1)
        if (val & lower) < threshold:
            # the value fits in one bit fewer: hand the last bit back
            if bit:
                bit -= 1
            else:
                pos, bit = pos - 1, 7
            val &= lower
        elif val > lower:
            val -= threshold
        p = val - 1
        remaining -= -p if p < 0 else p
        norm.append(p)
        if p == 0:
            while True:
                rep = take(2)
                norm.extend([0] * rep)
                if rep != 3:
                    break
    if bit:
        pos += 1
    if remaining != 0 or len(norm) > max_syms or pos > end:
        raise ZstdError("a table's description does not add up")
    return norm, log, pos


def _fse_table(norm, log: int) -> tuple:
    """The decoding table for a distribution: (symbol, bits to read, base of
    the next state) for each state, and the accuracy."""
    size = 1 << log
    syms = [0] * size
    nxt = [0] * len(norm)
    high = size
    for s, p in enumerate(norm):
        if p == -1:                                  # "less than one": one state, at the top
            high -= 1
            syms[high] = s
            nxt[s] = 1
    step, mask, pos = (size >> 1) + (size >> 3) + 3, size - 1, 0
    for s, p in enumerate(norm):
        if p <= 0:
            continue
        nxt[s] = p
        for _ in range(p):
            syms[pos] = s
            pos = (pos + step) & mask
            while pos >= high:
                pos = (pos + step) & mask
    nb, base = [0] * size, [0] * size
    for i in range(size):
        s = syms[i]
        n = nxt[s]
        nxt[s] = n + 1
        b = log - (n.bit_length() - 1)
        nb[i] = b
        base[i] = (n << b) - size
    return syms, nb, base, log


def _backwards(data: bytes, start: int, end: int) -> tuple:
    """A stream that is read from its end: (buffer, bit position to read
    down from). The last byte's highest set bit marks where the stream
    stops. Eight zero bytes are put below it, because the format lets the
    last reads run a few bits past the beginning and read zeros."""
    if end <= start:
        raise ZstdError("a bit stream is empty")
    last = data[end - 1]
    if last == 0:
        raise ZstdError("a bit stream has no end mark")
    return b"\0" * 8 + data[start:end], 64 + (end - start) * 8 - (9 - last.bit_length())


# ---- literals: Huffman --------------------------------------------------------

def _huf_table(weights: list) -> tuple:
    """(symbol for each state, bits for each state, table accuracy) from
    the weights of every symbol but the last, whose weight is whatever
    completes the tree."""
    total = sum(1 << (w - 1) for w in weights if w > 0)
    if total == 0:
        raise ZstdError("a Huffman tree has no symbols")
    max_bits = total.bit_length()
    if max_bits > 12:                                # 11 is the most an encoder may use; 12 is what zstd itself still reads
        raise ZstdError("a Huffman tree's weights do not make a tree")
    # the last weight is the largest that fits in what is left; if what is
    # left is not a power of two the codes will not fill the table, and
    # that is caught below
    weights = list(weights) + [((1 << max_bits) - total).bit_length()]
    bits = [max_bits + 1 - w if w > 0 else 0 for w in weights]
    count = [0] * (max_bits + 2)
    for b in bits:
        count[b] += 1
    size = 1 << max_bits
    sym, nb = bytearray(size), bytearray(size)
    idx = [0] * (max_bits + 2)
    for i in range(max_bits, 0, -1):                 # the longest codes sit lowest
        idx[i - 1] = idx[i] + count[i] * (1 << (max_bits - i))
        nb[idx[i]:idx[i - 1]] = bytes([i]) * (idx[i - 1] - idx[i])
    if idx[0] != size:
        raise ZstdError("a Huffman tree's weights do not make a tree")
    for s, b in enumerate(bits):
        if b:
            n = 1 << (max_bits - b)
            sym[idx[b]:idx[b] + n] = bytes([s]) * n
            idx[b] += n
    return bytes(sym), bytes(nb), max_bits


def _huf_read(data: bytes, pos: int, end: int, seen: dict) -> tuple:
    """(table, where the tree's description ends)."""
    head = data[pos]
    pos += 1
    if head >= 128:                                  # the weights themselves, four bits each
        n = head - 127
        if pos + (n + 1) // 2 > end:
            raise ZstdError("a Huffman tree runs past its block")
        weights = [(data[pos + i // 2] >> 4) if i % 2 == 0 else (data[pos + i // 2] & 15) for i in range(n)]
        seen["tree, weights as they are"] = seen.get("tree, weights as they are", 0) + 1
        return _huf_table(weights), pos + (n + 1) // 2
    stop = pos + head                                # the weights, FSE-compressed
    if head == 0 or stop > end:
        raise ZstdError("a Huffman tree runs past its block")
    norm, log, at = _fse_header(data, pos, stop, 6, 256)
    syms, nb, base, log = _fse_table(norm, log)
    buf, off = _backwards(data, at, stop)
    mask = (1 << log) - 1
    off -= log
    s1 = (int.from_bytes(buf[off >> 3:(off >> 3) + 3], "little") >> (off & 7)) & mask
    off -= log
    s2 = (int.from_bytes(buf[off >> 3:(off >> 3) + 3], "little") >> (off & 7)) & mask
    weights = []
    while True:                                      # two states take turns
        weights.append(syms[s1])
        n = nb[s1]
        off -= n
        s1 = base[s1] + ((int.from_bytes(buf[off >> 3:(off >> 3) + 3], "little") >> (off & 7)) & ((1 << n) - 1))
        if off < 64:
            weights.append(syms[s2])
            break
        weights.append(syms[s2])
        n = nb[s2]
        off -= n
        s2 = base[s2] + ((int.from_bytes(buf[off >> 3:(off >> 3) + 3], "little") >> (off & 7)) & ((1 << n) - 1))
        if off < 64:
            weights.append(syms[s1])
            break
        if len(weights) > 255:
            # a table whose states read no bits never runs out of stream; a
            # real tree has at most 255 weights written down
            raise ZstdError("a Huffman tree has more symbols than there are bytes")
    if len(weights) > 255:
        raise ZstdError("a Huffman tree has more symbols than there are bytes")
    seen["tree, weights compressed"] = seen.get("tree, weights compressed", 0) + 1
    return _huf_table(weights), stop


def _huf_stream(data: bytes, start: int, end: int, table: tuple, out: bytearray) -> None:
    """One Huffman stream, decoded onto `out`."""
    sym, nb, max_bits = table
    buf, off = _backwards(data, start, end)
    mask = (1 << max_bits) - 1
    floor = 64 - max_bits
    off -= max_bits
    state = (int.from_bytes(buf[off >> 3:(off >> 3) + 3], "little") >> (off & 7)) & mask
    add = out.append
    frm = int.from_bytes
    while off > floor:
        add(sym[state])
        n = nb[state]
        off -= n
        i = off >> 3
        state = ((state << n) & mask) | ((frm(buf[i:i + 3], "little") >> (off & 7)) & ((1 << n) - 1))
    if off != floor:
        raise ZstdError("a Huffman stream does not end where it should")


def _literals(data: bytes, pos: int, end: int, st: dict) -> tuple:
    """(the block's literals, where the literals section ends)."""
    b0 = data[pos]
    kind, fmt = b0 & 3, (b0 >> 2) & 3
    seen = st["seen"]
    what = ("literals as they are", "literals of one byte repeated", "literals with a tree",
            "literals with the last tree")[kind]
    seen[what] = seen.get(what, 0) + 1
    if kind < 2:                                     # as they are, or one byte repeated
        if fmt in (0, 2):
            size, pos = b0 >> 3, pos + 1
        elif fmt == 1:
            size, pos = (b0 >> 4) | (data[pos + 1] << 4), pos + 2
        else:
            size, pos = (b0 >> 4) | (data[pos + 1] << 4) | (data[pos + 2] << 12), pos + 3
        if size > BLOCK_MAX:
            raise ZstdError("a block's literals are larger than a block may be")
        if kind == 0:
            if pos + size > end:
                raise ZstdError("a block's literals run past the block")
            return data[pos:pos + size], pos + size
        if pos + 1 > end:
            raise ZstdError("a block's literals run past the block")
        return data[pos:pos + 1] * size, pos + 1
    if fmt < 2:                                      # Huffman: with a tree, or the last block's
        v = int.from_bytes(data[pos:pos + 3], "little")
        size, comp, pos, streams = (v >> 4) & 0x3FF, (v >> 14) & 0x3FF, pos + 3, (1 if fmt == 0 else 4)
    elif fmt == 2:
        v = int.from_bytes(data[pos:pos + 4], "little")
        size, comp, pos, streams = (v >> 4) & 0x3FFF, (v >> 18) & 0x3FFF, pos + 4, 4
    else:
        v = int.from_bytes(data[pos:pos + 5], "little")
        size, comp, pos, streams = (v >> 4) & 0x3FFFF, (v >> 22) & 0x3FFFF, pos + 5, 4
    stop = pos + comp
    if size > BLOCK_MAX or stop > end:
        raise ZstdError("a block's literals run past the block")
    if kind == 2:
        st["huf"], pos = _huf_read(data, pos, stop, seen)
    elif st["huf"] is None:
        raise ZstdError("a block reuses a Huffman tree that was never given")
    what = "literals in one stream" if streams == 1 else "literals in four streams"
    seen[what] = seen.get(what, 0) + 1
    out = bytearray()
    if streams == 1:
        _huf_stream(data, pos, stop, st["huf"], out)
    else:
        if stop - pos < 6:
            raise ZstdError("a block's literals run past the block")
        a = pos + 6 + (data[pos] | (data[pos + 1] << 8))
        b = a + (data[pos + 2] | (data[pos + 3] << 8))
        c = b + (data[pos + 4] | (data[pos + 5] << 8))
        if c > stop:
            raise ZstdError("a block's literals run past the block")
        for x, y in ((pos + 6, a), (a, b), (b, c), (c, stop)):
            _huf_stream(data, x, y, st["huf"], out)
    if len(out) != size:
        raise ZstdError("a block's literals are not the size its header gives")
    return bytes(out), stop


# ---- sequences: copy this many literals, then that match ----------------------

def _seq_table(which: int, mode: int, data: bytes, pos: int, end: int, st: dict) -> int:
    default, default_log, max_log, n_codes = _KINDS[which]
    if mode == 0:
        if st["default"][which] is None:
            st["default"][which] = _fse_table(default, default_log)
        st["tables"][which] = st["default"][which]
    elif mode == 1:                                  # one code, every time
        if pos >= end or data[pos] >= n_codes:
            raise ZstdError("a sequence table names a code that does not exist")
        st["tables"][which] = ([data[pos]], [0], [0], 0)
        pos += 1
    elif mode == 2:
        norm, log, pos = _fse_header(data, pos, end, max_log, n_codes)
        st["tables"][which] = _fse_table(norm, log)
    elif st["tables"][which] is None:
        raise ZstdError("a block reuses a sequence table that was never given")
    what = ("lengths", "offsets", "matches")[which] + ": " + (
        "the predefined table", "one code", "a table of its own", "the last table")[mode]
    st["seen"][what] = st["seen"].get(what, 0) + 1
    return pos


def _block(data: bytes, pos: int, end: int, st: dict, out: bytearray) -> None:
    """One compressed block, decoded onto `out`."""
    lits, pos = _literals(data, pos, end, st)
    if pos >= end:
        raise ZstdError("a block has no sequences section")
    n = data[pos]
    pos += 1
    if n >= 255:
        n, pos = data[pos] + (data[pos + 1] << 8) + 0x7F00, pos + 2
    elif n >= 128:
        n, pos = ((n - 128) << 8) + data[pos], pos + 1
    if n == 0:
        if pos != end:
            raise ZstdError("a block with no sequences has bytes left over")
        out += lits
        return
    if pos >= end:
        raise ZstdError("a block's sequences run past the block")
    modes = data[pos]
    pos += 1
    if modes & 3:
        raise ZstdError("a block uses a sequence mode that does not exist")
    for which, shift in ((0, 6), (1, 4), (2, 2)):
        pos = _seq_table(which, (modes >> shift) & 3, data, pos, end, st)
    (lls, llnb, llbase, lllog), (ofs, ofnb, ofbase, oflog), (mls, mlnb, mlbase, mllog) = st["tables"]
    buf, off = _backwards(data, pos, end)
    frm = int.from_bytes

    def take(k: int) -> int:
        nonlocal off
        off -= k
        if off < 0:
            raise ZstdError("a block's sequences run past the block")
        return (frm(buf[off >> 3:(off >> 3) + 8], "little") >> (off & 7)) & ((1 << k) - 1)

    ll_state, of_state, ml_state = take(lllog), take(oflog), take(mllog)
    rep = st["rep"]
    again = [0, 0, 0, 0, 0]                          # how often each kind of repeated offset came up, and an overlap
    at = 0                                           # how far into the literals we are
    for i in range(n):
        of_code, ll_code, ml_code = ofs[of_state], lls[ll_state], mls[ml_state]
        of_value = (1 << of_code) + take(of_code)
        ml = _ML_BASE[ml_code] + take(_ML_BITS[ml_code])
        ll = _LL_BASE[ll_code] + take(_LL_BITS[ll_code])
        if of_value > 3:
            offset = of_value - 3
            rep[2], rep[1], rep[0] = rep[1], rep[0], offset
        else:                                        # one of the last three offsets, again
            idx = of_value - 1 + (1 if ll == 0 else 0)
            again[idx] += 1
            if idx == 0:
                offset = rep[0]
            else:
                offset = rep[idx] if idx < 3 else rep[0] - 1
                if offset == 0:
                    raise ZstdError("a match has no distance")
                if idx > 1:
                    rep[2] = rep[1]
                rep[1], rep[0] = rep[0], offset
        if ll:
            if at + ll > len(lits):
                raise ZstdError("a block copies more literals than it has")
            out += lits[at:at + ll]
            at += ll
        start = len(out) - offset
        if start < 0:
            raise ZstdError("a match reaches back before the start of the data")
        if offset >= ml:
            out += out[start:start + ml]
        else:                                        # it overlaps what it is writing: the bytes repeat
            out += (bytes(out[start:]) * (ml // offset + 1))[:ml]
            again[4] += 1
        if i + 1 < n:
            ll_state = llbase[ll_state] + take(llnb[ll_state])
            ml_state = mlbase[ml_state] + take(mlnb[ml_state])
            of_state = ofbase[of_state] + take(ofnb[of_state])
    if off != 64:
        raise ZstdError("a block's sequences do not end where they should")
    out += lits[at:]
    seen = st["seen"]
    for k, what in enumerate(("the last offset again", "the offset before last", "the third offset back",
                              "the last offset less one", "a match that overlaps what it writes")):
        if again[k]:
            seen[what] = seen.get(what, 0) + again[k]


# ---- frames -------------------------------------------------------------------

def decompress(data, limit: int | None = None, seen: dict | None = None) -> bytes:
    """The bytes a Zstandard stream holds. Raises ZstdError for anything it
    cannot read, and when the output passes `limit` bytes. `seen`, when
    given, is filled with a count of each thing the stream used (frames,
    kinds of block, tables), which is how the tests know what they tested."""
    data = bytes(data)
    counts = seen if seen is not None else {}
    try:
        return _decompress(data, limit, counts)
    except (IndexError, struct.error):
        raise ZstdError("the data ends partway through") from None


def _decompress(data: bytes, limit, seen: dict) -> bytes:
    n, pos = len(data), 0
    whole = bytearray()
    frames = skipped = 0

    def note(what: str) -> None:
        seen[what] = seen.get(what, 0) + 1

    while pos < n:
        if n - pos < 4:
            raise ZstdError("the data ends partway through" if frames or skipped else "this is not Zstandard data")
        magic = int.from_bytes(data[pos:pos + 4], "little")
        if 0x184D2A50 <= magic <= 0x184D2A5F:        # a frame to be skipped, by design
            size = int.from_bytes(data[pos + 4:pos + 8], "little")
            if n - pos < 8 or pos + 8 + size > n:
                raise ZstdError("the data ends partway through")
            pos += 8 + size
            skipped += 1
            note("skippable frame")
            continue
        if magic != MAGIC:
            raise ZstdError("this is not Zstandard data")
        head = data[pos + 4]
        pos += 5
        single, has_sum, dict_flag = (head >> 5) & 1, (head >> 2) & 1, head & 3
        if head & 8:
            raise ZstdError("the frame header uses a bit the format reserves")
        if not single:
            pos += 1                                 # the window size: every byte so far is kept, so it is not needed
        dict_len = (0, 1, 2, 4)[dict_flag]
        if int.from_bytes(data[pos:pos + dict_len], "little"):
            raise ZstdError("the data was compressed with a dictionary, which is not here")
        pos += dict_len
        size_len = (1 if single else 0, 2, 4, 8)[head >> 6]
        if pos + size_len > n:
            raise ZstdError("the data ends partway through")
        said = int.from_bytes(data[pos:pos + size_len], "little") + (256 if size_len == 2 else 0) if size_len else None
        pos += size_len
        frame = bytearray()
        st = {"huf": None, "tables": [None, None, None], "default": [None, None, None], "rep": [1, 4, 8],
              "seen": seen}
        while True:
            if pos + 3 > n:
                raise ZstdError("the data ends partway through")
            bh = data[pos] | (data[pos + 1] << 8) | (data[pos + 2] << 16)
            pos += 3
            last, kind, size = bh & 1, (bh >> 1) & 3, bh >> 3
            if kind == 3 or size > BLOCK_MAX:
                raise ZstdError("a block is of a kind or a size the format does not allow")
            if kind == 0:
                if pos + size > n:
                    raise ZstdError("the data ends partway through")
                frame += data[pos:pos + size]
                pos += size
                note("raw block")
            elif kind == 1:
                if pos + 1 > n:
                    raise ZstdError("the data ends partway through")
                frame += data[pos:pos + 1] * size
                pos += 1
                note("run-length block")
            else:
                if pos + size > n:
                    raise ZstdError("the data ends partway through")
                before = len(frame)
                _block(data, pos, pos + size, st, frame)
                if len(frame) - before > BLOCK_MAX:
                    raise ZstdError("a block decodes to more than a block may hold")
                pos += size
                note("compressed block")
            if limit is not None and len(whole) + len(frame) > limit:
                raise ZstdError(f"the data decompresses to more than the {limit} bytes allowed")
            if last:
                break
        if said is not None and len(frame) != said:
            raise ZstdError("the data does not decompress to the size its header gives")
        if has_sum:
            if pos + 4 > n:
                raise ZstdError("the data ends partway through")
            if xxh64(frame) & 0xFFFFFFFF != int.from_bytes(data[pos:pos + 4], "little"):
                raise ZstdError("the data does not match its own checksum")
            pos += 4
            note("checksum verified")
        whole += frame
        frames += 1
        note("frame")
    if not frames and not skipped:
        raise ZstdError("this is not Zstandard data")
    return bytes(whole)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print("usage: python3 zstd_min.py FILE.zst > FILE", file=sys.stderr)
        return 2
    try:
        with open(argv[0], "rb") as f:
            out = decompress(f.read())
    except (OSError, ZstdError) as e:
        print(f"zstd_min: {e}", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
