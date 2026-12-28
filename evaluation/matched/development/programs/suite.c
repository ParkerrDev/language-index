#include <stdint.h>
#include <stdio.h>

static unsigned char data[4194305];

static int64_t smooth(int64_t x, int64_t y) {
    return (3 * x + y) / 4;
}

static int64_t process(size_t n) {
    int64_t total = 0, prior = 0, digits = 0;
    int64_t counts[256] = {0};
    if (!n || n >= sizeof data) return -1;
    int mode = data[0];
    if (mode != 's' && mode != 'a' && mode != 'e' && mode != 'd') return -1;
    for (size_t i = 1; i < n; ++i) {
        int64_t x = data[i];
        if (mode == 's') {
            if (x >= 65 && x <= 90) x += 32;
            prior = prior % 16777216 * 256 + x;
            if (prior == 1953655151) ++total;
        } else if (mode == 'a') {
            prior = smooth(x, prior);
            total += prior;
        } else if (mode == 'e') {
            total += counts[x];
            ++counts[x];
        } else if (x == 10 && digits) {
            total += prior;
            prior = digits = 0;
        } else if (x >= 48 && x <= 57 && digits < 5) {
            prior = prior * 10 + x - 48;
            ++digits;
        } else return -1;
    }
    return digits ? -1 : total;
}

int main(void) {
    size_t n = fread(data, 1, sizeof data, stdin);
    int64_t value = process(n);
    if (value < 0 || ferror(stdin)) return 1;
    return printf("%lld\n", (long long)value) < 0;
}
