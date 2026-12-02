# v2.3 baseline qualification

Merged revision dd7d34e (before the subsequent investigation/physical-comparison work) passed the focused GUI checks on macOS ARM64, Windows ARM64/x86-64, and Linux ARM64/x86-64. No skips or failures. Windows x86-64 uses emulation; Linux x86-64 uses QEMU. Guest result manifests contain the tested source hashes, checked against the checkout before subsequent edits. New feature work requires its own subsequent qualification.
