from typing import ClassVar

from .radix import Radix


class Base10(Radix):
    """Base10 of a byte string read as one big-endian number, zero-padded
    to a length that depends only on the number of bytes."""

    ALPHABET: ClassVar[str] = "0123456789"
    NAME: ClassVar[str] = "Base10"
