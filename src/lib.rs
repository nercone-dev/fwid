//! FWID (FourWord Identifier): random identifiers with a time-sortable prefix.
//!
//! Each version of the specification has its own types in [`versions`].
//! [`FWID`] and [`FWIDFormat`] name the latest version; code that must keep
//! one version's behaviour across releases should name that version
//! ([`FWID1`], [`FWID1Format`]) instead.

mod error;
pub mod helpers;
pub mod versions;

pub use error::Error;
pub use versions::{FWID1, FWID1Format, FWIDBase};

/// The latest version of FWID.
pub type FWID = FWID1;
/// The formats of the latest version of FWID.
pub type FWIDFormat = FWID1Format;
