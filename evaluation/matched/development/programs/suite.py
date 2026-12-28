import sys


def smooth(x, y):
    return (3 * x + y) // 4


def process(data):
    total = prior = digits = 0
    counts = [0] * 256
    if not data or len(data) > 4194304 or data[0] not in b"saed":
        return -1
    mode = data[0]
    for x in memoryview(data)[1:]:
        if mode == 115:
            if 65 <= x <= 90:
                x += 32
            prior = prior % 16777216 * 256 + x
            if prior == 1953655151:
                total += 1
        elif mode == 97:
            prior = smooth(x, prior)
            total += prior
        elif mode == 101:
            total += counts[x]
            counts[x] += 1
        elif x == 10 and digits:
            total += prior
            prior = digits = 0
        elif 48 <= x <= 57 and digits < 5:
            prior = prior * 10 + x - 48
            digits += 1
        else:
            return -1
    return -1 if digits else total


value = process(sys.stdin.buffer.read(4194305))
if value < 0:
    sys.exit(1)
print(value)
