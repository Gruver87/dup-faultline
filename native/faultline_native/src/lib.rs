use pyo3::prelude::*;
use sha2::{Digest, Sha256};

/// SHA-256 hex digest of UTF-8 text (hotpath helper).
#[pyfunction]
fn sha256_hex(text: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(text.as_bytes());
    hex::encode(hasher.finalize())
}

#[pymodule]
fn faultline_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(sha256_hex, m)?)?;
    m.add("__version__", "0.2.0")?;
    Ok(())
}
