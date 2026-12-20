from __future__ import annotations

import argparse
import os
import sys
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import ClassVar, Dict, Iterator, List, Optional, Sequence, Tuple, Type

from .versions import FWID1, FWID1Format

class CLIVersion(ABC):
    """What the command line needs from one FWID version.

    The options shared by every version (--spec, --format, --count, --time)
    belong to CLI. A version adds only what is its own: its generate options,
    its format names, and the lines inspect prints for it.
    """

    VERSION: ClassVar[int]
    DEFAULT_FORMAT: ClassVar[str]

    @classmethod
    @abstractmethod
    def formats(cls) -> Tuple[str, ...]:
        """Names accepted by --format, in the order help shows them."""

    @classmethod
    @abstractmethod
    def add_generate_arguments(cls, parser: argparse.ArgumentParser) -> List[argparse.Action]:
        """Adds this version's generate options and returns them.

        Each option's dest must start with "v<VERSION>_" so that versions
        never share a dest.
        """

    @classmethod
    @abstractmethod
    def generate(cls, args: argparse.Namespace, format: str, count: int, time: Optional[datetime]) -> Iterator[str]:
        """Yields count identifiers as text; raises ValueError on failure."""

    @classmethod
    @abstractmethod
    def describe(cls, text: str) -> List[Tuple[str, str]]:
        """Returns (label, value) lines for an identifier in text; raises ValueError on failure."""

class CLIVersion1(CLIVersion):
    VERSION: ClassVar[int] = FWID1.VERSION
    DEFAULT_FORMAT: ClassVar[str] = "standard"
    FORMATS: ClassVar[Dict[str, FWID1Format]] = {
        "standard": FWID1Format.STANDARD_TEXT,
        "readable": FWID1Format.READABLE_TEXT,
        "compact": FWID1Format.COMPACT_TEXT,
        "decimal": FWID1Format.DECIMAL,
        "hex": FWID1Format.HEX,
    }

    @classmethod
    def formats(cls) -> Tuple[str, ...]:
        return tuple(cls.FORMATS)

    @classmethod
    def add_generate_arguments(cls, parser: argparse.ArgumentParser) -> List[argparse.Action]:
        # A mutually exclusive group cannot have a title, so it goes in a titled group.
        group = parser.add_argument_group("FWID v1 options").add_mutually_exclusive_group()
        return [
            group.add_argument("-b", "--bits", dest="v1_bits", type=CLI.positive_int, default=None, metavar="BITS",
                               help="total bit length, a multiple of %d (default: the recommended number of bits)" % FWID1.BITS_ALIGN),
            group.add_argument("--minimal", dest="v1_minimal", action="store_true",
                               help="use the smallest bit length that fits the timestamp instead of the recommended one"),
        ]

    @classmethod
    def generate(cls, args: argparse.Namespace, format: str, count: int, time: Optional[datetime]) -> Iterator[str]:
        fmt = cls.FORMATS[format]
        bits: Optional[int] = args.v1_bits
        if bits is None and args.v1_minimal:
            bits = FWID1.min_bits(time)
        for _ in range(count):
            yield FWID1(bits, time).text(fmt)

    @classmethod
    def describe(cls, text: str) -> List[Tuple[str, str]]:
        fmt, fwid = FWID1.parse(text)
        # spec/v1.md section 4: a timestamp that does not convert is reported
        # in its line, and the identifier is still shown in every format.
        try:
            # str() refuses integers of more than sys.get_int_max_str_digits() digits.
            ms: Optional[str] = str(fwid.timestamp_ms)
        except ValueError:
            ms = None
        try:
            timestamp = f"{fwid.timestamp.isoformat(timespec='milliseconds')} ({ms} ms)"
        except ValueError as e:
            timestamp = str(e) if ms is None else f"{e} ({ms} ms)"
        return [
            ("Format", fmt.value),
            ("Bits", f"{fwid.bits} (timestamp {fwid.bits_timestamp}, random {fwid.bits_random})"),
            ("Timestamp", timestamp),
            ("Standard", fwid.standard_text),
            ("Readable", fwid.readable_text),
            ("Compact", fwid.compact_text),
            ("Decimal", fwid.decimal_text),
            ("Hex", fwid.hex_text),
        ]

class CLI:
    # Every supported version, oldest first. The last one is the default.
    VERSIONS: ClassVar[Tuple[Type[CLIVersion], ...]] = (CLIVersion1,)
    LABEL_WIDTH: ClassVar[int] = 12
    # Stripped from each line of standard input: ASCII whitespace only, as in the Rust tool.
    WHITESPACE: ClassVar[str] = " \t\n\r\x0b\x0c"

    @staticmethod
    def latest() -> Type[CLIVersion]:
        return CLI.VERSIONS[-1]

    @staticmethod
    def version(number: int) -> Type[CLIVersion]:
        for version in CLI.VERSIONS:
            if version.VERSION == number:
                return version
        raise ValueError(f"unknown FWID version: {number}")

    @staticmethod
    def parse_datetime(text: str) -> datetime:
        try:
            dt = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"invalid ISO 8601 datetime: {text!r}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    @staticmethod
    def positive_int(text: str) -> int:
        # ASCII digits with an optional sign only: int() would also take "3_2",
        # surrounding spaces and non-ASCII digits, which the Rust tool refuses.
        digits = text[1:] if text[:1] in ("+", "-") else text
        if not (digits.isascii() and digits.isdigit()):
            raise argparse.ArgumentTypeError(f"invalid integer: {text!r}")
        value = int(text)
        if value < 1:
            raise argparse.ArgumentTypeError("must be 1 or greater")
        return value

    @staticmethod
    def add_spec_argument(parser: argparse.ArgumentParser) -> None:
        numbers = [version.VERSION for version in CLI.VERSIONS]
        parser.add_argument("-s", "--spec", type=int, choices=numbers, default=CLI.latest().VERSION, metavar="VERSION",
                            help="FWID specification version: %s (default: %d, the latest)"
                                 % (", ".join(map(str, numbers)), CLI.latest().VERSION))

    @staticmethod
    def parser() -> Tuple[argparse.ArgumentParser, Dict[int, List[argparse.Action]]]:
        """Returns the parser and, for each version, the generate options it added."""
        parser = argparse.ArgumentParser(prog="fwid", description="Generate and inspect FWIDs (FourWord Identifiers).")
        sub = parser.add_subparsers(dest="command", metavar="COMMAND")
        sub.required = True

        formats: List[str] = []
        for version in CLI.VERSIONS:
            formats += [name for name in version.formats() if name not in formats]

        gen = sub.add_parser("generate", aliases=("g",), help="generate FWIDs")
        CLI.add_spec_argument(gen)
        gen.add_argument("-f", "--format", choices=formats, default=None,
                         help="output format; the choices depend on --spec (default: %s)" % CLI.latest().DEFAULT_FORMAT)
        gen.add_argument("-n", "--count", type=CLI.positive_int, default=1,
                         help="number of FWIDs to generate (default: 1)")
        gen.add_argument("-t", "--time", type=CLI.parse_datetime, default=None, metavar="DATETIME",
                         help="ISO 8601 timestamp to embed; naive values are UTC (default: now)")
        options = {version.VERSION: version.add_generate_arguments(gen) for version in CLI.VERSIONS}
        gen.set_defaults(run=CLI.generate, command_parser=gen)

        ins = sub.add_parser("inspect", aliases=("i",), help="show the contents of FWIDs")
        CLI.add_spec_argument(ins)
        ins.add_argument("ids", nargs="*", metavar="FWID",
                         help="FWIDs in any text format; read from standard input, one per line, if omitted or '-'")
        ins.set_defaults(run=CLI.inspect, command_parser=ins)
        return parser, options

    @staticmethod
    def check_generate(args: argparse.Namespace, options: Dict[int, List[argparse.Action]]) -> Optional[str]:
        """Returns why the generate options do not fit the selected version, or None if they do."""
        version = CLI.version(args.spec)
        if args.format is not None and args.format not in version.formats():
            return f"format {args.format!r} is not available in FWID v{version.VERSION}"
        for number, actions in options.items():
            if number == version.VERSION:
                continue
            for action in actions:
                if getattr(args, action.dest) != action.default:
                    return f"{'/'.join(action.option_strings)} is not available in FWID v{version.VERSION}"
        return None

    @staticmethod
    def generate(args: argparse.Namespace) -> int:
        version = CLI.version(args.spec)
        format = args.format if args.format is not None else version.DEFAULT_FORMAT
        for text in version.generate(args, format, args.count, args.time):
            print(text)
        return 0

    @staticmethod
    def stdin_texts() -> Iterator[str]:
        """The non-blank lines of standard input, stripped, one at a time.

        A line that is not UTF-8 is still one identifier, which fails to parse.
        """
        for line in sys.stdin.buffer:
            text = line.decode("utf-8", "replace").strip(CLI.WHITESPACE)
            if text:
                yield text

    @staticmethod
    def inspect(args: argparse.Namespace) -> int:
        version = CLI.version(args.spec)
        texts: Iterator[str] = CLI.stdin_texts() if not args.ids or args.ids == ["-"] else iter(args.ids)
        status = 0
        for i, text in enumerate(texts):
            if i > 0:
                print()
            try:
                lines = [("Version", str(version.VERSION))] + version.describe(text)
            except ValueError as e:
                print(f"fwid: {text}: {e}", file=sys.stderr)
                status = 1
                continue
            for label, value in lines:
                print(f"{label + ':':<{CLI.LABEL_WIDTH}}{value}")
        return status

    @staticmethod
    def main(argv: Optional[Sequence[str]] = None) -> None:
        parser, options = CLI.parser()
        args = parser.parse_args(argv)
        if args.run is CLI.generate:
            problem = CLI.check_generate(args, options)
            if problem is not None:
                args.command_parser.error(problem)
        try:
            code = args.run(args)
            # Flushed here, so that a closed pipe is seen here and not at exit.
            sys.stdout.flush()
        except ValueError as e:
            print(f"fwid: {e}", file=sys.stderr)
            code = 1
        except BrokenPipeError:
            # As the Python documentation (signal module, "Note on SIGPIPE")
            # advises: send the rest of the output nowhere, so that the flush
            # at exit does not fail again. Either stream may be the closed one.
            devnull = os.open(os.devnull, os.O_WRONLY)
            for stream in (sys.stdout, sys.stderr):
                os.dup2(devnull, stream.fileno())
            os.close(devnull)
            code = 1
        sys.exit(code)

def main(argv: Optional[Sequence[str]] = None) -> None:
    CLI.main(argv)
