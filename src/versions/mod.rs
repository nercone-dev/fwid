//! One module per version of the FWID specification (`spec/v<N>.md`).

mod base;
mod v1;

pub use base::FWIDBase;
pub use v1::{FWID1, FWID1Format};
