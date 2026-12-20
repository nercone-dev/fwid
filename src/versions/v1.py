from __future__ import annotations

import functools
import secrets
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import ClassVar, Optional, Tuple, Union

from ..helpers import Base10, Base32Crockford, Base32Hex, Base62
from .base import FWIDBase

class FWID1Format(Enum):
    UNFORMATTED = "Unformatted"
    # Text
    STANDARD_TEXT = "Standard Text"
    READABLE_TEXT = "Readable Text"
    COMPACT_TEXT = "Compact Text"
    DECIMAL = "Decimal"
    HEX = "Hex"

    @staticmethod
    def detect(arg: Union[bytes, str]) -> FWID1Format:
        if isinstance(arg, bytes):
            FWID1.check_bits(len(arg) * 8)
            return FWID1Format.UNFORMATTED
        if isinstance(arg, str):
            return FWID1.parse(arg)[0]
        raise ValueError("Unknown Format")

@functools.total_ordering
class FWID1(FWIDBase):
    """An FWID as defined by spec/v1.md.

    Values compare by their bytes, so identifiers of equal length sort by time.
    """

    VERSION: ClassVar[int] = 1
    EPOCH: ClassVar[datetime] = datetime(2001, 1, 1, tzinfo=timezone.utc)
    BITS_ALIGN: ClassVar[int] = 32
    # The order in which parse() tries the text formats (spec/v1.md section 5.7).
    DETECTION_ORDER: ClassVar[Tuple[FWID1Format, ...]] = (
        FWID1Format.STANDARD_TEXT,
        FWID1Format.DECIMAL,
        FWID1Format.HEX,
        FWID1Format.READABLE_TEXT,
        FWID1Format.COMPACT_TEXT,
    )
    __slots__ = ("raw",)

    def __init__(self, arg: Optional[Union[bytes, str, int]] = None, dt: Optional[datetime] = None) -> None:
        """FWID1() or FWID1(bits, dt) generates; FWID1(raw) and FWID1(text) read an existing identifier."""
        self.raw: bytes
        if isinstance(arg, (bytes, str)) and dt is not None:
            raise TypeError("dt applies only to generation, not to bytes or text")
        if arg is None:
            self.raw = type(self).generate(dt=dt)
        elif isinstance(arg, bytes):
            type(self).check_bits(len(arg) * 8)
            self.raw = bytes(arg)
        elif isinstance(arg, str):
            self.raw = type(self).from_text(arg).raw
        elif isinstance(arg, int) and not isinstance(arg, bool):
            self.raw = type(self).generate(arg, dt)
        else:
            raise TypeError(f"Unsupported argument type: {type(arg).__name__}")

    @classmethod
    def check_bits(cls, bits: int) -> None:
        if bits < cls.BITS_ALIGN or bits % cls.BITS_ALIGN != 0:
            raise ValueError(f"Bits must be a positive multiple of {cls.BITS_ALIGN}")

    @classmethod
    def epoch_ms(cls, dt: Optional[datetime] = None) -> int:
        if dt is None:
            dt = datetime.now(timezone.utc)
        elif dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError("datetime must be timezone-aware")
        ms = (dt - cls.EPOCH) // timedelta(milliseconds=1)
        if ms < 0:
            raise ValueError("datetime must not be before the FWID epoch (2001-01-01 00:00:00 UTC)")
        return ms

    @classmethod
    def parse(cls, text: str) -> Tuple[FWID1Format, FWID1]:
        """Parses text in any text format and reports which one matched (spec/v1.md section 5.7)."""
        for fmt in cls.DETECTION_ORDER:
            try:
                return fmt, cls.from_text_as(text, fmt)
            except ValueError:
                continue
        raise ValueError("Unknown Format")

    @classmethod
    def from_text_as(cls, text: str, format: FWID1Format) -> FWID1:
        """Parses text in the given format only; the inverse of text()."""
        if format == FWID1Format.STANDARD_TEXT:
            return cls.from_standard_text(text)
        if format == FWID1Format.READABLE_TEXT:
            return cls.from_readable_text(text)
        if format == FWID1Format.COMPACT_TEXT:
            return cls.from_compact_text(text)
        if format == FWID1Format.DECIMAL:
            return cls.from_decimal_text(text)
        if format == FWID1Format.HEX:
            return cls.from_hex_text(text)
        raise ValueError("Format is not Text-based Format")

    @classmethod
    def from_text(cls, text: str) -> FWID1:
        return cls.parse(text)[1]

    @classmethod
    def from_standard_text(cls, text: str) -> FWID1:
        return cls(Base32Hex.decode(text))

    @classmethod
    def from_readable_text(cls, text: str) -> FWID1:
        if text != text.lower():
            raise ValueError("Readable Text must be lowercase")
        groups = text.split("-")
        if any(len(group) != 8 for group in groups[:-1]) or not 1 <= len(groups[-1]) <= 8:
            raise ValueError("Readable Text must be split into groups of 8 characters (the last may be shorter)")
        return cls(Base32Crockford.decode("".join(groups)))

    @classmethod
    def from_compact_text(cls, text: str) -> FWID1:
        return cls(Base62.decode(text))

    @classmethod
    def from_decimal_text(cls, text: str) -> FWID1:
        return cls(Base10.decode(text))

    @classmethod
    def from_hex_text(cls, text: str) -> FWID1:
        for ch in text:
            if ch not in "0123456789abcdefABCDEF":
                raise ValueError(f"Invalid character: {ch!r}")
        if len(text) % 2 != 0:
            raise ValueError("Hex Text length must be even")
        return cls(bytes.fromhex(text))

    @classmethod
    def min_bits_for_ms(cls, ms: int) -> int:
        """Smallest bit length whose timestamp field holds ms."""
        return max(1, (ms.bit_length() + 7) // 8) * cls.BITS_ALIGN

    @classmethod
    def min_bits(cls, dt: Optional[datetime] = None) -> int:
        """Smallest bit length that fits the timestamp of dt (default: now)."""
        return cls.min_bits_for_ms(cls.epoch_ms(dt))

    @classmethod
    def recommended_bits_for_ms(cls, ms: int) -> int:
        """Recommended bit length for ms: the smallest that fits plus 32 (spec/v1.md section 1)."""
        return cls.min_bits_for_ms(ms) + cls.BITS_ALIGN

    @classmethod
    def recommended_bits(cls, dt: Optional[datetime] = None) -> int:
        """Recommended bit length for the timestamp of dt (default: now)."""
        return cls.recommended_bits_for_ms(cls.epoch_ms(dt))

    @classmethod
    def generate(cls, bits: Optional[int] = None, dt: Optional[datetime] = None) -> bytes:
        """The raw bytes of a new FWID of bits bits (default: the recommended number) for dt (default: now)."""
        ms = cls.epoch_ms(dt)
        required = cls.min_bits_for_ms(ms)
        if bits is None:
            bits = cls.recommended_bits_for_ms(ms)
        cls.check_bits(bits)
        if bits < required:
            raise ValueError(f"{bits} bits is too small for this timestamp (need at least {required})")
        try:
            return ms.to_bytes(bits // 32, "big") + secrets.token_bytes(bits // 32 * 3)
        except (MemoryError, OverflowError):
            raise ValueError("size is too large") from None

    @property
    def bits(self) -> int:
        return len(self.raw) * 8

    @property
    def bits_timestamp(self) -> int:
        return self.bits // 4

    @property
    def bits_random(self) -> int:
        return (self.bits // 4) * 3

    @property
    def timestamp_ms(self) -> int:
        return int.from_bytes(self.raw[:self.bits_timestamp // 8], "big")

    @property
    def timestamp(self) -> datetime:
        try:
            return self.EPOCH + timedelta(milliseconds=self.timestamp_ms)
        except OverflowError:
            raise ValueError("timestamp is out of the range of datetime") from None

    def text(self, format: FWID1Format = FWID1Format.STANDARD_TEXT) -> str:
        if format == FWID1Format.STANDARD_TEXT:
            return self.standard_text
        if format == FWID1Format.READABLE_TEXT:
            return self.readable_text
        if format == FWID1Format.COMPACT_TEXT:
            return self.compact_text
        if format == FWID1Format.DECIMAL:
            return self.decimal_text
        if format == FWID1Format.HEX:
            return self.hex_text
        raise ValueError("Format is not Text-based Format")

    @property
    def standard_text(self) -> str:
        return Base32Hex.encode(self.raw)

    @property
    def readable_text(self) -> str:
        standard = Base32Crockford.encode(self.raw).lower()
        return "-".join(standard[i:i + 8] for i in range(0, len(standard), 8))

    @property
    def compact_text(self) -> str:
        return Base62.encode(self.raw)

    @property
    def decimal_text(self) -> str:
        return Base10.encode(self.raw)

    @property
    def hex_text(self) -> str:
        return self.raw.hex()

    def __bytes__(self) -> bytes:
        return self.raw

    def __str__(self) -> str:
        return self.text()

    def __repr__(self) -> str:
        return f"FWID1({self.standard_text!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FWID1):
            return NotImplemented
        return self.raw == other.raw

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, FWID1):
            return NotImplemented
        return self.raw < other.raw

    def __hash__(self) -> int:
        return hash(self.raw)
