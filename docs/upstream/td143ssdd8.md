# td143ssdd8 correction for Maslin td143-1

Status: locally qualified reading/extraction on macOS; not submitted.
Destination: original cpmtools diskdefs, Michael Haardt.

The previous bundled entry claimed 630784 bytes for this Maslin image but
specified 77 x 9 x 512 = 354816 bytes, 1024-byte blocks and 64 directory entries.
The observed image has 77 cylinders, one head, 8 x 1024-byte sectors with IDs
1..8, MFM 500 kbps. Correct allocation is 2048 bytes and the directory is 128
entries. Tracks 77, skew 0, reserved tracks 0 and os 2.2 are retained.

See [standalone definition](td143ssdd8.diskdefs) and [98-file, three-container
qualification](../validation/v2.4-td143/README.md). All sector payloads match an
independent Dunfield conversion; file exports agree with unmodified cpmtools
and direct allocation reconstruction. Original files are unchanged. No boot
execution or TurboDOS-specific write-metadata qualification was performed.
No verified LibDsk preset is proposed; observed geometry/rate are comments.

This repairs the existing identifier whose comment names the same Maslin
image; it does not claim all TurboDOS disks share this layout. External review
and cross-platform testing remain appropriate before upstream submission.
