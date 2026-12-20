"""FWID v1 (spec/v1.md) through the Python library."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Type

import pytest

from fwid import FWID, FWID1, FWID1Format, FWIDBase, FWIDFormat
from fwid.helpers import Base10, Base32Crockford, Base32Hex, Base62, Radix

TESTDATA = Path(__file__).resolve().parent.parent / "testdata"
EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)
T2024 = datetime(2024, 1, 1, tzinfo=timezone.utc)
T2024_MS = 725_760_000_000

def rows(name: str) -> Iterator[str]:
    for line in (TESTDATA / name).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            yield line

VECTORS: List[List[str]] = [row.split("\t") for row in rows("vectors.tsv")]
INVALID: List[str] = list(rows("invalid.tsv"))

def test_vectors_exist() -> None:
    assert VECTORS and INVALID

@pytest.mark.parametrize("row", VECTORS, ids=lambda row: row[0][:16])
def test_shared_vectors(row: List[str]) -> None:
    raw = bytes.fromhex(row[0])
    fwid = FWID1(raw)
    assert fwid.standard_text == row[1]
    assert fwid.readable_text == row[2]
    assert fwid.compact_text == row[3]
    assert fwid.decimal_text == row[4]
    assert fwid.hex_text == row[5]
    if row[6] != "-":
        assert fwid.timestamp_ms == int(row[6])
    # Each column through its own format's parser; detection is tested separately.
    columns = (
        (row[1], FWID1Format.STANDARD_TEXT),
        (row[2], FWID1Format.READABLE_TEXT),
        (row[3], FWID1Format.COMPACT_TEXT),
        (row[4], FWID1Format.DECIMAL),
        (row[5], FWID1Format.HEX),
    )
    for text, fmt in columns:
        assert bytes(FWID1.from_text_as(text, fmt)) == raw
        assert FWID1.from_text_as(text, fmt).text(fmt) == text

@pytest.mark.parametrize("text", INVALID + [""])
def test_invalid_texts_are_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        FWID1.from_text(text)
    with pytest.raises(ValueError):
        FWID1Format.detect(text)

# spec/v1.md section 5.7: Standard, Decimal, Hex, Readable, Compact; the first that accepts wins.
@pytest.mark.parametrize("text, fmt", [
    ("VVVVVVOZ", FWID1Format.STANDARD_TEXT),
    ("0" * 32, FWID1Format.STANDARD_TEXT),  # also Hex (16 bytes)
    ("0" * 49, FWID1Format.DECIMAL),  # also Compact Text (36 bytes)
    ("1" * 10, FWID1Format.DECIMAL),
    ("deadBEEF", FWID1Format.HEX),
    ("ffffffff", FWID1Format.HEX),
    ("zzzzzzr", FWID1Format.READABLE_TEXT),
    ("4gfFC3", FWID1Format.COMPACT_TEXT),
])
def test_detection_order(text: str, fmt: FWID1Format) -> None:
    assert FWID1Format.detect(text) == fmt
    assert FWID1.parse(text)[0] == fmt
    assert FWID1.parse(text)[1] == FWID1.from_text_as(text, fmt)

def test_detect_bytes_is_unformatted() -> None:
    assert FWID1Format.detect(b"\0\0\0\0") == FWID1Format.UNFORMATTED

def test_readable_text_rules() -> None:
    fwid = FWID1(bytes(range(1, 13)))
    readable = fwid.readable_text
    groups = readable.split("-")
    assert all(len(group) == 8 for group in groups[:-1]) and 1 <= len(groups[-1]) <= 8
    assert readable == readable.lower()
    assert FWID1.from_readable_text(readable) == fwid
    # Crockford aliases decode; uppercase, misplaced hyphens and U+017F do not.
    assert FWID1.from_readable_text("oooooo0") == FWID1(b"\0\0\0\0")
    for text in ("ZZZZZZR", "zzzzzzr-", "zzzz-zzzr", "\u017f000000", "u000000"):
        with pytest.raises(ValueError):
            FWID1.from_readable_text(text)

def test_hex_text_rules() -> None:
    fwid = FWID1(b"\xde\xad\xbe\xef")
    assert fwid.hex_text == "deadbeef"
    assert FWID1.from_hex_text("DEADBEEF") == fwid
    assert fwid.decimal_text == "3735928559"
    assert FWID1.from_decimal_text("3735928559") == fwid
    for text in ("deadbee", "deadbeef0102", "deadbeeg"):
        with pytest.raises(ValueError):
            FWID1.from_hex_text(text)
    with pytest.raises(ValueError):
        FWID1.from_decimal_text("4294967296")

def test_generate_layout() -> None:
    assert FWID1.epoch_ms(T2024) == T2024_MS
    assert FWID1.min_bits(T2024) == 160
    assert FWID1.recommended_bits(T2024) == 192
    for bits in range(160, 513, 32):
        fwid = FWID1(bits, T2024)
        assert fwid.bits == bits
        assert fwid.bits_timestamp == bits // 4
        assert fwid.bits_random == bits // 4 * 3
        assert fwid.timestamp_ms == T2024_MS
        assert fwid.timestamp == T2024
        assert bytes(fwid)[:bits // 32] == T2024_MS.to_bytes(bits // 32, "big")

def test_generate_default_size_is_recommended() -> None:
    assert FWID1(None, T2024).bits == 192
    assert FWID1(None, EPOCH).bits == 64
    # datetime ends at year 9999, so a far timestamp is given in milliseconds.
    assert FWID1.min_bits_for_ms(1 << 48) == 224
    assert FWID1.recommended_bits_for_ms(1 << 48) == 256

@pytest.mark.parametrize("bits", [0, 31, 33, 161, 128])
def test_generate_rejects_bad_sizes(bits: int) -> None:
    with pytest.raises(ValueError):
        FWID1(bits, T2024)

def test_generate_rejects_bad_times() -> None:
    with pytest.raises(ValueError):
        FWID1(None, EPOCH - timedelta(milliseconds=1))
    with pytest.raises(ValueError):
        FWID1(None, datetime(2024, 1, 1))  # naive
    for raw in (b"", b"\0\0\0"):
        with pytest.raises(ValueError):
            FWID1(raw)

def test_ids_sort_by_time_and_differ() -> None:
    a = FWID1(256, EPOCH + timedelta(milliseconds=1))
    b = FWID1(256, EPOCH + timedelta(milliseconds=2))
    assert bytes(a) < bytes(b)
    assert a.standard_text < b.standard_text
    assert FWID1() != FWID1()

def test_latest_aliases_and_base_class() -> None:
    assert FWID is FWID1
    assert FWIDFormat is FWID1Format
    assert issubclass(FWID1, FWIDBase)
    assert FWID1.VERSION == 1
    fwid = FWID("VVVVVVOZ")
    assert str(fwid) == "VVVVVVOZ"
    assert repr(fwid) == "FWID1('VVVVVVOZ')"
    assert hash(fwid) == hash(FWID1(b"\xff" * 4))
    with pytest.raises(ValueError):
        fwid.text(FWID1Format.UNFORMATTED)

def test_base32hex_rfc4648_vectors() -> None:
    for plain, encoded in ((b"", ""), (b"f", "COZZZZZZ"), (b"fo", "CPNGZZZZ"), (b"foo", "CPNMUZZZ"),
                           (b"foob", "CPNMUOGZ"), (b"fooba", "CPNMUOJ1"), (b"foobar", "CPNMUOJ1E8ZZZZZZ")):
        assert Base32Hex.encode(plain) == encoded
        assert Base32Hex.decode(encoded) == plain
    for text in ("C", "COZZZZZ", "CZZZZZZZ", "COZZZZZZCOZZZZZZ", "COzzzzzz", "C1ZZZZZZ", "CPNMUOJ\u00e9"):
        with pytest.raises(ValueError):
            Base32Hex.decode(text)

def test_base32crockford() -> None:
    assert Base32Crockford.encode(b"\xff" * 4) == "ZZZZZZR"
    assert Base32Crockford.decode("zzzzzzr") == b"\xff" * 4
    assert Base32Crockford.decode("OILOILO") == Base32Crockford.decode("0110110")
    for text in ("U0000000", "000000", "ZZZZZZZ"):
        with pytest.raises(ValueError):
            Base32Crockford.decode(text)

@pytest.mark.parametrize("codec, lengths", [
    (Base62, {0: 0, 1: 2, 4: 6, 16: 22, 32: 43}),
    (Base10, {0: 0, 1: 3, 4: 10, 16: 39, 32: 78}),
])
def test_fixed_length_codecs(codec: Type[Radix], lengths: Dict[int, int]) -> None:
    for size, length in lengths.items():
        assert codec.length(size) == length
    for size in range(40):
        data = bytes((i * 37 + 11) % 256 for i in range(size))
        text = codec.encode(data)
        assert len(text) == codec.length(size)
        assert codec.decode(text) == data
    for text in ("0", "0000-", "0000\u00e9"):
        with pytest.raises(ValueError):
            codec.decode(text)

@pytest.mark.parametrize("codec, radix", [(Base62, 62), (Base10, 10)])
def test_fixed_length_codecs_match_the_definition(codec: Type[Radix], radix: int) -> None:
    # spec/v1.md sections 5.3 and 5.4: the smallest L with radix^L >= 256^N, and no other length.
    lengths = set()
    for size in range(600):
        length = 0
        while radix ** length < 256 ** size:
            length += 1
        assert codec.length(size) == length
        lengths.add(length)
    for length in range(max(lengths)):
        if length in lengths:
            assert len(codec.decode("0" * length)) == codec.size(length)
        else:
            with pytest.raises(ValueError):
                codec.decode("0" * length)

def test_readable_text_aliases() -> None:
    # spec/v1.md section 5.2: i and l read as 1, o as 0.
    assert FWID1.from_readable_text("1i1l0o0") == FWID1.from_readable_text("1111000")

def test_standard_text_padding_lengths() -> None:
    # spec/v1.md section 5.1: 0, 1, 3, 4 or 6 padding characters only.
    for data_chars, valid in ((8, True), (7, True), (6, False), (5, True), (4, True), (3, False), (2, True), (1, False)):
        text = "0" * data_chars + "Z" * (8 - data_chars)
        if valid:
            assert len(Base32Hex.decode(text)) == {8: 5, 7: 4, 5: 3, 4: 2, 2: 1}[data_chars]
        else:
            with pytest.raises(ValueError):
                Base32Hex.decode(text)

def test_timestamp_beyond_datetime_still_parses_and_formats() -> None:
    # spec/v1.md section 4: the conversion fails, everything else works.
    raw = b"\xff" * 24
    fwid = FWID1(raw)
    assert fwid.timestamp_ms == 2 ** 48 - 1
    with pytest.raises(ValueError):
        fwid.timestamp
    for fmt in FWID1.DETECTION_ORDER:
        assert bytes(FWID1.from_text_as(fwid.text(fmt), fmt)) == raw
    assert fwid > FWID1(b"\x00" * 24)

def test_ordering_follows_bytes() -> None:
    a = FWID1(256, EPOCH + timedelta(milliseconds=1))
    b = FWID1(256, EPOCH + timedelta(milliseconds=2))
    assert a < b and b > a and a <= a and sorted([b, a]) == [a, b]

def test_constructor_rejects_misused_arguments() -> None:
    with pytest.raises(TypeError):
        FWID1(b"\0\0\0\0", T2024)
    with pytest.raises(TypeError):
        FWID1("VVVVVVOZ", T2024)
    with pytest.raises(TypeError):
        FWID1(True)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        FWID1(1.5)  # type: ignore[arg-type]

def test_generate_reports_impossible_sizes_as_value_error() -> None:
    with pytest.raises(ValueError):
        FWID1(32 * 10 ** 40, T2024)

def test_recommended_bits_boundaries() -> None:
    # spec/v1.md section 1: B_min is the smallest multiple of 32 whose B / 4 bits hold ms, never below 32.
    for ms, minimum in ((0, 32), (255, 32), (256, 64), (2 ** 16 - 1, 64), (2 ** 16, 96), (2 ** 40 - 1, 160), (2 ** 40, 192)):
        assert FWID1.min_bits_for_ms(ms) == minimum
        assert FWID1.recommended_bits_for_ms(ms) == minimum + 32

def test_base32_decoders_report_non_ascii_first() -> None:
    for codec in (Base32Hex, Base32Crockford):
        with pytest.raises(ValueError, match="Invalid character"):
            codec.decode("\u00e9")

def test_radix_requires_a_usable_alphabet() -> None:
    for alphabet in ("", "0", "001", "0\u00e9"):
        with pytest.raises(ValueError):
            type("Bad", (Radix,), {"ALPHABET": alphabet})
    octal = type("Octal", (Radix,), {"ALPHABET": "01234567", "NAME": "Octal"})
    assert octal.encode(b"\xff") == "377"
    assert octal.decode("377") == b"\xff"
