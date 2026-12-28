import Foundation

func smooth(_ x: Int, _ y: Int) -> Int {
    (3 * x + y) / 4
}

func process(_ data: Data) -> Int {
    guard let mode = data.first, data.count <= 4194304, [115, 97, 101, 100].contains(mode) else { return -1 }
    var total = 0, prior = 0, digits = 0
    var counts = Array(repeating: 0, count: 256)
    for byte in data.dropFirst() {
        var x = Int(byte)
        if mode == 115 {
            if x >= 65 && x <= 90 { x += 32 }
            prior = prior % 16777216 * 256 + x
            if prior == 1953655151 { total += 1 }
        } else if mode == 97 {
            prior = smooth(x, prior)
            total += prior
        } else if mode == 101 {
            total += counts[x]
            counts[x] += 1
        } else if x == 10 && digits > 0 {
            total += prior
            prior = 0
            digits = 0
        } else if x >= 48 && x <= 57 && digits < 5 {
            prior = prior * 10 + x - 48
            digits += 1
        } else { return -1 }
    }
    return digits == 0 ? total : -1
}

let result = process(FileHandle.standardInput.readDataToEndOfFile())
if result < 0 { exit(1) }
print(result)
