# TD02IMD command validation

The new command uses the existing patched LibDsk reader and whole-image IMD writer. It does not incorporate Dave Dunfield’s restricted TD02IMD source. Original terms: https://github.com/andreas-jonsson/imagedisk/blob/master/README.TXT

Five tests cover IMD/TXT creation, stdout redirection, no-overwrite behavior, recorded error/deleted/missing-data states, archive checksum/truncation rejection, and sector-by-sector comparison with Larry’s independently supplied IMD conversions for OSMOS-DD and OSMO-EMU. All five run without skips on macOS and Windows/Linux ARM64/x64. Windows and Linux use the exact dispatcher header in a QtCore test executable and the packaged private Python runtime; macOS uses the full preview executable. These are converter checks, not full GUI release qualification.

The inventory verifier checks payload hashes, physical and recorded sector addresses, sizes, duplicate multiplicity, availability, deleted-data state, and recorded CRC-error state. The independent oracle test also compares IMD mode. TD0-only metadata remains in TXT. Conversion cannot restore missing data or prove filesystem completeness.

LibDsk can represent a TD0 skipped-data sector as synthetic F6 filler. The command replaces that representation with an IMD unavailable-data marker only when every matching source observation has no payload, then verifies the complete result before publication. Mixed ambiguous duplicate observations cause rejection.

Publication uses no-clobber hardlinks from a private staging directory. Output and report must support hardlinks on the same filesystem. Original inputs remain unchanged.
