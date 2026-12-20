"""The command line tool, run as a process."""

import subprocess
import sys
from typing import List, Tuple

def fwid(args: List[str], stdin: str = "") -> Tuple[int, str, str]:
    code, out, err = fwid_bytes(args, stdin.encode("utf-8"))
    return code, out.decode("utf-8"), err.decode("utf-8")

def fwid_bytes(args: List[str], stdin: bytes = b"") -> Tuple[int, bytes, bytes]:
    result = subprocess.run([sys.executable, "-m", "fwid"] + args, input=stdin,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.returncode, result.stdout, result.stderr

def test_inspect_prints_every_format() -> None:
    assert fwid(["inspect", "VVVVVVOZ"]) == (0, (
        "Version:    1\n"
        "Format:     Standard Text\n"
        "Bits:       32 (timestamp 8, random 24)\n"
        "Timestamp:  2001-01-01T00:00:00.255+00:00 (255 ms)\n"
        "Standard:   VVVVVVOZ\n"
        "Readable:   zzzzzzr\n"
        "Compact:    4gfFC3\n"
        "Decimal:    4294967295\n"
        "Hex:        ffffffff\n"
    ), "")

def test_inspect_reads_standard_input_and_reports_failures() -> None:
    code, out, err = fwid(["i", "--spec", "1"], "VVVVVVOZ\n\nnot-an-id\n  ffffffff  \n")
    assert code == 1
    assert out.count("Version:    1\n") == 2
    assert "Hex:        ffffffff\n\n\nVersion:" in out
    assert err == "fwid: not-an-id: Unknown Format\n"

def test_generate_with_options() -> None:
    code, out, _ = fwid(["generate", "-n", "3", "-f", "hex", "-b", "256", "-t", "2024-01-01T00:00:00Z"])
    assert code == 0
    lines = out.splitlines()
    assert len(lines) == 3
    for line in lines:
        assert len(line) == 64 and line.startswith("000000a8faaac000")

def test_generate_minimal_and_default_sizes() -> None:
    assert len(fwid(["g", "--minimal", "-t", "2024-01-01", "-f", "hex"])[1].strip()) == 160 // 4
    assert len(fwid(["g", "-t", "2024-01-01", "-f", "hex"])[1].strip()) == 192 // 4

def test_malformed_command_lines_exit_with_2() -> None:
    for args in (["generate", "--spec", "0"], ["generate", "--spec", "2"], ["generate", "-f", "base64"],
                 ["generate", "-n", "0"], ["generate", "-t", "yesterday"], ["inspect", "--spec", "x"], [],
                 ["generate", "-b", "256", "--minimal"], ["generate", "-b", "3_2"], ["generate", "-n", " 1"]):
        assert fwid(args)[0] == 2, args

def test_failed_generation_exits_with_1() -> None:
    assert fwid(["generate", "-b", "128", "-t", "2024-01-01"]) == (
        1, "", "fwid: 128 bits is too small for this timestamp (need at least 160)\n")
    assert fwid(["generate", "-t", "2000-12-31T23:59:59Z"])[0] == 1

def test_inspect_shows_every_format_when_the_timestamp_does_not_convert() -> None:
    code, out, err = fwid(["inspect", "f" * 48])
    assert code == 0 and err == ""
    assert "Timestamp:  " in out and "(281474976710655 ms)" in out
    assert "Standard:   VVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVOZ\n" in out

def test_inspect_continues_after_a_line_that_is_not_utf8() -> None:
    code, out, err = fwid_bytes(["inspect"], b"VVVVVVOZ\n\xff\xfe\nffffffff\n")
    assert code == 1
    assert out.count(b"Version:    1\n") == 2
    assert err.count(b"\n") == 1

def test_closed_output_exits_with_1_without_traceback() -> None:
    process = subprocess.Popen([sys.executable, "-m", "fwid", "generate", "-n", "200000"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdout is not None and process.stderr is not None
    process.stdout.readline()
    process.stdout.close()
    err = process.stderr.read()
    process.stderr.close()
    assert process.wait() == 1
    assert err == b""

def test_inspect_shows_every_format_for_a_huge_timestamp() -> None:
    # 20000 digits are Standard Text of 100000 bits: the timestamp field
    # (25000 bits) has more than 4,300 decimal digits.
    code, out, err = fwid(["inspect", "9" * 20000])
    assert (code, err) == (0, "")
    assert "Format:     Standard Text\n" in out
    assert "Timestamp:  timestamp is out of the range of datetime\n" in out
    assert "Standard:   " + "9" * 20000 + "\n" in out
    assert out.count("\n") == 9
