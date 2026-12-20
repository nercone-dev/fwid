# Design notes

Decisions about the implementations that the specification does not settle, with the reasons and the alternatives that were not taken.

## Fixed-length radix codecs (Compact Text, Decimal)

Base62 and Base10 share one codec, `Radix` (`src/helpers/radix.rs`, `src/helpers/radix.py`), which takes the alphabet as its only parameter. `Base62` and `Base10` keep their own names and methods, so code that used them is unchanged.

- Decoding checks every character before it computes anything from the length. The character check is linear; the length check and the decoding are not (see below), so a text with a foreign character is refused at once.
- The byte count for a text length is found from a floating-point estimate and confirmed exactly (`length(size) == text length`). The estimate is never trusted alone: near a boundary it can be off by one, and the specification defines the lengths exactly.
- Python once found the byte count by counting up from 0 and recomputing `256 ** size` on every step. That is cubic in the text length: 20,000 characters took over three minutes. Python's integers make the exact length cheap to compute directly (a few powers), so it now estimates and corrects.
- Rust has no multi-precision integers in the standard library and the project avoids a dependency for this, so the exact length is computed by repeated division over a byte array, at most twice per text.

Decoding and encoding are still proportional to the text length times the byte length. A sub-quadratic algorithm would need a multi-precision library or much more code, for identifiers that are a few dozen characters long in practice. No upper bound on the length was added either: the specification sets none, and an implementation limit would make some valid identifiers unreadable. Instead, `docs/implementations.md` tells applications that parse untrusted text to bound its length.

## Timestamps that do not convert (spec/v1.md section 4)

- Rust's `ISO8601::format` computes in `i128`. It used `i64` milliseconds, which wrapped around for timestamps past 2^63 ms and printed a negative year: a wrong value, which section 4 forbids.
- `inspect` prints the identifier in every format even when its timestamp does not convert to a date, and reports the reason in the `Timestamp` line. Section 4 requires parsing and formatting to work in that case, and refusing the whole identifier hid the formats. Such an identifier is not a failure, so the exit status stays 0.

## Command line

- `--bits` and `--minimal` are mutually exclusive. Before, `--bits` silently won, so a command line that asked for two different sizes was accepted.
- `inspect` reads standard input one line at a time instead of reading it whole first. Memory no longer grows with the input, each result is printed (and, in Rust, flushed) before the next line is read, and (in Rust) a line that is not UTF-8 no longer ends the run without a message: both implementations decode such a line with replacement characters and report it as an identifier that does not parse.
- Python flushes standard output before it exits and, on `BrokenPipeError`, points standard output at `os.devnull`, as the Python documentation advises. Otherwise the flush at interpreter exit fails again and the process exits with status 120 and a message.
- Python's `-n` and `-b` accept ASCII digits with an optional sign only, as Rust does. `int()` alone also accepts `3_2`, surrounding spaces and non-ASCII digits.
- Python maps `MemoryError` and `OverflowError` from an impossible `-b` to `ValueError("size is too large")`, the message Rust's `Error::Allocation` has, so the library keeps its rule that every failure is a `ValueError`.
- Lines of standard input are stripped of ASCII whitespace only (space, tab, CR, LF, VT, FF) in both implementations. Python's `str.strip()` also strips `\x1c` to `\x1f` and Rust's `str::trim` strips Unicode spaces, which made the two tools read some lines differently.
- Python's `inspect` prints the timestamp in milliseconds only when `str()` can convert it: since Python 3.8.14 (and 3.9.14, 3.10.7, 3.11), `str()` refuses integers of more than 4,300 digits by default. Changing that limit is process-wide, so the tool leaves it alone and omits the number instead.

## Error order of the Base32 decoders

Both Base32 decoders, in both languages, report the first non-ASCII character before any other check. Working on ASCII bytes after that check lets Rust skip collecting the text into `Vec<char>`, and Python follows the same order so that both report the same error for the same text.

## Source layout and build backend

The Python package is in `src` itself, next to the Rust crate, instead of `src/fwid`, so that both implementations have the same layout (`src/helpers`, `src/versions`). Its modules import each other relatively, so the directory name is not part of the code. A `.py` file and a `.rs` file may share a stem (`cli.py`, `cli.rs`), and each build takes only its own extension.

- The import name is still `fwid`. A Python package imports under the name of its directory, so the build backend has to map `src` to `fwid`. uv_build, used before, cannot: its module directory must have the module's name.
- hatchling can map it for a wheel (`sources = {"src" = "fwid"}`), but refuses an editable install when a rewrite changes a prefix rather than removes it, and `uv run` and `uv sync` install the project in editable mode.
- setuptools maps it with `package-dir` and installs it in editable mode with an import hook. That is the backend now. Some editors and type checkers do not follow the hook and may not find `fwid` in an editable install; the wheel is unaffected.
- `license = "MIT"` (PEP 639) needs setuptools 77 or later, which does not run on Python 3.8 (75.3 is the last that does). The older `license = {text = "MIT"}` works on both but is deprecated, and setuptools announces that builds using it stop being supported after 2027-02-18. So the project requires setuptools 77, and the package cannot be built from source on Python 3.8, which includes `uv sync` and `uv run` (an editable install) there. The wheel is `py3-none-any` and still installs and runs on 3.8: CI builds it with Python 3.14 in every test job (`python-build-version` of nercone-dev/workflows) and tests it on that job's version.
- The crate's `include` in `Cargo.toml` lists only `*.rs`, and setuptools puts only the packages' `.py` files and `py.typed` in the wheel, so neither package carries the other's sources.
