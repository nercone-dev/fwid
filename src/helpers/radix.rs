use crate::error::Error;

/// A byte string read as one big-endian number and written in the base of
/// an alphabet, most significant digit first, zero-padded on the left to a
/// length that depends only on the number of bytes.
///
/// The number is divided (encode) and multiplied (decode) in place on the
/// byte array, so no arbitrary-precision integer type is needed. Both
/// directions take time proportional to the text length times the byte
/// length.
#[derive(Clone, Copy, Debug)]
pub struct Radix {
    alphabet: &'static [u8],
    length_error: Error,
}

impl Radix {
    /// A codec whose digits are `alphabet`, in order of value.
    ///
    /// `length_error` is reported for a text length that no byte length
    /// produces.
    ///
    /// # Panics
    ///
    /// Unless `alphabet` holds 2 to 128 distinct ASCII characters. In a
    /// constant, such as [`crate::helpers::Base62::CODEC`], the check runs
    /// at compile time.
    pub const fn new(alphabet: &'static [u8], length_error: Error) -> Radix {
        assert!(alphabet.len() >= 2 && alphabet.len() <= 128);
        let mut i = 0;
        while i < alphabet.len() {
            assert!(alphabet[i].is_ascii());
            let mut j = i + 1;
            while j < alphabet.len() {
                assert!(alphabet[i] != alphabet[j]);
                j += 1;
            }
            i += 1;
        }
        Radix {
            alphabet,
            length_error,
        }
    }

    pub fn alphabet(&self) -> &'static [u8] {
        self.alphabet
    }

    fn radix(&self) -> u32 {
        self.alphabet.len() as u32
    }

    /// The value of an alphabet character, or `None` for any other character.
    pub fn value(&self, c: char) -> Option<u32> {
        if !c.is_ascii() {
            return None;
        }
        self.alphabet
            .iter()
            .position(|&a| char::from(a) == c)
            .map(|index| index as u32)
    }

    /// Divides the big-endian number in place and returns the remainder.
    fn divmod(&self, num: &mut [u8]) -> u32 {
        let mut rem = 0u32;
        for b in num {
            let cur = rem << 8 | u32::from(*b);
            *b = (cur / self.radix()) as u8;
            rem = cur % self.radix();
        }
        rem
    }

    fn skip_zeros(num: &[u8], mut start: usize) -> usize {
        while start < num.len() && num[start] == 0 {
            start += 1;
        }
        start
    }

    /// The text length for `size` bytes: the smallest `n` such that
    /// `radix^n >= 256^size`, i.e. the number of digits of the largest
    /// `size`-byte value.
    ///
    /// # Panics
    ///
    /// Allocates `size` bytes, and panics if they cannot be allocated.
    pub fn length(&self, size: usize) -> usize {
        let mut num = vec![0xFFu8; size];
        let mut start = 0;
        let mut chars = 0;
        while start < num.len() {
            self.divmod(&mut num[start..]);
            chars += 1;
            start = Self::skip_zeros(&num, start);
        }
        chars
    }

    /// The number of bytes whose text has `length` characters, if any.
    ///
    /// [`Self::length`] is strictly increasing, so the answer is unique. A
    /// floating-point estimate picks the candidate and [`Self::length`]
    /// confirms it exactly; the estimate alone can be off by one either way.
    ///
    /// # Panics
    ///
    /// As [`Self::length`], for about `length` bytes.
    pub fn size(&self, length: usize) -> Option<usize> {
        let estimate = (length as f64 * f64::from(self.radix()).log2() / 8.0) as usize;
        let found = self.length(estimate);
        let candidate = match found.cmp(&length) {
            std::cmp::Ordering::Equal => return Some(estimate),
            std::cmp::Ordering::Less => estimate.checked_add(1)?,
            std::cmp::Ordering::Greater => estimate.checked_sub(1)?,
        };
        (self.length(candidate) == length).then_some(candidate)
    }

    pub fn encode(&self, data: &[u8]) -> String {
        let mut num = data.to_vec();
        let mut start = Self::skip_zeros(&num, 0);
        let mut out = vec![self.alphabet[0]; self.length(data.len())];
        for slot in out.iter_mut().rev() {
            if start >= num.len() {
                break;
            }
            *slot = self.alphabet[self.divmod(&mut num[start..]) as usize];
            start = Self::skip_zeros(&num, start);
        }
        // Every byte comes from the ASCII alphabet.
        out.into_iter().map(char::from).collect()
    }

    pub fn decode(&self, text: &str) -> Result<Vec<u8>, Error> {
        // Characters first: they are checked in linear time, the length is not.
        if let Some(c) = text.chars().find(|&c| self.value(c).is_none()) {
            return Err(Error::Character(c));
        }
        // Every character is ASCII, so bytes and characters coincide.
        let size = self.size(text.len()).ok_or(self.length_error)?;
        let mut out = vec![0u8; size];
        for b in text.bytes() {
            let mut carry = self.value(char::from(b)).unwrap_or(0);
            for d in out.iter_mut().rev() {
                let cur = u32::from(*d) * self.radix() + carry;
                *d = cur as u8;
                carry = cur >> 8;
            }
            if carry != 0 {
                return Err(Error::Range);
            }
        }
        Ok(out)
    }
}
