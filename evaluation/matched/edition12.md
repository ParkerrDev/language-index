# Matched CLI study, edition 12

Move every entry with a newer release since [edition 11](edition11.md) to that release,
give Metal a new [dense short form](../../docs/tasks.md#dense-short-blocks), and correct a
measurement bias against the catalogue entries. Add [Ultra](#ultra), for 94 entries.

Keep the same 96 programs, 24 families, scoring and memory method.
Build every executable fresh, recheck it and collect fresh trials for all 94 entries.
Each session uses a warmup and four measured launches per program and entry.
That gives 18,048 warmups and 72,192 measured launches across two sessions.
Run startup and extra answer checks separately. The 93 elapsed comparisons
against C form the planned family. All 4,371 pairwise comparisons are exploratory.

Edition 11 joins the earlier editions in [frozen.json.gz](frozen.json.gz), with the
[version rule](edition11.md#version-rule) unchanged.

## A bias in earlier editions

Before each launch of a catalogue entry, the collector in editions 6 to 11 checked the
digest of that entry's toolchain. That means reading and hashing one file just before the
timed launch, on the same CPU: 20 MB at the median, 19 MB for Sweat, 18 MB for BuildLang,
1.4 MB for H0 and up to 355 MB. The hash was outside
the timed interval, but it replaced the contents of the processor's caches, so the launch
that followed started cold. Entries outside the catalogue, among them C, Rust, Omega and
Metal, had no such step.

The effect is large for small programs. In 400 randomized rounds of the startup probe on
the same machine, the digest step changed the median launch of the same executable:

| Executable | No digest | Digest first |
|---|---|---|
| Sweat 1.2.1 | 221.5 µs | 302.4 µs |
| Blood 0.0.20 | 523.3 µs | 597.6 µs |
| Metal, with Sweat's compiler hashed first | 216.8 µs | 295.7 µs |

Edition 11 put Metal ahead of Sweat by 32 µs and of BuildLang by 39 µs in elapsed time, and
ahead of them by 21 µs and 14 µs in startup. Those gaps are smaller than the bias, so
**edition 11 does not support ranking Metal or Omega above Sweat or BuildLang in speed or
startup**, and the same caution applies to editions 6 to 10. Token counts and memory are not
affected.

Edition 12 checks each digest once per process, before timing. Published results of earlier
editions stay as they were measured.

## Startup samples

The leaders in startup differ by about 2 µs in 280, which 20 launches per session cannot
resolve. Edition 12 takes 300 measured launches per entry and session. The number was fixed
after a trial on five entries and before the collection. The method is otherwise the same.

## Metal

Metal's author maintains this index. Before this edition the author studied the public
releases of Sweat, Omega, BuildLang, H0 and Rattle, then designed a dense form for small
kernels and a separate optimizing backend for it. The form is part of the language and is
[documented](../../docs/tasks.md#dense-short-blocks), [tested](../../tests/dense.py) and
available to any program, but this benchmark is what prompted it. Read Metal's results as those of a
language tuned by people who know this suite well. The same holds for every entry whose
author prepared its port.

- The [port](short.py) prints each shared tree through general rewrites: counted loops,
  reductions, conditional values and direct use of the text's length. No rewrite refers to
  a task. Algorithms, loop order and early exits are those of the shared tree.
- The form has single-letter registers only, so the port cannot keep the names of the shared
  trees as most ports do. That can save tokens over a named variable. The same was true of the short
  form that editions 8 to 11 measured.
- A loop that clears a constant range of the table is left out when the table is still zero
  there. This applies to six programs, the same six in which Sweat's port leaves it out.
- The compiler removes an overflow, bounds or divisor check only when range analysis shows that it
  cannot fail. All other checks stay, and a failed check still stops the program.
- The driver passes arguments in place without copying them, selects the kernel with
  `match` and writes once per launch, as before.
- The form produces x86-64 Linux executables only. On other targets Metal still needs
  the ordinary form, so these results do not describe Metal on AArch64 or WebAssembly.
- The backend is tested but not proved. See its [scope](../../docs/verification.md#dense-short-blocks).

## Ultra

[UltraLang](https://ultra.leostera.dev/) is a systems language written for coding agents. The
[port](catalogue/ultra.py) uses [v0.83.0](https://github.com/leostera/ultralang/releases/tag/v0.83.0),
revision 53fae9faa2dcff69c7b78df326841ebe537624a0. A v0.84.0 tag exists without a published
build. The download matches the release's checksums.

- That release has two compilers. This entry uses the self-hosted one, `ultrac build --native`,
  which writes a static executable without a C toolchain. The other, `ultra build`, uses
  Cranelift and links libc. In a short trial both computed at about the same speed, and the
  self-hosted build started in 217 µs against 476 µs. Every answer was right with both.
- Signed overflow wraps, an index out of range reads 0 and dividing by zero gives 0, with no
  check to turn on. Metal stops the program in all three cases, so equal times are not equal
  guarantees.
- Ultra has no `/=` or `%=`, so those updates are plain assignments. All other statements are
  those of the shared trees.

## Updated entries

| Entry | Edition 11 | Edition 12 | Revision |
|---|---|---|---|
| Agentica | 0.48.0 | 0.49.0 | 4c91f4e9b347 |
| AILANG | 1.4.1 | 1.5.0 | 7e86a513ee1b |
| Blood | 0.0.19 | 0.0.20 | aca318dd3399 |
| Calor | 0.34.0 | 0.35.0 | 8f992a6179ba |
| Faber | 1.41.0 | 1.42.0 | 99042d208216 |
| Hot | 3.0.27 | 3.0.28 | 063b1e57b69d |
| LLMLang | 2.0.0 | 2.0.2 | b31b493ba7f7 |
| Omega | v1.3.0 | [v1.5.0](https://github.com/drakestapleton/omega-mv/releases/tag/v1.5.0) | 79dcf3b54575780ab960d817bcd6ef8a397f74dc |
| Quod | 1.5.1 | 1.6.0 | eda4ff014ce7 |
| Sweat | 1.1.5 | 1.2.1 | b485babd01c5 |

Every download matches the digest its release publishes. Only Sweat's port changed.

- **Sweat 1.2.1** ([PR 6](https://github.com/ParkerrDev/language-index/pull/6), by the Sweat
  author) rewrites the emitter for one-line kernels, counted loops over a text and
  reductions. The release's checksum, tag and signature were checked, and its answers were
  verified on all 18,580 checks.
- **Omega v1.5.0** compiles the edition 11 source to the same executable bytes. The
  `short {}` port in [omega.py](omega.py) still waits: no public Omega compiler accepts it.
- **LLMLang** has a v2.0.3 tag without a release, and **SEMAPRAX** a v0.13.0 tag without a
  release binary, so they take 2.0.2 and stay on 0.12.0.

Every other entry was already at its newest version under the rule on 2026-12-23. The
mainstream toolchains keep their edition 11 versions.
