# Matched CLI study, edition 13

Move every entry with a newer version since [edition 12](edition12.md) to that version, and
measure Omega in the short form its 1.6 release added. The field stays at 94 entries.
Keep the same 96 programs, 24 families, scoring, startup samples and memory method.
Build every executable fresh, recheck it and collect fresh trials for all entries.
That gives 18,048 warmups and 72,192 measured launches across two sessions. The 93 elapsed
comparisons against C form the planned family. All 4,371 pairwise comparisons are exploratory.

Edition 12 joins the earlier editions in [frozen.json.gz](frozen.json.gz), with the
[version rule](edition11.md#version-rule) unchanged.

## Omega

[PR 7](https://github.com/ParkerrDev/language-index/pull/7), by the Omega author, moves the
[port](omega.py) from OM-2 to the short blocks of
[Omega 1.6.0](https://github.com/drakestapleton/omega-mv/releases/tag/v1.6.0), revision
b6b7135c785a21ba6e7479c829b516081b4aef74. The compiler matches the digest in the release's
checksum file. All 18,580 answers are right on this machine, which the author could only run
under emulation.

- The emitter prints each shared tree through general rewrites, as Sweat's and Metal's do:
  counted loops, reductions, conditional values and membership tests. No rewrite names a task.
- Registers have single letters, so the port cannot keep the names of the shared trees.
- A loop that clears a constant range of the table is left out when the table is still zero
  there. This applies to the same six programs as in the Sweat and Metal ports.
- Overflow, division by zero and an index out of range stop the program.
- Arguments are read in place, and output is written once per launch.

## Collection

Editions up to 12 ran in the maintainer's full session. From this edition the builds and all
timed launches run in a [sandbox](upstream.py) without a network or the home folder, because
new compilers now arrive through an automatic [update step](edition.py). Each launch gets only
the variables the toolchains need.

Before collection, 2,000 launches of Metal's executable per condition in four rounds gave
medians of 202 to 206 µs with the full environment, 188 to 194 µs with the small one and 186 to
194 µs with the small one in the sandbox. The sandbox adds no measurable cost. The smaller
environment saves about 15 µs per launch for every entry, so compare times within this edition
and not with earlier ones.

## Updated entries

<!-- updated entries -->
| Entry | Edition 12 | Edition 13 | Revision |
|---|---|---|---|
| Alien | 834abc8b (native O2) | 604a7f8c (native O2) | 604a7f8cbd6a |
| Blood | 0.0.20 | 0.0.21 | 37743b769c9a |
| Clank | dev+cb913c1 | dev+8f31b35 | 8f31b35b5cc0 |
| Fire | 0.0.3.2 (native, system dialect) | 0.0.3.9 (native, system dialect) | v0.0.3.9 |
| Gig | 0.1.0-dev (2458ad01) | 0.2.0 (7050cb56) | 7050cb561a91 |
| Hot | 3.0.28 | 3.0.29 | 3f5ecc724fca |
| Koru | 0.1.7 (a7af76aa7, Zig 0.15.2, ReleaseFast) | 0.1.7 (6fe6075a0, Zig 0.15.2, ReleaseFast) | 6fe6075a0278 |
| LLMLang | 2.0.2 | 2.0.3 | edec65a82833 |
| Millipede | 0.1.0+113ff3e | 0.1.0+38105d2 | 38105d217d69 |
| Modula-9 | 0.31.0 | 0.32.0 | f6728d78e4d0 |
| MoonBit | moonc 1.0.0-rc2+ca74ebe6d, moon 0.1.20261207 | moonc 1.0.0-rc3+59b6157b9, moon 0.1.20261218 | moonc v1.0.0-rc3+59b6157b9, moon 6ec65ea |
| Omega | 79dcf3b54 (native, OM-2) | 1.6.0 (b6b7135c7, native) | b6b7135c785a |
| Sigil | 0.0.0 (0de0d01) | 0.0.0 (9f8e1ad) | 9f8e1adf2011 |
| Sweat | 1.2.1 | 1.2.2 | b034b6ff746c |
<!-- end -->

Every download matches the digest its release publishes, or comes from the named commit.
MoonBit publishes neither a digest nor a commit, so its revision records what was downloaded.
Each new version passed all 18,580 answers before it replaced the old one.

- **Clank** changed its formatter, which the port's build checks. The [port](catalogue/clank.py)
  now nests blocks the new way. The code is the same apart from line breaks and indentation.
- **Alien** no longer commits its assembled compiler source, so the build assembles it with the
  project's own `make` rule.
- **Fire** goes to 0.0.3.9, the newest release that answers everything. 0.0.3.10 and 0.0.3.11
  fail seven programs and 0.0.3.12 fails one, `nonadjacent`.
- **Not taken:** Ultra 0.84.0 and SEMAPRAX 0.13.0 are tagged without a published build.
  ZeroLang 0.3.4 is the last release that compiles source code. Prereleases do not count as releases.

Every other entry was already at its newest version under the rule on 2026-12-23.
