use crate::error::Error;

/// Base32 Hex (RFC 4648 section 7) with `Z`, not `=`, as the padding character.
pub struct Base32Hex;

impl Base32Hex {
    pub const ALPHABET: &'static [u8; 32] = b"0123456789ABCDEFGHIJKLMNOPQRSTUV";
    pub const PAD: char = 'Z';

    /// Bytes carried by a block with this many characters before its padding.
    pub fn bytes_from_chars(chars: usize) -> Option<usize> {
        match chars {
            8 => Some(5),
            7 => Some(4),
            5 => Some(3),
            4 => Some(2),
            2 => Some(1),
            _ => None,
        }
    }

    /// The value of an alphabet character, or `None` for any other character.
    pub fn value(c: char) -> Option<u64> {
        match c {
            '0'..='9' => Some(u64::from(c) - u64::from('0')),
            'A'..='V' => Some(u64::from(c) - u64::from('A') + 10),
            _ => None,
        }
    }

    pub fn encode(data: &[u8]) -> String {
        let mut out = String::with_capacity(data.len().div_ceil(5) * 8);
        for chunk in data.chunks(5) {
            let n = chunk.len();
            let value = chunk.iter().fold(0u64, |acc, &b| acc << 8 | u64::from(b)) << (8 * (5 - n));
            let chars = (n * 8).div_ceil(5);
            for j in 0..chars {
                out.push(char::from(
                    Self::ALPHABET[((value >> (35 - 5 * j)) & 31) as usize],
                ));
            }
            for _ in chars..8 {
                out.push(Self::PAD);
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
        if text.len() % 8 != 0 {
            return Err(Error::Base32HexLength);
        }
        let blocks = text.len() / 8;
        let mut out = Vec::with_capacity(blocks * 5);
        for (b, block) in text.chunks_exact(8).enumerate() {
            let body_len = block
                .iter()
                .rposition(|&c| char::from(c) != Self::PAD)
                .map_or(0, |i| i + 1);
            if body_len != 8 && b != blocks - 1 {
                return Err(Error::Base32HexPaddingPosition);
            }
            let n = Self::bytes_from_chars(body_len).ok_or(Error::Base32HexPaddingLength)?;
            let mut value = 0u64;
            for &c in &block[..body_len] {
                let c = char::from(c);
                value = value << 5 | Self::value(c).ok_or(Error::Character(c))?;
            }
            let extra = body_len * 5 - n * 8;
            if value & ((1u64 << extra) - 1) != 0 {
                return Err(Error::TrailingBits);
            }
            let value = value >> extra;
            out.extend((0..n).rev().map(|i| (value >> (8 * i)) as u8));
        }
        Ok(out)
    }
}
