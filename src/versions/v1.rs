use std::fmt::{self, Write};
use std::str::FromStr;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use crate::error::Error;
use crate::helpers::{Base10, Base32Crockford, Base32Hex, Base62};
use crate::versions::FWIDBase;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum FWID1Format {
    Unformatted,
    // Text
    StandardText,
    ReadableText,
    CompactText,
    Decimal,
    Hex,
}

impl FWID1Format {
    pub fn name(self) -> &'static str {
        match self {
            FWID1Format::Unformatted => "Unformatted",
            FWID1Format::StandardText => "Standard Text",
            FWID1Format::ReadableText => "Readable Text",
            FWID1Format::CompactText => "Compact Text",
            FWID1Format::Decimal => "Decimal",
            FWID1Format::Hex => "Hex",
        }
    }

    /// The text format of `text` (spec/v1.md section 5.7).
    pub fn detect(text: &str) -> Result<FWID1Format, Error> {
        FWID1::parse(text).map(|(format, _)| format)
    }
}

impl fmt::Display for FWID1Format {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.name())
    }
}

/// An FWID as defined by spec/v1.md: a timestamp (milliseconds since
/// 2001-01-01 00:00:00 UTC) in the first quarter of the bytes and CSPRNG
/// output in the other three quarters.
///
/// Values compare by their bytes, so identifiers of equal length sort by time.
#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct FWID1 {
    raw: Vec<u8>,
}

impl FWID1 {
    pub const VERSION: u32 = 1;
    /// The FWID epoch, 2001-01-01 00:00:00 UTC, in milliseconds since the Unix epoch.
    pub const EPOCH_UNIX_MS: u64 = 978_307_200_000;
    pub const BITS_ALIGN: usize = 32;
    /// The order in which [`Self::parse`] tries the text formats (spec/v1.md section 5.7).
    pub const DETECTION_ORDER: [FWID1Format; 5] = [
        FWID1Format::StandardText,
        FWID1Format::Decimal,
        FWID1Format::Hex,
        FWID1Format::ReadableText,
        FWID1Format::CompactText,
    ];

    /// Generates an FWID of the recommended size for the current time.
    pub fn new() -> Result<FWID1, Error> {
        Self::generate(None, None)
    }

    pub fn from_bytes(raw: Vec<u8>) -> Result<FWID1, Error> {
        Self::check_bits(raw.len() * 8)?;
        Ok(FWID1 { raw })
    }

    pub fn check_bits(bits: usize) -> Result<(), Error> {
        if bits < Self::BITS_ALIGN || bits % Self::BITS_ALIGN != 0 {
            return Err(Error::Bits);
        }
        Ok(())
    }

    /// Milliseconds from the FWID epoch to `time` (default: now).
    pub fn epoch_ms(time: Option<SystemTime>) -> Result<u64, Error> {
        let unix_ms = time
            .unwrap_or_else(SystemTime::now)
            .duration_since(UNIX_EPOCH)
            .map_err(|_| Error::BeforeEpoch)?
            .as_millis();
        let ms = unix_ms
            .checked_sub(u128::from(Self::EPOCH_UNIX_MS))
            .ok_or(Error::BeforeEpoch)?;
        u64::try_from(ms).map_err(|_| Error::TimestampOverflow)
    }

    /// Parses `text` in any text format and reports which one matched
    /// (spec/v1.md section 5.7).
    pub fn parse(text: &str) -> Result<(FWID1Format, FWID1), Error> {
        for format in Self::DETECTION_ORDER {
            if let Ok(id) = Self::from_text_as(text, format) {
                return Ok((format, id));
            }
        }
        Err(Error::UnknownFormat)
    }

    /// Parses `text` in `format` only; the inverse of [`Self::text`].
    pub fn from_text_as(text: &str, format: FWID1Format) -> Result<FWID1, Error> {
        match format {
            FWID1Format::StandardText => Self::from_standard_text(text),
            FWID1Format::ReadableText => Self::from_readable_text(text),
            FWID1Format::CompactText => Self::from_compact_text(text),
            FWID1Format::Decimal => Self::from_decimal_text(text),
            FWID1Format::Hex => Self::from_hex_text(text),
            FWID1Format::Unformatted => Err(Error::NotTextFormat),
        }
    }

    pub fn from_text(text: &str) -> Result<FWID1, Error> {
        Self::parse(text).map(|(_, id)| id)
    }

    pub fn from_standard_text(text: &str) -> Result<FWID1, Error> {
        Self::from_bytes(Base32Hex::decode(text)?)
    }

    pub fn from_readable_text(text: &str) -> Result<FWID1, Error> {
        if text.chars().any(char::is_uppercase) {
            return Err(Error::ReadableCase);
        }
        let mut groups = text.split('-').peekable();
        let mut joined = String::with_capacity(text.len());
        while let Some(group) = groups.next() {
            let length = group.chars().count();
            let valid = if groups.peek().is_some() {
                length == 8
            } else {
                (1..=8).contains(&length)
            };
            if !valid {
                return Err(Error::ReadableGroups);
            }
            joined.push_str(group);
        }
        Self::from_bytes(Base32Crockford::decode(&joined)?)
    }

    pub fn from_compact_text(text: &str) -> Result<FWID1, Error> {
        Self::from_bytes(Base62::decode(text)?)
    }

    pub fn from_decimal_text(text: &str) -> Result<FWID1, Error> {
        Self::from_bytes(Base10::decode(text)?)
    }

    pub fn from_hex_text(text: &str) -> Result<FWID1, Error> {
        if let Some(c) = text.chars().find(|c| !c.is_ascii_hexdigit()) {
            return Err(Error::Character(c));
        }
        if text.len() % 2 != 0 {
            return Err(Error::HexLength);
        }
        // Every character is an ASCII hexadecimal digit, so bytes and characters coincide.
        let digit = |b: u8| char::from(b).to_digit(16).map_or(0, |d| d as u8);
        Self::from_bytes(
            text.as_bytes()
                .chunks_exact(2)
                .map(|pair| digit(pair[0]) << 4 | digit(pair[1]))
                .collect(),
        )
    }

    /// Smallest bit length whose timestamp field holds `ms`.
    pub fn min_bits_for_ms(ms: u64) -> usize {
        ((u64::BITS - ms.leading_zeros()) as usize)
            .div_ceil(8)
            .max(1)
            * Self::BITS_ALIGN
    }

    /// Smallest bit length that fits the timestamp of `time` (default: now).
    pub fn min_bits(time: Option<SystemTime>) -> Result<usize, Error> {
        Ok(Self::min_bits_for_ms(Self::epoch_ms(time)?))
    }

    /// Recommended bit length for `ms`: the smallest that fits plus 32 (spec/v1.md section 1).
    pub fn recommended_bits_for_ms(ms: u64) -> usize {
        Self::min_bits_for_ms(ms) + Self::BITS_ALIGN
    }

    /// Recommended bit length for the timestamp of `time` (default: now).
    pub fn recommended_bits(time: Option<SystemTime>) -> Result<usize, Error> {
        Ok(Self::recommended_bits_for_ms(Self::epoch_ms(time)?))
    }

    /// Generates an FWID of `bits` bits (default: the recommended number)
    /// for `time` (default: now).
    pub fn generate(bits: Option<usize>, time: Option<SystemTime>) -> Result<FWID1, Error> {
        let ms = Self::epoch_ms(time)?;
        let required = Self::min_bits_for_ms(ms);
        let bits = bits.unwrap_or_else(|| Self::recommended_bits_for_ms(ms));
        Self::check_bits(bits)?;
        if bits < required {
            return Err(Error::TimestampTooLarge { bits, required });
        }
        let size = bits / 8;
        let timestamp_size = size / 4;
        let mut raw = Vec::new();
        raw.try_reserve_exact(size).map_err(|_| Error::Allocation)?;
        raw.resize(size, 0);
        // The field is at least as wide as the significant bytes of ms (bits >= required).
        let be = ms.to_be_bytes();
        let significant = required / Self::BITS_ALIGN;
        raw[timestamp_size - significant..timestamp_size]
            .copy_from_slice(&be[be.len() - significant..]);
        getrandom::fill(&mut raw[timestamp_size..]).map_err(|_| Error::Random)?;
        Ok(FWID1 { raw })
    }

    pub fn as_bytes(&self) -> &[u8] {
        &self.raw
    }

    pub fn into_bytes(self) -> Vec<u8> {
        self.raw
    }

    pub fn bits(&self) -> usize {
        self.raw.len() * 8
    }

    pub fn bits_timestamp(&self) -> usize {
        self.bits() / 4
    }

    pub fn bits_random(&self) -> usize {
        self.bits() / 4 * 3
    }

    /// Milliseconds since the FWID epoch, read from the timestamp field.
    pub fn timestamp_ms(&self) -> Result<u64, Error> {
        let field = &self.raw[..self.bits_timestamp() / 8];
        let split = field.len().saturating_sub(8);
        if field[..split].iter().any(|&b| b != 0) {
            return Err(Error::TimestampOverflow);
        }
        Ok(field[split..]
            .iter()
            .fold(0, |acc, &b| acc << 8 | u64::from(b)))
    }

    pub fn timestamp(&self) -> Result<SystemTime, Error> {
        let unix_ms = self
            .timestamp_ms()?
            .checked_add(Self::EPOCH_UNIX_MS)
            .ok_or(Error::TimeOutOfRange)?;
        UNIX_EPOCH
            .checked_add(Duration::from_millis(unix_ms))
            .ok_or(Error::TimeOutOfRange)
    }

    pub fn text(&self, format: FWID1Format) -> Result<String, Error> {
        match format {
            FWID1Format::StandardText => Ok(self.standard_text()),
            FWID1Format::ReadableText => Ok(self.readable_text()),
            FWID1Format::CompactText => Ok(self.compact_text()),
            FWID1Format::Decimal => Ok(self.decimal_text()),
            FWID1Format::Hex => Ok(self.hex_text()),
            FWID1Format::Unformatted => Err(Error::NotTextFormat),
        }
    }

    pub fn standard_text(&self) -> String {
        Base32Hex::encode(&self.raw)
    }

    pub fn readable_text(&self) -> String {
        let symbols = Base32Crockford::encode(&self.raw);
        let mut out = String::with_capacity(symbols.len() + symbols.len() / 8);
        for (i, c) in symbols.chars().enumerate() {
            if i > 0 && i % 8 == 0 {
                out.push('-');
            }
            out.push(c.to_ascii_lowercase());
        }
        out
    }

    pub fn compact_text(&self) -> String {
        Base62::encode(&self.raw)
    }

    pub fn decimal_text(&self) -> String {
        Base10::encode(&self.raw)
    }

    pub fn hex_text(&self) -> String {
        let mut out = String::with_capacity(self.raw.len() * 2);
        for b in &self.raw {
            // Writing to a String cannot fail.
            let _ = write!(out, "{b:02x}");
        }
        out
    }
}

impl FWIDBase for FWID1 {
    const VERSION: u32 = FWID1::VERSION;

    fn from_text(text: &str) -> Result<FWID1, Error> {
        FWID1::from_text(text)
    }

    fn bits(&self) -> usize {
        FWID1::bits(self)
    }

    fn timestamp_ms(&self) -> Result<u64, Error> {
        FWID1::timestamp_ms(self)
    }

    fn timestamp(&self) -> Result<SystemTime, Error> {
        FWID1::timestamp(self)
    }

    fn as_bytes(&self) -> &[u8] {
        FWID1::as_bytes(self)
    }
}

impl fmt::Display for FWID1 {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.standard_text())
    }
}

impl FromStr for FWID1 {
    type Err = Error;

    fn from_str(text: &str) -> Result<FWID1, Error> {
        Self::from_text(text)
    }
}

impl TryFrom<&[u8]> for FWID1 {
    type Error = Error;

    fn try_from(raw: &[u8]) -> Result<FWID1, Error> {
        Self::from_bytes(raw.to_vec())
    }
}

impl From<FWID1> for Vec<u8> {
    fn from(id: FWID1) -> Vec<u8> {
        id.raw
    }
}

impl AsRef<[u8]> for FWID1 {
    fn as_ref(&self) -> &[u8] {
        &self.raw
    }
}
