"""Reference answers are computed on the coordinator before the first build."""

from collections import Counter
import random

LIMIT = 4194304
CASES = ("catalogue", "audio", "events", "telemetry")


def inputs(seed):
    rng = random.Random(seed)
    words = [b"aurora", b"TrIo", b"north", b"TRIO", b"guitar", b"sky", b"trio", b"tRi", b"moon"]
    tracks = (b"%06d\t%s %s\n" % (i, rng.choice(words), rng.choice(words)) for i in range(100_000))
    yield "catalogue", b"s" + b"".join(tracks)
    yield "audio", b"a" + rng.randbytes(480_000)
    yield "events", b"e" + rng.randbytes(750_000)
    yield "telemetry", b"d" + b"".join(b"%d\n" % rng.randrange(100_000) for _ in range(180_000))


def answer(data, weight=3):
    mode, body = data[:1], data[1:]
    if mode == b"s":
        total = body.lower().count(b"trio")
    elif mode == b"a":
        total = prior = 0
        for value in body:
            prior = (weight * value + prior) // (weight + 1)
            total += prior
    elif mode == b"e":
        counts = Counter(body)
        total = sum(n * (n - 1) // 2 for n in counts.values())
    elif mode == b"d":
        total = sum(map(int, body.splitlines()))
    else:
        raise ValueError("unknown operation")
    return f"{total}\n".encode()


# Small cases include empty payloads and the maximum legal decimal field.
CHECKS = (b"s", b"sTrIoTRIO\ntrio", b"a\xff\x00\x01\x80", b"a", b"e\x00\xff\x00\xff", b"d99999\n0\n")
REJECT = (b"", b"?", b"d2x\n", b"d000000\n", b"d123")
