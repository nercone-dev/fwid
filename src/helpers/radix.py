import math
from typing import ClassVar, Dict


class Radix:
    """A byte string read as one big-endian number and written in the base of
    ALPHABET, most significant digit first, zero-padded on the left to a
    length that depends only on the number of bytes.

    A subclass sets ALPHABET (its digits, in order of value) and NAME (used
    in error messages). Both directions take time proportional to the text
    length times the byte length.
    """

    ALPHABET: ClassVar[str] = ""
    NAME: ClassVar[str] = "Radix"

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        cls.check_alphabet()

    @classmethod
    def check_alphabet(cls) -> None:
        """Raises ValueError unless ALPHABET holds 2 to 128 distinct ASCII characters."""
        alphabet = cls.ALPHABET
        if not (2 <= len(alphabet) <= 128 and alphabet.isascii() and len(set(alphabet)) == len(alphabet)):
            raise ValueError(f"{cls.__name__}.ALPHABET must hold 2 to 128 distinct ASCII characters")

    @classmethod
    def radix(cls) -> int:
        cls.check_alphabet()
        return len(cls.ALPHABET)

    @classmethod
    def values(cls) -> Dict[str, int]:
        return {ch: i for i, ch in enumerate(cls.ALPHABET)}

    @classmethod
    def length(cls, size: int) -> int:
        """The text length for size bytes: the smallest n with radix^n >= 256^size."""
        limit = 256 ** size
        radix = cls.radix()
        # A floating-point estimate, made exact with integers; it is off by at most a little.
        n = int(size * 8 / math.log2(radix))
        while radix ** n < limit:
            n += 1
        while n > 0 and radix ** (n - 1) >= limit:
            n -= 1
        return n

    @classmethod
    def size(cls, length: int) -> int:
        """The number of bytes whose text has length characters; ValueError if there is none.

        length() is strictly increasing, so the answer is unique. A
        floating-point estimate picks the candidate and length() confirms it
        exactly; the estimate alone can be off by one either way.
        """
        estimate = int(length * math.log2(cls.radix()) / 8)
        found = cls.length(estimate)
        if found < length:
            estimate += 1
        elif found > length:
            estimate -= 1
        if estimate < 0 or cls.length(estimate) != length:
            raise ValueError(f"Invalid {cls.NAME} length")
        return estimate

    @classmethod
    def encode(cls, data: bytes) -> str:
        value = int.from_bytes(data, "big")
        radix = cls.radix()
        out = []
        for _ in range(cls.length(len(data))):
            value, rem = divmod(value, radix)
            out.append(cls.ALPHABET[rem])
        return "".join(reversed(out))

    @classmethod
    def decode(cls, text: str) -> bytes:
        # Characters first: they are checked in linear time, the length is not.
        values = cls.values()
        for ch in text:
            if ch not in values:
                raise ValueError(f"Invalid character: {ch!r}")
        size = cls.size(len(text))
        radix = cls.radix()
        value = 0
        for ch in text:
            value = value * radix + values[ch]
        if value >= 256 ** size:
            raise ValueError("Value out of range")
        return value.to_bytes(size, "big")
