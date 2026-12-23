# Adding a language

The short version is on the site: [Add a language](https://language-index.parkerhunt.me/submit/).

## Suggest one

[Open the form](https://github.com/ParkerrDev/language-index/issues/new?template=language.yml). Say where the compiler is and how to build and run a file. We write the port.

## Port one yourself

```sh
make new NAME="My Language"                             # writes evaluation/matched/catalogue/my_language.py
make try NAME=my_language                               # builds it and checks every answer
make try NAME=my_language TOOLS=/path/to/toolchain      # once it uses your compiler
make try NAME=my_language ONLY=zeros                    # one program while you work
```

`make new` gives you a complete port that produces C, so the first `make try`
passes. Change it into your language a piece at a time and run `make try`
after each change. A wrong answer is reported like this:

```
FAIL q93 unique rc=0 line=0 input='00' got=2 want=1 stderr=b''
```

That is program 93 (`unique`), the input, what your build printed and what
was expected. `stderr` must stay empty.

`TOOLS` is the folder that holds your toolchain. `TOOL` in your file is the
compiler's path inside it. The first run records the compiler's digest in
`DIGEST`, so a later run with a different build is noticed.

You never write the 96 programs by hand. Each one is a small tree of
assignments, loops and branches, and your file turns that tree into your
language. The tree only ever contains:

| In the tree | Meaning |
|---|---|
| `n`, `s` | The input: one integer, or one text |
| `len(s)`, `s[i]` | The text's length, and one byte of it as an integer |
| `table`, `table[i]` | An array of 257 integers, all zero, new on every call |
| `+ - * // %` | Signed 64-bit arithmetic. Division and remainder as in C |
| `== != < <= > >=`, `and`, `or` | Comparisons. `and` and `or` skip the right side when the left decides |
| `=`, `+=`, `-=`, `*=` | Assignment. A name is declared where it is first assigned |
| `while`, `if`, `else`, `return` | The only statements |

## What a language needs

- It runs as an ordinary command-line program on Linux x86-64, with no network and no account.
- Signed 64-bit integers with division and remainder.
- A loop, a branch, variables that can change, and an array of 257 integers.
- The length of a text and the value of one byte in it.
- A way to take input (arguments, standard input or an environment variable) and to print plain lines with nothing added.
- A compiler or interpreter anyone can download, with a stated licence.
- Every run finishes within 20 seconds.

## The rules

- Use the language's default integer behaviour and the release build its own documentation recommends.
- Lay the code out the way the language's formatter or official examples do.
- Keep the shared variable names. No calls into another language.
- Say in the file's opening comment which choices you made and why.

## What happens next

Open a pull request with your one file. We check the answers on our machine,
then time every language again together in the next edition, so all results
come from one session. Your file is not added to the list in
`catalogue/__init__.py` until then: that list is part of what defines an
edition.
