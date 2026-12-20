from typing import ClassVar

from .radix import Radix


class Base62(Radix):
    """Base62 of a byte string read as one big-endian number, zero-padded
    to a length that depends only on the number of bytes."""

    ALPHABET: ClassVar[str] = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    NAME: ClassVar[str] = "Base62"
