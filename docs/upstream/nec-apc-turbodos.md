# nec-apc-turbodos

Status: locally qualified reading/extraction on macOS; not submitted.
Destination: original cpmtools diskdefs, Michael Haardt.

[Standalone entry](nec-apc-turbodos.diskdefs) for Maslin tdos-cmd.td0, whose
comment identifies TurboDOS for NEC APC. Distinct from the existing tdos-ds
DateStamper/zsys entry, which is not changed.

Physical capture: 77 cylinders, two heads, 26 sectors per track, IDs 1..26.
First physical track 0/0 is 128-byte FM 500 kbps; all others 256-byte MFM
500 kbps. RAW order alternates heads. Full RAW length 1021696 bytes.
The recorded first-cylinder boot prefix is 9984 bytes; cpmtools offset skips
that exact prefix. 152 uniform filesystem tracks follow, with 2048-byte blocks,
256 directory entries and skew 3. All prefix bytes remain in the source RAW.

See [116-file, three-container qualification](../validation/v2.4-nec-apc/README.md).
File exports agree with independent Dunfield conversion, standalone cpmtools
and direct allocation/skew reconstruction. Complete boot prefix also agrees;
actual booting and TurboDOS-specific write interoperability are untested.
Geometry/rate are LibDsk observation comments; no preset is guessed. Review
and cross-platform qualification remain appropriate before submission.
