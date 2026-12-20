use crate::error::Error;

/// Crockford's Base32 without check symbols and without padding.
///
/// Encoding emits uppercase symbols. Decoding is case-insensitive and maps
/// the look-alike symbols I and L to 1 and O to 0, as Crockford specifies.
pub struct Base32Crockford;

impl Base32Crockford {
    pub const ALPHABET: &'static [u8; 32] = b"0123456789ABCDEFGHJKMNPQRSTVWXYZ";

    /// Bytes carried by a final block of this many characters.
    pub fn bytes_from_chars(chars: usize) -> Option<usize> {
        match chars {
            8 => Some(5),
            7 => Some(4),
            5 => Some(3),
            4 => Some(2),
            2 => Some(1),
            0 => Some(0),
            _ => None,
        }
    }

    /// The value of a symbol, or `None` for any other character.
    ///
    /// ASCII only: Unicode case mapping sends some non-ASCII characters onto
    /// ASCII letters (U+017F becomes `S`), so the text is never case-folded.
    pub fn value(c: char) -> Option<u64> {
        let upper = match c {
            'a'..='z' => c.to_ascii_uppercase(),
            _ => c,
        };
        let index = match upper {
            'I' | 'L' => 1,
            'O' => 0,
            _ => Self::ALPHABET
                .iter()
                .position(|&a| char::from(a) == upper)?,
        };
        Some(index as u64)
    }

    pub fn encode(data: &[u8]) -> String {
        let mut out = String::with_capacity((data.len() * 8).div_ceil(5));
        for chunk in data.chunks(5) {
            let n = chunk.len();
            let value = chunk.iter().fold(0u64, |acc, &b| acc << 8 | u64::from(b)) << (8 * (5 - n));
            let chars = (n * 8).div_ceil(5);
            for j in 0..chars {
                out.push(char::from(
                    Self::ALPHABET[((value >> (35 - 5 * j)) & 31) as usize],
                ));
            }
        }
        out
    }

    pub fn decode(text: &str) -> Result<Vec<u8>, Error> {
        if let Some(c) = text.chars().find(|c| !c.is_ascii()) {
            return Err(Error::Character(c));
        }
        // Every character is ASCII, so bytes and characters coincide.
        let text = text.as_bytes();
        let mut out = Vec::with_capacity(text.len() * 5 / 8);
        for block in text.chunks(8) {
            let n = Self::bytes_from_chars(block.len()).ok_or(Error::Base32CrockfordLength)?;
            let mut value = 0u64;
            for &c in block {
                let c = char::from(c);
                value = value << 5 | Self::value(c).ok_or(Error::Character(c))?;
            }
            let extra = block.len() * 5 - n * 8;
            if value & ((1u64 << extra) - 1) != 0 {
                return Err(Error::TrailingBits);
            }
            let value = value >> extra;
            out.extend((0..n).rev().map(|i| (value >> (8 * i)) as u8));
        }
        Ok(out)
    }
}
