//! The command line tool, run as a process.

use std::io::Write;
use std::process::{Command, Output, Stdio};

fn fwid(args: &[&str], stdin: &str) -> Output {
    fwid_bytes(args, stdin.as_bytes())
}

fn fwid_bytes(args: &[&str], stdin: &[u8]) -> Output {
    let mut child = Command::new(env!("CARGO_BIN_EXE_fwid"))
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    child.stdin.take().unwrap().write_all(stdin).unwrap();
    child.wait_with_output().unwrap()
}

fn stdout(output: &Output) -> String {
    String::from_utf8(output.stdout.clone()).unwrap()
}

#[test]
fn inspect_prints_every_format() {
    let output = fwid(&["inspect", "VVVVVVOZ"], "");
    assert_eq!(output.status.code(), Some(0));
    assert_eq!(
        stdout(&output),
        "Version:    1\n\
         Format:     Standard Text\n\
         Bits:       32 (timestamp 8, random 24)\n\
         Timestamp:  2001-01-01T00:00:00.255+00:00 (255 ms)\n\
         Standard:   VVVVVVOZ\n\
         Readable:   zzzzzzr\n\
         Compact:    4gfFC3\n\
         Decimal:    4294967295\n\
         Hex:        ffffffff\n"
    );
}

#[test]
fn inspect_reads_standard_input_and_reports_failures() {
    let output = fwid(
        &["i", "--spec", "1"],
        "VVVVVVOZ\n\nnot-an-id\n  ffffffff  \n",
    );
    assert_eq!(output.status.code(), Some(1));
    let out = stdout(&output);
    // Entries are separated by input position, so the failed one still adds a blank line.
    assert_eq!(out.matches("Version:    1\n").count(), 2);
    assert!(out.contains("Hex:        ffffffff\n\n\nVersion:"));
    assert!(out.ends_with("Hex:        ffffffff\n"));
    assert_eq!(
        String::from_utf8(output.stderr).unwrap(),
        "fwid: not-an-id: Unknown Format\n"
    );
}

#[test]
fn generate_with_options() {
    let output = fwid(
        &[
            "generate",
            "-n",
            "3",
            "-f",
            "hex",
            "-b",
            "256",
            "-t",
            "2024-01-01T00:00:00Z",
        ],
        "",
    );
    assert_eq!(output.status.code(), Some(0));
    let out = stdout(&output);
    let lines: Vec<&str> = out.lines().collect();
    assert_eq!(lines.len(), 3);
    for line in lines {
        assert_eq!(line.len(), 64);
        // 725760000000 ms since the FWID epoch in an 8-byte timestamp field.
        assert!(line.starts_with("000000a8faaac000"), "{line}");
    }
}

#[test]
fn generate_minimal_and_default_sizes() {
    let minimal = fwid(&["g", "--minimal", "-t", "2024-01-01", "-f", "hex"], "");
    assert_eq!(stdout(&minimal).trim().len(), 160 / 4);
    let recommended = fwid(&["g", "-t", "2024-01-01", "-f", "hex"], "");
    assert_eq!(stdout(&recommended).trim().len(), 192 / 4);
}

#[test]
fn malformed_command_lines_exit_with_2() {
    for args in [
        &["generate", "--spec", "0"][..],
        &["generate", "--spec", "2"],
        &["generate", "-f", "base64"],
        &["generate", "-n", "0"],
        &["generate", "-t", "yesterday"],
        &["inspect", "--spec", "x"],
        &[],
        &["generate", "-b", "256", "--minimal"],
        &["generate", "-b", "3_2"],
        &["generate", "-n", " 1"],
        &["generate", "-t", "2024-01-01T00:00+09:"],
    ] {
        assert_eq!(fwid(args, "").status.code(), Some(2), "{args:?}");
    }
}

#[test]
fn failed_generation_exits_with_1() {
    let output = fwid(&["generate", "-b", "128", "-t", "2024-01-01"], "");
    assert_eq!(output.status.code(), Some(1));
    assert_eq!(
        String::from_utf8(output.stderr).unwrap(),
        "fwid: 128 bits is too small for this timestamp (need at least 160)\n"
    );
    let output = fwid(&["generate", "-t", "2000-12-31T23:59:59Z"], "");
    assert_eq!(output.status.code(), Some(1));
}

// spec/v1.md section 4: the timestamp line reports the failure; every format is still shown.
#[test]
fn inspect_shows_every_format_when_the_timestamp_does_not_convert() {
    let text = format!("0a{}", "0".repeat(126)); // lowercase, so only Hex reads it
    let output = fwid(&["inspect", &text], "");
    assert_eq!(output.status.code(), Some(0));
    let out = stdout(&output);
    assert!(out.contains("Timestamp:  timestamp does not fit in 64 bits\n"));
    assert!(out.contains(&format!("Hex:        {text}\n")));
}

#[test]
fn inspect_continues_after_a_line_that_is_not_utf8() {
    let output = fwid_bytes(&["inspect"], b"VVVVVVOZ\n\xff\xfe\nffffffff\n");
    assert_eq!(output.status.code(), Some(1));
    assert_eq!(stdout(&output).matches("Version:    1\n").count(), 2);
    assert_eq!(output.stderr.iter().filter(|&&b| b == b'\n').count(), 1);
}

#[test]
fn closed_output_exits_with_1() {
    let mut child = Command::new(env!("CARGO_BIN_EXE_fwid"))
        .args(["generate", "-n", "200000"])
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let mut first = [0u8; 1];
    std::io::Read::read_exact(child.stdout.as_mut().unwrap(), &mut first).unwrap();
    drop(child.stdout.take());
    let output = child.wait_with_output().unwrap();
    assert_eq!(output.status.code(), Some(1));
    assert!(output.stderr.is_empty());
}
