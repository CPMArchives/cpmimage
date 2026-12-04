Recognition follow-up — 2026-12-05 (Asia/Taipei)

17 additional disks qualified and moved; 436 files. All use existing definitions.
The complete 176-image detection run was not repeated. Cached inventory shapes
selected affected groups, followed by targeted discovery and all-file/boot tests
only for new successful interpretations.

Eight wholly unused-head captures (190 files):
- dec_pro: drcpm86, drcdutil, drdatstr, drrptstr, drsysovr, drwrdstr.
- kpii: kprossdd.
- morsddd: momd2r13 (also a short erroneous terminal sample).
Empty recorded head records remain in the original archive, without synthetic
sector padding. A head containing only unaddressed samples is also eligible only
when it has no identified sectors; sample addresses/IDs must refer to the used
head's cylinders while remaining outside its identified sector-ID convention.

Three retained-observation captures (83 files):
- ibm-3740: a8-2cpm2, exact terminal-track rereads proved byte-for-byte.
- magic-cpm224: magic-b, recorded parameter extent with partial allocation-block
  capacity handled without demanding whole-track divisibility of DSM blocks.
- morsddd: momd2r1x, unused head with a preserved unaddressed observation.
The independent walker ignores an all-unaddressed interior observation only if
that physical address is explicitly reported excluded by the read-only view.
It cannot silently skip a missing nominal boot/data track.

Six old-advanced compressed DEC Rainbow captures (163 files), all dec_pro:
decdstar, decovrbw, decrbw86, decrbw96, decrstar, decwstar.
LibDsk explicitly refuses the old Teledisk 1.x compression family in comptlzh.c.
Workbench now expands fixed 12-bit LZW chunks into private temporary ordinary
TD0 files. Header CRC, chunk lengths, dictionary references, final bits, size
limits and cancellation are checked; native validation still checks track and
sector checksums. No native archive checks are disabled. All six expanded
captures have 80 recorded tracks, 800 sectors and no recorded errors.
Their verified IMD/RAW conversions were added, preserving original compressed
TD0 hashes. The converter verifies every sector's address, size, available
payload bytes and findings before publishing.

Codec references: Daniel Gordon, retrocompressor (MIT), src/td0.rs blob
2a3c41e69f2fe206a843adbcd2881d62c7df84f6 and src/lzw.rs blob
05168c814395331b5c1463e966299c574e280e73. Source and license URLs:
https://github.com/dfgordon/retrocompressor/blob/master/src/td0.rs
https://github.com/dfgordon/retrocompressor/blob/master/src/lzw.rs
https://github.com/dfgordon/retrocompressor/blob/master/LICENSE
Attribution and full license are in licenses/third-party/retrocompressor-LICENSE.txt.
The independent published TOBEORNOT LZW vector, unaligned chunks, dictionary
special case, invalid references, truncation, output cap, cancellation and
private-file cleanup are tested. Native checksums validate the real captures.

Current totals: 49 disks qualified from this 176-image batch (1273 files);
68 resolved from the original 195 unresolved disks. 127 remain unresolved:
126 under _UNVERIFIED, one under _BAD. The 250-disk collected cohort now has
123 verified and 127 unresolved. No new diskdefs entries in this follow-up.
Boot bytes are verified, but boot execution is not tested.

act86, cpm8022n and cpm822ld correctly remain unresolved: an unaddressed sample
occupies the first boot-track position. Later exact rereads cannot reconstruct
that absent boot track. Keep these distinct from the successful terminal-only
cases; no further identical recognition reruns are justified without new evidence.

Shared packagers now stage every top-level runtime Python module. This prevents
new reader modules from being omitted in packaged builds, while tests remain
separate. Recognition 6 is the preview checkpoint for this follow-up.

Packaged Recognition 6 validation: isolated-runtime fixture/export checks passed;
one GUI td0 row opened decdstar, selected dec_pro, listed 46 files and exported
the qualified largest file with its expected SHA-256. The original source was
unchanged. This targeted packaged check took about three seconds. The full
recognition corpus was not rerun. See preview6-package-check.json and
preview6-legacy-window.txt. Packaged source commit: 14cd090.
