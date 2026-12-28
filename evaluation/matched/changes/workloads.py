"""Portable integer kernels with independent reference implementations."""

from collections import deque
from itertools import groupby
import random
import re

from ..build import sha


def invoice(n):
    if n <= 113:
        return n * 7
    return 113 * 7 + (n - 113) * 3


def cache_trace(s):
    table = [0] * 257
    i = 0
    while i < 8:
        table[i] = 0
        i += 1
    i = 0
    v = 0
    while i < len(s):
        k = s[i] % 8
        if table[k] != s[i]:
            table[k] = s[i]
            v += 1
        i += 1
    return v


def route(s):
    i = 0
    v = 0
    while i < len(s):
        if s[i] == 85:
            if v == 0:
                return -1
            v -= 1
        else:
            if s[i] == 68:
                v += 1
        i += 1
    return v


def frames(s):
    i = 0
    v = 0
    while i < len(s):
        k = s[i] - 48
        if k < 1 or k > 9 or i + k >= len(s):
            return -1
        i += k + 1
        v += 1
    return v


def alerts(s):
    i = 0
    v = 0
    a = 0
    while i < len(s):
        if s[i] >= 55:
            a += 1
            if a == 3:
                v += 1
        else:
            a = 0
        i += 1
    return v


def dispatch_queue(s):
    i = 0
    v = 0
    a = 0
    while i < len(s):
        a += s[i] - 48
        if a >= 5:
            a -= 5
        else:
            a = 0
        v += a
        i += 1
    return v


TASKS = {
    invoice: "Bill units at two rates, with a different threshold in each branch.",
    cache_trace: "Count misses in a direct-mapped cache from an access trace.",
    route: "Follow directory moves and reject traversal above the root.",
    frames: "Count length-prefixed frames and reject malformed packets.",
    alerts: "Count distinct runs of sustained high readings.",
    dispatch_queue: "Sum the backlog after each service interval.",
}
NAMES = tuple(f.__name__ for f in TASKS)
REPEATS = 3


def thresholds(seed):
    return [113, *random.Random(f"changes/{seed}").sample(range(117, 181), 2)]


def oracle(name, text, threshold):
    if name == "invoice":
        n = int(text)
        return 3 * n + 4 * min(n, threshold)
    if name == "cache_trace":
        slots = {}
        hits = 0
        for key in text:
            slot = ord(key) % 8
            hits += slots.get(slot) == key
            slots[slot] = key
        return len(text) - hits
    if name == "route":
        stack = []
        for move in text:
            if move == "U":
                if not stack:
                    return -1
                stack.pop()
            if move == "D":
                stack.append(move)
        return len(stack)
    if name == "frames":
        packets = re.findall(r"[1-9][a-z]+", text)
        if "".join(packets) != text or any(len(p) != int(p[0]) + 1 for p in packets):
            return -1
        return len(packets)
    if name == "alerts":
        return sum(len(list(g)) >= 3 for hot, g in groupby(text, lambda x: x >= "7") if hot)
    if name != "dispatch_queue":
        raise ValueError(name)
    queue = deque()
    total = 0
    for count in text:
        queue.extend(range(int(count)))
        for _ in range(min(5, len(queue))):
            queue.popleft()
        total += len(queue)
    return total


def examples(seed, name):
    rng = random.Random(f"cases/{seed}/{name}")
    if name == "invoice":
        edges = [v + delta for v in thresholds(seed) for delta in (-1, 0, 1)]
        return list(map(str, [1, *edges, *rng.sample(range(2, 1_000_000), 118)]))
    if name == "frames":
        rows = ["3abc", "1", "0", "x", "2a", "1x3abc", "9abcdefghi", "1x2yz1"]
        for i in range(120):
            parts = [str(n) + "a" * n for n in rng.choices(range(1, 10), k=1 + i % 9)]
            text = "".join(parts)
            rows.append(text[:-1] if i % 3 == 0 else text)
        return rows
    alphabet = dict(route="DDUDUS", cache_trace="abcdeijklmabc",
                    alerts="0123456789789", dispatch_queue="0123456789")[name]
    return ["".join(rng.choices(alphabet, k=(1, 8, 32, 64)[i % 4])) for i in range(128)]


def fixture(seed, name, threshold):
    inputs = examples(seed, name)
    want = "".join(f"{oracle(name, s, threshold)}\n" for s in inputs).encode()
    return [str(NAMES.index(name)), *inputs], want


def manifest(seed):
    return {name: [sha(fixture(seed, name, t)[1]) for t in thresholds(seed)] for name in NAMES}
