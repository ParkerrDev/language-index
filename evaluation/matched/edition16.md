# Matched CLI study, edition 16

Move every entry with a newer release since [edition 15](edition15.md) to that release.
Keep the same 96 programs, 24 families, scoring, startup samples and memory method.
Build every executable fresh, recheck it and collect fresh trials for all entries.

Edition 15 joins the earlier editions in [frozen.json.gz](frozen.json.gz), with the
[version rule](edition11.md#version-rule) unchanged.

## Toolchains

[Sweat 1.2.7](https://github.com/ParkerrDev/language-index/issues/15) uses the
same source and build flags as edition 15. Its Linux compiler matches the
requested revision and SHA-256 digest.

AICore, H0 and NanoLang kept their version numbers. The table shows both
revisions for each. H0 rebuilt itself to a fixed point. NanoLang's second
stage failed while building compiler_support, so this run uses the C
bootstrap compiler as in edition 15.

Hot 3.0.30 and SEMAPRAX 0.14.0 had tags but no Linux release packages.
ZeroLang 0.3.4 remains the last version that compiles source files.

## Updated entries

<!-- updated entries -->
| Entry | Edition 15 | Edition 16 | Revision |
|---|---|---|---|
| Agentica | 0.49.0 | 0.50.0 | 45a139d5e8d4 |
| AICore | 0.1.0 (4c36470f4) | 0.1.0 (aa688b746) | aa688b74632a |
| Alien | 083ffa1e (native O2) | 9787caea (native O2) | 9787caea5c6c |
| Blood | 0.0.23 | 0.0.24 | 41b020de0f82 |
| Cleverlang | 0.4.2 | 0.4.3 | 3193573c5afe |
| Foundation | 1.7.1 | 1.7.3 | 6eedc6e33a1a |
| H0 | 0.1.1 (9b8afcba9) | 0.1.1 (017272080) | 0172720800bc |
| NanoLang | 5.1.0 (fef007a8e) | 5.1.0 (72ae8982c) | 72ae8982c794 |
| Omega | 2.0.2 (cd4e8a353, native) | 2.0.3 (120c1ba22, native) | 120c1ba22011 |
| Quod | 1.7.0 | 1.9.0 | 667f0fcb9c90 |
| Sweat | 1.2.4 | 1.2.7 | 4865b81f30d5 |
| VibeLang | 46419878 | 96eeaf6c | 96eeaf6c5ff1 |
<!-- end -->
