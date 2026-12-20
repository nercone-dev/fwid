# Implementations

FWID has two implementations, Python and Rust. Both follow the specification ([spec/v1.md](../spec/v1.md)), accept the same text formats, and ship the same command line tool.

| Language | Sources | Library | Command |
|---|---|---|---|
| Python | `src` (`*.py`, `pyproject.toml` at the root) | `from fwid import FWID` | `fwid` |
| Rust | `src` (`Cargo.toml` at the root) | `fwid` crate | `cargo run --release --` |

## Versions

Each version of the specification is a file `spec/v<N>.md` and has its own types in both libraries: `FWID1` and `FWID1Format` implement `spec/v1.md`. Version 1 is the only version so far.

`FWID` and `FWIDFormat` are aliases of the latest version. Code that must keep one version's behaviour when a later version is released should name that version (`FWID1`) instead of the alias.

Every version implements a common interface, `FWIDBase` (an abstract base class in Python, a trait in Rust): parsing from text, the bit length, the timestamp, and the raw bytes.

## Command line

```
fwid generate [-s VERSION] [-f FORMAT] [-n COUNT] [-t DATETIME] [VERSION OPTIONS]
fwid inspect  [-s VERSION] [FWID ...]   # reads standard input, one per line, if no FWID or "-" is given
```

`g` and `i` are short for `generate` and `inspect`. `-s`/`--spec` selects the specification version; the default is the latest. Exit status: 0 on success, 1 if any operation failed, 2 for a malformed command line.

Options of every version:

- `-f`, `--format`: output format. The names depend on the version (version 1: `standard`, `readable`, `compact`, `decimal`, `hex`; default `standard`).
- `-n`, `--count`: number of identifiers (default 1).
- `-t`, `--time`: ISO 8601 datetime to embed (default: now). Values without an offset are UTC.

Options of version 1:

- `-b`, `--bits`: total bit length, a multiple of 32 (default: the recommended length).
- `--minimal`: the smallest bit length that fits the timestamp instead of the recommended one. It cannot be combined with `-b`.

An option of a version other than the selected one is a malformed command line.

`inspect` prints the version it read the identifier as, then that version's fields:

```
Version:    1
Format:     Standard Text
Bits:       32 (timestamp 8, random 24)
Timestamp:  2001-01-01T00:00:00.255+00:00 (255 ms)
Standard:   VVVVVVOZ
Readable:   zzzzzzr
Compact:    4gfFC3
Decimal:    4294967295
Hex:        ffffffff
```

An identifier does not say which version made it, so `inspect` reads it as the version `-s` selects.

`inspect` reads standard input one line at a time and prints each result as its line is read. A line that is not valid UTF-8 is reported as an identifier that does not parse, and the lines after it are still read. If the timestamp cannot be converted to a date (see "Differences" below), the `Timestamp` line shows the reason instead of the date, and the other lines are printed as usual; this is not a failure.

## Library

| Operation | Python | Rust |
|---|---|---|
| Generate (recommended size, now) | `FWID1()` | `FWID1::new()` |
| Generate with size and time | `FWID1(bits, dt)` | `FWID1::generate(Some(bits), Some(time))` |
| Parse any text format | `FWID1(text)`, `FWID1.from_text`, `FWID1.parse` | `FWID1::from_text`, `FWID1::parse`, `str::parse` |
| Parse one text format | `FWID1.from_text_as(text, fmt)` | `FWID1::from_text_as(text, fmt)` |
| From raw bytes | `FWID1(raw)` | `FWID1::from_bytes(raw)` |
| To text | `text(fmt)`, `standard_text` … `hex_text` | `text(fmt)`, `standard_text()` … `hex_text()` |
| Raw bytes | `bytes(fwid)` | `as_bytes()`, `into_bytes()` |
| Timestamp | `timestamp`, `timestamp_ms` | `timestamp()`, `timestamp_ms()` |

`parse` returns the detected format together with the identifier. Identifiers compare by their raw bytes (`<` in Python, `Ord` in Rust), which sort in time order for identifiers of equal bit length.

`FWID1(bits, dt)` in Python takes `dt` only when it generates; with bytes or text it raises `TypeError`.

Python reports every failure as `ValueError` (and a misused argument type as `TypeError`); Rust returns `fwid::Error`. The messages are the same, except for the failures that only one implementation has, such as Rust's `timestamp does not fit in 64 bits` and Python's `datetime must be timezone-aware`.

### Cost of parsing

Standard, Readable and Hex Text are parsed in time proportional to the length of the text. Compact Text and Decimal need multi-precision arithmetic, which takes time proportional to the text length times the byte length; `parse` and `from_text` try Decimal and Compact for any text that the earlier formats refuse. Parsing a text of tens of thousands of characters takes seconds. The specification sets no upper bound on the bit length, so neither library refuses long texts; an application that parses texts from untrusted sources should limit their length to what it expects (for example 80 characters for identifiers of up to 256 bits, whose longest text, Decimal, has 78).

## Differences between the implementations

- Time types: Python uses `datetime` and refuses a naive one; Rust uses `SystemTime`.
- Timestamps: Python's integers are unbounded. Rust reads the timestamp as an unsigned 64-bit count of milliseconds and reports an error for a larger value, which only hand-made bytes can hold. Parsing, formatting and sorting work for such identifiers in both.
- Python's `datetime` ends at year 9999; `timestamp` raises `ValueError` beyond it. Rust can represent and print later years.
- `-t` in Python is parsed by `datetime.fromisoformat` (after replacing a trailing `Z` or `z`), whose grammar depends on the Python version (3.11 accepts much more than 3.8). Rust accepts a fixed subset: `YYYY-MM-DD`, optionally followed by `T` (or `t`, or a space) and `hh:mm[:ss[.fraction]]` (the fraction after `.` or `,`), then optionally `Z` (or `z`) or an offset (`+09:00`, `+0900`, `+09`). Digits beyond milliseconds are truncated.
- Python's argparse accepts abbreviated long options (`--bit`); Rust does not. Numbers (`-n`, `-b`) are ASCII digits with an optional sign in both.
- Random bytes come from the operating system CSPRNG (`secrets` in Python, the `getrandom` crate in Rust).

## Tests

Shared test vectors live in `testdata/`. `vectors.tsv` holds raw bytes with their expected Standard, Readable, Compact, Decimal and Hex texts and timestamp; `invalid.tsv` holds texts every parser must reject. The vectors were produced with plain integer arithmetic and the Python standard library's `base64.b32hexencode` (Standard) and an independent Crockford alphabet table (Readable), not with any FWID implementation.

```
uv run --with pytest pytest tests     # Python: tests/test_*.py
cargo test                            # Rust: tests/*.rs
```
