use std::fmt;

/// Every failure the FWID library can report.
///
/// The messages are those of the Python implementation's `ValueError`s.
/// No variant allocates, so parsers that fail (the common case while a
/// format is being detected) cost nothing.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    /// The bit length is not a positive multiple of 32.
    Bits,
    /// The timestamp does not fit in the timestamp field.
    TimestampTooLarge { bits: usize, required: usize },
    /// The point in time is before the FWID epoch.
    BeforeEpoch,
    /// The timestamp field holds a value that does not fit in 64 bits.
    TimestampOverflow,
    /// The point in time cannot be represented by `SystemTime`.
    TimeOutOfRange,
    /// The text is not a valid ISO 8601 datetime.
    InvalidDatetime,
    /// The text is in no known text format.
    UnknownFormat,
    /// The format is not a text format.
    NotTextFormat,
    /// The requested size cannot be allocated.
    Allocation,
    /// The operating system's random number generator failed.
    Random,
    /// A character outside the alphabet.
    Character(char),
    /// Base32Crockford length matches no byte length.
    Base32CrockfordLength,
    /// Base32Hex length is not a multiple of 8.
    Base32HexLength,
    /// Base32Hex padding appears in a block other than the last.
    Base32HexPaddingPosition,
    /// Base32Hex padding has an impossible length.
    Base32HexPaddingLength,
    /// Base32 trailing bits are not zero.
    TrailingBits,
    /// Base62 length matches no byte length.
    Base62Length,
    /// Base10 length matches no byte length.
    Base10Length,
    /// Base62 or Base10 value does not fit in the byte length its text length implies.
    Range,
    /// Readable Text contains uppercase characters.
    ReadableCase,
    /// Readable Text groups are not 8 characters long (the last may be shorter).
    ReadableGroups,
    /// Hex Text has an odd number of characters.
    HexLength,
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Error::Bits => f.write_str("Bits must be a positive multiple of 32"),
            Error::TimestampTooLarge { bits, required } => {
                write!(
                    f,
                    "{bits} bits is too small for this timestamp (need at least {required})"
                )
            }
            Error::BeforeEpoch => {
                f.write_str("datetime must not be before the FWID epoch (2001-01-01 00:00:00 UTC)")
            }
            Error::TimestampOverflow => f.write_str("timestamp does not fit in 64 bits"),
            Error::TimeOutOfRange => f.write_str("timestamp is out of the range of datetime"),
            Error::InvalidDatetime => f.write_str("invalid ISO 8601 datetime"),
            Error::UnknownFormat => f.write_str("Unknown Format"),
            Error::NotTextFormat => f.write_str("Format is not Text-based Format"),
            Error::Allocation => f.write_str("size is too large"),
            Error::Random => f.write_str("random number generator failed"),
            Error::Character(c) => write!(f, "Invalid character: {c:?}"),
            Error::Base32CrockfordLength => f.write_str("Invalid Base32Crockford length"),
            Error::Base32HexLength => f.write_str("Base32Hex length must be a multiple of 8"),
            Error::Base32HexPaddingPosition => {
                f.write_str("Padding is only allowed in the last block")
            }
            Error::Base32HexPaddingLength => f.write_str("Invalid padding length"),
            Error::TrailingBits => f.write_str("Non-zero trailing bits"),
            Error::Base62Length => f.write_str("Invalid Base62 length"),
            Error::Base10Length => f.write_str("Invalid Base10 length"),
            Error::Range => f.write_str("Value out of range"),
            Error::ReadableCase => f.write_str("Readable Text must be lowercase"),
            Error::ReadableGroups => f.write_str(
                "Readable Text must be split into groups of 8 characters (the last may be shorter)",
            ),
            Error::HexLength => f.write_str("Hex Text length must be even"),
        }
    }
}

impl std::error::Error for Error {}
