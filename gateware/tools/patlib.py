"""Pattern files and the pattern RAM's layout: the one definition the testbenches, the host tool and the
firmware's C (firmware/patterns.c, which mirrors ram_words()) agree on.

A pattern file is ASCII '0'/'1', first bit on the wire first (DroneChirp-TXR sim/patterns_*/); whitespace is
ignored.  The RAM holds 40-bit words w = 0 .. K+1, K = N div 40, word w bit b = P[(40 w + b) mod N]
(cores/patplayer.py).  On the wire (UDP, flash) a pattern travels as bytes, bit i of the pattern in byte i // 8,
bit i % 8 (LSB first).
"""

WORD = 40


def read_pattern(path):
    with open(path) as fh:
        s = fh.read()
    bits = []
    for c in s:
        if c in "01":
            bits.append(ord(c) - 48)
        elif not c.isspace():
            raise ValueError(f"{path}: character {c!r} is not 0, 1 or white space")
    if len(bits) < WORD:
        raise ValueError(f"{path}: {len(bits)} bits; the player needs at least {WORD} (repeat a shorter pattern)")
    return bits


def ram_words(bits):
    """(k, r, words): the RAM image of a pattern of N = len(bits) >= 40 bits."""
    n = len(bits)
    if n < WORD:
        raise ValueError(f"{n} bits: at least {WORD}")
    k, r = divmod(n, WORD)
    words = []
    for w in range(k + 2):
        v = 0
        for b in range(WORD):
            v |= bits[(WORD * w + b) % n] << b
        words.append(v)
    return k, r, words


def capacity_bits(depth):
    """Longest pattern a RAM of `depth` 40-bit words holds (K + 2 <= depth)."""
    return WORD * (depth - 2) + WORD - 1


def start_qs(p0, n):
    """The player's start registers (q0, s0) for pattern position p0 (0 <= p0 < n)."""
    if not 0 <= p0 < n:
        raise ValueError(f"start phase {p0} outside 0..{n - 1}")
    return divmod(p0, WORD)


def pack_bytes(bits):
    out = bytearray((len(bits) + 7) // 8)
    for i, b in enumerate(bits):
        if b:
            out[i >> 3] |= 1 << (i & 7)
    return bytes(out)


def unpack_bytes(data, n):
    return [(data[i >> 3] >> (i & 7)) & 1 for i in range(n)]


def word_bits(v, width=WORD):
    """Bits of a word, bit 0 (first on the wire) first."""
    return [(v >> b) & 1 for b in range(width)]
