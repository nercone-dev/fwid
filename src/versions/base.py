from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import ClassVar

class FWIDBase(ABC):
    """The interface every FWID version implements.

    Each version defines its own layout, generation and text formats; what
    they share is that an identifier is a byte string that carries a
    timestamp and can be parsed from text.
    """

    VERSION: ClassVar[int]
    __slots__ = ()

    @classmethod
    @abstractmethod
    def from_text(cls, text: str) -> FWIDBase:
        ...

    @property
    @abstractmethod
    def bits(self) -> int:
        ...

    @property
    @abstractmethod
    def timestamp_ms(self) -> int:
        ...

    @property
    @abstractmethod
    def timestamp(self) -> datetime:
        ...

    @abstractmethod
    def __bytes__(self) -> bytes:
        ...
