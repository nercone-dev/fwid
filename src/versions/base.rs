use std::time::SystemTime;

use crate::error::Error;

/// The interface every FWID version implements.
///
/// Each version defines its own layout, generation and text formats; what
/// they share is that an identifier is a byte string that carries a
/// timestamp and can be parsed from text.
pub trait FWIDBase: Sized {
    /// The version of the specification, as in `spec/v<VERSION>.md`.
    const VERSION: u32;

    fn from_text(text: &str) -> Result<Self, Error>;
    fn bits(&self) -> usize;
    /// Milliseconds since the version's epoch.
    fn timestamp_ms(&self) -> Result<u64, Error>;
    fn timestamp(&self) -> Result<SystemTime, Error>;
    fn as_bytes(&self) -> &[u8];
}
