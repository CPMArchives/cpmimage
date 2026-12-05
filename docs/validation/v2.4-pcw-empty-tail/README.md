# PCW empty trailing track qualification

2026-12-04, macOS arm64. User called this pcw8512; supplied screenshot and local
capture are pcw/pcw9512.td0, SHA-256
ef66405aa0c3239b37840e6200f91fcbcf67adb22935167f8ea19a1057c8aa06.

TD0 and IMD contain 40 populated single-sided tracks plus empty track 40.
The existing pcw definition and its LibDsk pcw180 preset fit: 40 cylinders,
1 head, 9 sectors x 512 bytes, IDs 1..9, MFM 250 kbps, one reserved track.
No new disk definition or guessed LibDsk preset was added.

Workbench now permits a bounded read-only filesystem view when all recorded
sectors are healthy and address-unambiguous, at most two empty tracks follow
the populated region, and the selected catalogue extent, nonempty directory,
consistency checks and complete file extraction all pass. Original metadata,
including empty tracks, remains accessible. Import, mutation and save stay
blocked for the scoped view. Physical inspection remains explicitly available.
Internal empty tracks, recorded errors and excessive excluded regions do not
qualify. This extends the general extra-capture-track mechanism, not a filename
or PCW-specific exception. Native strict conversion rules are unchanged.

Independent Dunfield TD02IMD.COM conversion in DOSBox-X confirms 41 track
headers and 360 recorded sectors, zero affected sectors. All 184320 payload
bytes match existing IMD and RAW. All 25 file exports match across TD0/IMD/RAW
and unmodified standalone cpmtools extraction. Source files are unchanged.
Boot track: all 4608 bytes present and equal; SHA-256
569d5327bba2f72c481165a674d41e75f1937115277d5a5e2a4c2ffe3de138b9.
No boot execution test was performed.

Native Qt tests check TD0 and IMD selection, 25 files, disabled Save and PIP.COM
export hash. Synthetic regressions verify source metadata retains the empty
track, exports agree with a qualified fixture, writes are blocked, and internal
gaps, three empty tail tracks and recorded errors remain inspection-only.
Linux and Windows are not qualified for this change.

## Other user reports in this batch

File listings observed for all three containers, contents not independently
verified: osb1ssd/os1syss.*, osborne1/os1sysd.*, osborne4/osv-sys.*, pcw/cpm3.*.
These reports establish opening and listing only, not correct file contents or
bootability.
