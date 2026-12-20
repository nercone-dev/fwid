use std::ffi::OsString;
use std::io::{self, BufRead, Write};
use std::time::SystemTime;

use clap::builder::{PossibleValuesParser, RangedU64ValueParser};
use clap::error::ErrorKind;
use clap::{Args, CommandFactory, Parser, Subcommand};
use fwid::helpers::ISO8601;
use fwid::{Error, FWID1, FWID1Format};

/// Generate and inspect FWIDs (FourWord Identifiers).
#[derive(Parser)]
#[command(
    name = "fwid",
    subcommand_required = true,
    arg_required_else_help = true
)]
pub struct Arguments {
    #[command(subcommand)]
    pub command: Command,
}

#[derive(Subcommand)]
pub enum Command {
    /// generate FWIDs
    #[command(visible_alias = "g")]
    Generate(GenerateArguments),
    /// show the contents of FWIDs
    #[command(visible_alias = "i")]
    Inspect(InspectArguments),
}

/// The generate options. Those shared by every version come first; each
/// version's own options are flattened in from its own struct.
#[derive(Args)]
pub struct GenerateArguments {
    /// FWID specification version (default: the latest)
    #[arg(short, long, value_name = "VERSION", value_parser = CLI::parse_spec)]
    pub spec: Option<u32>,
    /// output format; the choices depend on --spec (default: the version's default)
    #[arg(short, long, value_parser = PossibleValuesParser::new(CLI::format_names()))]
    pub format: Option<String>,
    /// number of FWIDs to generate
    #[arg(short = 'n', long, default_value_t = 1, value_parser = RangedU64ValueParser::<u64>::new().range(1..))]
    pub count: u64,
    /// ISO 8601 timestamp to embed; naive values are UTC (default: now)
    #[arg(short, long, value_name = "DATETIME", value_parser = CLI::parse_time)]
    pub time: Option<SystemTime>,
    #[command(flatten)]
    pub v1: V1GenerateArguments,
}

#[derive(Args)]
#[command(next_help_heading = "FWID v1 options")]
pub struct V1GenerateArguments {
    /// total bit length, a multiple of 32 (default: the recommended number of bits)
    #[arg(short, long, value_parser = RangedU64ValueParser::<usize>::new().range(1..))]
    pub bits: Option<usize>,
    /// use the smallest bit length that fits the timestamp instead of the recommended one
    #[arg(long, conflicts_with = "bits")]
    pub minimal: bool,
}

#[derive(Args)]
pub struct InspectArguments {
    /// FWID specification version (default: the latest)
    #[arg(short, long, value_name = "VERSION", value_parser = CLI::parse_spec)]
    pub spec: Option<u32>,
    /// FWIDs in any text format; read from standard input, one per line, if omitted or '-'
    #[arg(value_name = "FWID")]
    pub ids: Vec<String>,
}

/// What the command line needs from one FWID version.
///
/// The options shared by every version (--spec, --format, --count, --time)
/// belong to CLI. A version adds only what is its own: its generate options
/// (a struct flattened into [`GenerateArguments`]), its format names, and the
/// lines inspect prints for it.
pub trait CLIVersion: Sync {
    fn version(&self) -> u32;
    fn default_format(&self) -> &'static str;
    /// Names accepted by --format, in the order help shows them.
    fn formats(&self) -> Vec<&'static str>;
    /// The command-line name of the first of this version's own generate
    /// options that `args` gives, if any.
    fn given_option(&self, args: &GenerateArguments) -> Option<&'static str>;
    /// Yields `count` identifiers as text; stops at the first error.
    fn generate<'a>(
        &self,
        args: &'a GenerateArguments,
        format: &str,
        count: u64,
        time: Option<SystemTime>,
    ) -> Box<dyn Iterator<Item = Result<String, Error>> + 'a>;
    /// The (label, value) lines for an identifier in text.
    fn describe(&self, text: &str) -> Result<Vec<(&'static str, String)>, Error>;
}

pub struct CLIVersion1;

impl CLIVersion1 {
    const FORMATS: [(&'static str, FWID1Format); 5] = [
        ("standard", FWID1Format::StandardText),
        ("readable", FWID1Format::ReadableText),
        ("compact", FWID1Format::CompactText),
        ("decimal", FWID1Format::Decimal),
        ("hex", FWID1Format::Hex),
    ];

    fn format(name: &str) -> Option<FWID1Format> {
        Self::FORMATS
            .iter()
            .find(|(n, _)| *n == name)
            .map(|&(_, format)| format)
    }
}

impl CLIVersion for CLIVersion1 {
    fn version(&self) -> u32 {
        FWID1::VERSION
    }

    fn default_format(&self) -> &'static str {
        "standard"
    }

    fn formats(&self) -> Vec<&'static str> {
        Self::FORMATS.iter().map(|&(name, _)| name).collect()
    }

    fn given_option(&self, args: &GenerateArguments) -> Option<&'static str> {
        if args.v1.bits.is_some() {
            Some("-b/--bits")
        } else if args.v1.minimal {
            Some("--minimal")
        } else {
            None
        }
    }

    fn generate<'a>(
        &self,
        args: &'a GenerateArguments,
        format: &str,
        count: u64,
        time: Option<SystemTime>,
    ) -> Box<dyn Iterator<Item = Result<String, Error>> + 'a> {
        let Some(format) = Self::format(format) else {
            return Box::new(std::iter::once(Err(Error::UnknownFormat)));
        };
        // clap rejects --bits together with --minimal.
        let bits = if args.v1.minimal {
            match FWID1::min_bits(time) {
                Ok(bits) => Some(bits),
                Err(e) => return Box::new(std::iter::once(Err(e))),
            }
        } else {
            args.v1.bits
        };
        Box::new(
            (0..count).map(move |_| FWID1::generate(bits, time).and_then(|id| id.text(format))),
        )
    }

    fn describe(&self, text: &str) -> Result<Vec<(&'static str, String)>, Error> {
        let (format, id) = FWID1::parse(text)?;
        // spec/v1.md section 4: a timestamp that does not convert is reported
        // in its line, and the identifier is still shown in every format.
        let timestamp = match (id.timestamp_ms(), id.timestamp()) {
            (Ok(ms), Ok(time)) => format!("{} ({ms} ms)", ISO8601::format(time)),
            (Ok(ms), Err(e)) => format!("{e} ({ms} ms)"),
            (Err(e), _) => e.to_string(),
        };
        Ok(vec![
            ("Format", format.name().to_owned()),
            (
                "Bits",
                format!(
                    "{} (timestamp {}, random {})",
                    id.bits(),
                    id.bits_timestamp(),
                    id.bits_random()
                ),
            ),
            ("Timestamp", timestamp),
            ("Standard", id.standard_text()),
            ("Readable", id.readable_text()),
            ("Compact", id.compact_text()),
            ("Decimal", id.decimal_text()),
            ("Hex", id.hex_text()),
        ])
    }
}

// CLI, not Cli: acronyms are written in capitals throughout the project.
#[allow(clippy::upper_case_acronyms)]
pub struct CLI;

impl CLI {
    /// Every supported version, oldest first. The last one is the default.
    pub const VERSIONS: &'static [&'static dyn CLIVersion] = &[&CLIVersion1];
    pub const LABEL_WIDTH: usize = 12;
    /// Stripped from each line of standard input: ASCII whitespace only, as in the Python tool.
    pub const WHITESPACE: [char; 6] = [' ', '\t', '\n', '\r', '\x0b', '\x0c'];

    pub fn latest() -> &'static dyn CLIVersion {
        Self::VERSIONS[Self::VERSIONS.len() - 1]
    }

    pub fn version(number: Option<u32>) -> Option<&'static dyn CLIVersion> {
        match number {
            None => Some(Self::latest()),
            Some(number) => Self::VERSIONS
                .iter()
                .copied()
                .find(|v| v.version() == number),
        }
    }

    pub fn parse_spec(text: &str) -> Result<u32, String> {
        let available: Vec<String> = Self::VERSIONS
            .iter()
            .map(|v| v.version().to_string())
            .collect();
        text.parse::<u32>()
            .ok()
            .filter(|&number| Self::version(Some(number)).is_some())
            .ok_or_else(|| {
                format!(
                    "invalid choice: {text:?} (choose from {})",
                    available.join(", ")
                )
            })
    }

    pub fn parse_time(text: &str) -> Result<SystemTime, String> {
        ISO8601::parse(text).map_err(|_| format!("invalid ISO 8601 datetime: {text:?}"))
    }

    /// Every version's format names, without repeats.
    pub fn format_names() -> Vec<&'static str> {
        let mut names: Vec<&'static str> = Vec::new();
        for version in Self::VERSIONS {
            for name in version.formats() {
                if !names.contains(&name) {
                    names.push(name);
                }
            }
        }
        names
    }

    /// Why the generate options do not fit the selected version, or `None` if they do.
    pub fn check_generate(version: &dyn CLIVersion, args: &GenerateArguments) -> Option<String> {
        if let Some(format) = &args.format {
            if !version.formats().contains(&format.as_str()) {
                return Some(format!(
                    "format {format:?} is not available in FWID v{}",
                    version.version()
                ));
            }
        }
        Self::VERSIONS
            .iter()
            .filter(|other| other.version() != version.version())
            .find_map(|other| other.given_option(args))
            .map(|option| format!("{option} is not available in FWID v{}", version.version()))
    }

    pub fn generate(
        version: &dyn CLIVersion,
        args: &GenerateArguments,
        out: &mut impl Write,
        err: &mut impl Write,
    ) -> io::Result<u8> {
        let format = args.format.as_deref().unwrap_or(version.default_format());
        for text in version.generate(args, format, args.count, args.time) {
            match text {
                Ok(text) => writeln!(out, "{text}")?,
                Err(e) => {
                    writeln!(err, "fwid: {e}")?;
                    return Ok(1);
                }
            }
        }
        Ok(0)
    }

    pub fn inspect(
        version: &dyn CLIVersion,
        args: InspectArguments,
        stdin: &mut impl BufRead,
        out: &mut impl Write,
        err: &mut impl Write,
    ) -> io::Result<u8> {
        let mut status = 0;
        let mut first = true;
        if args.ids.is_empty() || args.ids == ["-"] {
            // One line at a time, so a long input is never held whole and
            // each result appears as soon as its line is read. A line that
            // is not UTF-8 is still one identifier, which fails to parse.
            let mut line = Vec::new();
            loop {
                line.clear();
                if stdin.read_until(b'\n', &mut line)? == 0 {
                    break;
                }
                let text = String::from_utf8_lossy(&line);
                let text = text.trim_matches(&Self::WHITESPACE[..]);
                if !text.is_empty() {
                    status |= Self::inspect_one(version, text, &mut first, out, err)?;
                    // Each result is shown before the next line is read.
                    out.flush()?;
                }
            }
        } else {
            for text in &args.ids {
                status |= Self::inspect_one(version, text, &mut first, out, err)?;
            }
        }
        Ok(status)
    }

    /// Prints the fields of one identifier, or its error; returns the exit status for it.
    pub fn inspect_one(
        version: &dyn CLIVersion,
        text: &str,
        first: &mut bool,
        out: &mut impl Write,
        err: &mut impl Write,
    ) -> io::Result<u8> {
        if !*first {
            writeln!(out)?;
        }
        *first = false;
        let lines = match version.describe(text) {
            Ok(lines) => lines,
            Err(e) => {
                writeln!(err, "fwid: {text}: {e}")?;
                return Ok(1);
            }
        };
        writeln!(
            out,
            "{:<width$}{}",
            "Version:",
            version.version(),
            width = Self::LABEL_WIDTH
        )?;
        for (label, value) in lines {
            writeln!(
                out,
                "{:<width$}{value}",
                format!("{label}:"),
                width = Self::LABEL_WIDTH
            )?;
        }
        Ok(0)
    }

    /// Reports a usage error the way clap does for `subcommand`.
    fn usage_error(subcommand: &str, message: String, err: &mut impl Write) -> u8 {
        let mut command = Arguments::command();
        let text = match command.find_subcommand_mut(subcommand) {
            Some(command) => command
                .error(ErrorKind::ArgumentConflict, message)
                .render()
                .to_string(),
            None => format!("error: {message}\n"),
        };
        let _ = write!(err, "{text}");
        2
    }

    /// Runs the command line with `args` (without the program name) and returns the exit status:
    /// 0 on success, 1 if any operation failed, 2 for a malformed command line.
    pub fn run(
        args: impl IntoIterator<Item = OsString>,
        stdin: &mut impl BufRead,
        out: &mut impl Write,
        err: &mut impl Write,
    ) -> u8 {
        let program = OsString::from("fwid");
        let parsed = match Arguments::try_parse_from(std::iter::once(program).chain(args)) {
            Ok(parsed) => parsed,
            Err(e) => {
                let status = u8::try_from(e.exit_code()).unwrap_or(2);
                let text = e.render().to_string();
                let _ = if status == 0 {
                    write!(out, "{text}")
                } else {
                    write!(err, "{text}")
                };
                return status;
            }
        };
        let result = match parsed.command {
            Command::Generate(args) => {
                // parse_spec has accepted only registered versions.
                let version = Self::version(args.spec).unwrap_or(Self::latest());
                if let Some(problem) = Self::check_generate(version, &args) {
                    return Self::usage_error("generate", problem, err);
                }
                Self::generate(version, &args, out, err)
            }
            Command::Inspect(args) => {
                let version = Self::version(args.spec).unwrap_or(Self::latest());
                Self::inspect(version, args, stdin, out, err)
            }
        };
        // A closed pipe or an unwritable stream is a failure, but not worth a message.
        result.unwrap_or(1)
    }
}
