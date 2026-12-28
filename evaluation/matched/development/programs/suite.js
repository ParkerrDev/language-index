"use strict";
const fs = require("node:fs");

function smooth(x, y) {
    return Math.floor((3 * x + y) / 4);
}

function processData(data) {
    const mode = data[0];
    if (data.length > 4194304 || ![115, 97, 101, 100].includes(mode)) return -1;
    let total = 0, prior = 0, digits = 0;
    const counts = new Float64Array(256);
    for (let i = 1; i < data.length; i++) {
        let x = data[i];
        if (mode === 115) {
            if (x >= 65 && x <= 90) x += 32;
            prior = prior % 16777216 * 256 + x;
            if (prior === 1953655151) total++;
        } else if (mode === 97) {
            prior = smooth(x, prior);
            total += prior;
        } else if (mode === 101) {
            total += counts[x];
            counts[x]++;
        } else if (x === 10 && digits) {
            total += prior;
            prior = digits = 0;
        } else if (x >= 48 && x <= 57 && digits < 5) {
            prior = prior * 10 + x - 48;
            digits++;
        } else return -1;
    }
    return digits ? -1 : total;
}

const value = processData(fs.readFileSync(0));
if (value < 0) process.exit(1);
console.log(value);
