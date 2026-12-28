#include <array>
#include <cstdint>
#include <cstdio>

static std::array<unsigned char, 4194305> data;

static int64_t smooth(int64_t x, int64_t y) {
    return (3 * x + y) / 4;
}

static int64_t process(size_t n) {
    int64_t total = 0, prior = 0, digits = 0;
    std::array<int64_t, 256> counts{};
    if (!n || n >= data.size()) return -1;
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

int main() {
    auto n = std::fread(data.data(), 1, data.size(), stdin);
    auto value = process(n);
    if (value < 0 || std::ferror(stdin)) return 1;
    return std::printf("%lld\n", static_cast<long long>(value)) < 0;
}
