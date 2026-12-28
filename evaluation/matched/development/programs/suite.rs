use anyhow::{ensure, Context, Result};
use std::io::{self, Read, Write};

fn smooth(x: i64, y: i64) -> i64 {
    (3 * x + y) / 4
}

fn process(data: &[u8]) -> Option<i64> {
    let (&mode, body) = data.split_first()?;
    if data.len() > 4_194_304 || !b"saed".contains(&mode) {
        return None;
    }
    let mut total = 0_i64;
    let mut prior = 0_i64;
    let mut digits = 0_u8;
    let mut counts = [0_i64; 256];
    for &byte in body {
        let x = i64::from(byte);
        match mode {
            b's' => {
                prior = prior % 16_777_216 * 256 + i64::from(byte.to_ascii_lowercase());
                total += i64::from(prior == 1_953_655_151);
            }
            b'a' => {
                prior = smooth(x, prior);
                total += prior;
            }
            b'e' => {
                let count = counts.get_mut(usize::from(byte))?;
                total += *count;
                *count += 1;
            }
            _ if byte == 10 && digits > 0 => {
                total += prior;
                prior = 0;
                digits = 0;
            }
            _ if byte.is_ascii_digit() && digits < 5 => {
                prior = prior * 10 + x - 48;
                digits += 1;
            }
            _ => return None,
        }
    }
    (digits == 0).then_some(total)
}

fn main() -> Result<()> {
    let mut data = Vec::new();
    io::stdin().lock().take(4_194_305).read_to_end(&mut data)?;
    ensure!(!data.is_empty(), "empty input");
    let answer = process(&data).context("invalid input")?;
    writeln!(io::stdout().lock(), "{answer}")?;
    Ok(())
}
