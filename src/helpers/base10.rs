use crate::error::Error;
use crate::helpers::Radix;

/// Base10 (`0-9`) of a byte string read as one big-endian number,
/// zero-padded to a length that depends only on the number of bytes.
pub struct Base10;

impl Base10 {
    pub const ALPHABET: &'static [u8; 10] = b"0123456789";
    pub const CODEC: Radix = Radix::new(Self::ALPHABET, Error::Base10Length);

    /// The value of an alphabet character, or `None` for any other character.
    pub fn value(c: char) -> Option<u32> {
        Self::CODEC.value(c)
    }

    /// The text length for `size` bytes (see [`Radix::length`]).
    pub fn length(size: usize) -> usize {
        Self::CODEC.length(size)
    }

    /// The number of bytes whose text has `length` characters, if any (see [`Radix::size`]).
    pub fn size(length: usize) -> Option<usize> {
        Self::CODEC.size(length)
    }

    pub fn encode(data: &[u8]) -> String {
        Self::CODEC.encode(data)
    }

    pub fn decode(text: &str) -> Result<Vec<u8>, Error> {
        Self::CODEC.decode(text)
    }
}
