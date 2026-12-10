from __future__ import annotations

import secrets
from enum import Enum
from typing import Optional, Union
from datetime import datetime, timedelta, timezone

from .helpers import Base10, Base32Crockford, Base32Hex, Base62

class FWIDFormat(Enum):
    UNFORMATTED = "Unformatted"
    # Text
    STANDARD_TEXT = "Standard Text"
    READABLE_TEXT = "Readable Text"
    COMPACT_TEXT  = "Compact Text"
    DECIMAL = "Decimal"
    HEX = "Hex"

    @staticmethod
    def detect(arg: Union[bytes, str]) -> FWIDFormat:
        if isinstance(arg, bytes):
            return FWIDFormat.UNFORMATTED
        elif isinstance(arg, str):
            parsers = (
                (FWIDFormat.STANDARD_TEXT, FWID.from_standard_text),
                (FWIDFormat.DECIMAL, FWID.from_decimal_text),
                (FWIDFormat.HEX, FWID.from_hex_text),
                (FWIDFormat.READABLE_TEXT, FWID.from_readable_text),
                (FWIDFormat.COMPACT_TEXT, FWID.from_compact_text),
            )
            for fmt, parse in parsers:
                try:
                    parse(arg)
                except ValueError:
                    continue
                return fmt
        raise ValueError("Unknown Format")

class FWID:
    EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)
    BITS_ALIGN = 32
    __slots__ = ("raw",)

    def __init__(self, arg: Optional[Union[bytes, str, int]] = None, dt: Optional[datetime] = None):
        if arg is None:
            self.raw = FWID.generate(dt=dt)
        elif isinstance(arg, bytes):
            FWID.check_bits(len(arg) * 8)
            self.raw = arg
        elif isinstance(arg, str):
            self.raw = FWID.from_text(arg).raw
        elif isinstance(arg, int):
            self.raw = FWID.generate(arg, dt)
        else:
            raise TypeError(f"Unsupported argument type: {type(arg).__name__}")

    @staticmethod
    def check_bits(bits: int) -> None:
        if bits < FWID.BITS_ALIGN or bits % FWID.BITS_ALIGN != 0:
            raise ValueError(f"Bits must be a positive multiple of {FWID.BITS_ALIGN}")

    @staticmethod
    def epoch_ms(dt: Optional[datetime] = None) -> int:
        if dt is None:
            dt = datetime.now(timezone.utc)
        elif dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError("datetime must be timezone-aware")
        ms = (dt - FWID.EPOCH) // timedelta(milliseconds=1)
        if ms < 0:
            raise ValueError("datetime must not be before the FWID epoch (2001-01-01 00:00:00 UTC)")
        return ms

    @staticmethod
    def from_text(text: str) -> "FWID":
        for parse in (FWID.from_standard_text, FWID.from_decimal_text, FWID.from_hex_text,
                      FWID.from_readable_text, FWID.from_compact_text):
            try:
                return parse(text)
            except ValueError:
                continue
        raise ValueError("Unknown Format")

    @staticmethod
    def from_standard_text(text: str) -> "FWID":
        return FWID(Base32Hex.decode(text))

    @staticmethod
    def from_readable_text(text: str) -> "FWID":
        if text != text.lower():
            raise ValueError("Readable Text must be lowercase")
        groups = text.split("-")
        if any(len(group) != 8 for group in groups[:-1]) or not 1 <= len(groups[-1]) <= 8:
            raise ValueError("Readable Text must be split into groups of 8 characters (the last may be shorter)")
        return FWID(Base32Crockford.decode("".join(groups)))

    @staticmethod
    def from_compact_text(text: str) -> "FWID":
        return FWID(Base62.decode(text))

    @staticmethod
    def from_decimal_text(text: str) -> "FWID":
        return FWID(Base10.decode(text))

    @staticmethod
    def from_hex_text(text: str) -> "FWID":
        for ch in text:
            if ch not in "0123456789abcdefABCDEF":
                raise ValueError(f"Invalid character: {ch!r}")
        if len(text) % 2 != 0:
            raise ValueError("Hex Text length must be even")
        return FWID(bytes.fromhex(text))

    @staticmethod
    def min_bits_for_ms(ms: int) -> int:
        return max(1, (ms.bit_length() + 7) // 8) * FWID.BITS_ALIGN

    @staticmethod
    def min_bits(dt: Optional[datetime] = None) -> int:
        return FWID.min_bits_for_ms(FWID.epoch_ms(dt))

    @staticmethod
    def recommended_bits_for_ms(ms: int) -> int:
        return FWID.min_bits_for_ms(ms) + FWID.BITS_ALIGN

    @staticmethod
    def recommended_bits(dt: Optional[datetime] = None) -> int:
        return FWID.recommended_bits_for_ms(FWID.epoch_ms(dt))

    @staticmethod
    def generate(bits: Optional[int] = None, dt: Optional[datetime] = None) -> bytes:
        ms = FWID.epoch_ms(dt)
        required = FWID.min_bits_for_ms(ms)
        if bits is None:
            bits = FWID.recommended_bits_for_ms(ms)
        FWID.check_bits(bits)
        if ms.bit_length() > bits // 4:
            raise ValueError(f"{bits} bits is too small for this timestamp (need at least {required})")
        return ms.to_bytes(bits // 32, "big") + secrets.token_bytes(bits // 32 * 3)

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
            return FWID.EPOCH + timedelta(milliseconds=self.timestamp_ms)
        except OverflowError:
            raise ValueError("timestamp is out of the range of datetime") from None

    def text(self, format: FWIDFormat = FWIDFormat.STANDARD_TEXT) -> str:
        if format == FWIDFormat.STANDARD_TEXT:
            return self.standard_text
        if format == FWIDFormat.READABLE_TEXT:
            return self.readable_text
        if format == FWIDFormat.COMPACT_TEXT:
            return self.compact_text
        if format == FWIDFormat.DECIMAL:
            return self.decimal_text
        if format == FWIDFormat.HEX:
            return self.hex_text
        raise ValueError(f"Format '{format.value}' is not Text-based Format")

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
        return f"FWID({self.standard_text!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FWID):
            return NotImplemented
        return self.raw == other.raw

    def __hash__(self) -> int:
        return hash(self.raw)
