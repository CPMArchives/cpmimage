# TD0 metadata preservation — macOS arm64, December 4, 2026

The native bridge preserves single-NUL, double-NUL and CR/LF TD0 comment lines. The public conversion TXT includes the complete comment. Exact TD0 header data rates (250, 300, 500 kbps) and track FM/MFM modes are transferred explicitly to IMD rather than inferred from LDBS's merged 250/300 category. Unsupported ED rates fail rather than receive a guessed IMD mode. The output rate is checked before publishing.

Synthetic tests cover three separator forms, all three rates, per-track FM, global FM and MFM, unchanged source bytes and unchanged sector payloads. Existing conversion, TeleDisk and inspection tests pass. The lcpm22 corrected conversion matches all 1,360 independently converted payloads/addresses and all recording modes; both comment lines are present.

Native cache marker inventory-v4 forces rebuilding upgraded LibDsk on macOS/Linux. Windows applies the same patches during its existing rebuild. Runtime qualification here is macOS arm64; other targets remain release gates.
