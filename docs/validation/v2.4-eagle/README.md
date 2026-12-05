# Eagle PC capture interpretation — December 4, 2026

The external eagle-pc capture contains 40 cylinders × two heads × 8 sectors × 512 bytes (327,680 bytes), uniformly mode 5, IDs 1–8, without capture-sector findings. The existing RAW is an exact ascending-ID, alternating-head flattening of the IMD. Workbench's initial rejection of ibmpc-514ds was correct for that interpretation, but did not establish that the capture was incomplete.

The successful interpretation uses all of head 0 followed by all of head 1, one reserved 4096-byte logical track, 2048-byte allocation blocks and 64 directory entries. Its 158 allocation blocks plus 4096 reserved bytes exactly cover 327,680 bytes. Repeated parameter-block-like byte sequences in the image also contain SPT 32, BSH 4, BLM 15, EXM 1, DSM 157, DRM 63 and OFF 1; this is supporting evidence, not an automatic DPB parser or a claim about every Eagle machine.

Under the previous alternating/boottrk-2 interpretation, DISKUTIL.CMD references blocks 156–157 beyond the resulting 156-block filesystem. Independent cpmcp likewise reports access beyond disk end. Under the selected side-major/boottrk-1 interpretation those blocks are present: all 23 files, including user 15 CPM.SYS and DISKUTIL.CMD, extract fully and pass structural checks.

The added `eagle-pc-320` definition leaves ibmpc-514ss and ibmpc-514ds unchanged. No machine-name rule was added to the mapping engine. IMD and TD0 use the existing unique-positive side-order trials. The external RAW uses the explicit 40×2×8×512 alternating-source hypothesis, then normalizes to side-major order. Saving RAW produces a separate file; ordinary reopening of the normalized RAW needs only the definition.

## Evidence

qualification.json pins all three original hashes, the independently flattened RAW hash and all 23 extracted file hashes. IMDU per-head decoding plus standalone cpmtools is the independent oracle. IMD unchanged Save As is byte-for-byte identical and reopens; TD0 and interpreted RAW Save As match the complete oracle bytes and reopen. All original inputs remain unchanged. Private inputs are not redistributed.

The catalogue comparison checked Workbench's previous definitions, pinned cpmtools 2.23 (139 parsed definitions), and the user's two local diskdefs copies (131 each). Legacy missing ends were closed only in temporary normalized copies for this comparison. No existing normalized equivalent was found, allowing identity skew 0/1 and equivalent logical-track grouping, while keeping physical LibDsk presets separate. This does not claim that no other catalogue anywhere contains an equivalent definition.

User reports on the alpha-fix preview: dec_pro, headssdd80 and ibm-3740 each pass IMD, RAW and TD0. These are user-reported tests, not newly automated qualifications. The eagle variant is qualified on macOS; Windows/Linux requalification remains pending.

The entry is tracked for eventual original-upstream contribution in [the submission candidate](../../upstream/eagle-pc-320.md), with an exact standalone entry, provenance, usage assumptions and status. It has not been submitted.

The signed macOS 2.4.0-eagle-fix preview pins 7b443a26d590 and includes prior Alpha/Bondwell/RAW fixes. Package integration and original/package immutability checks pass. The historical all-23-file comparison, complete normalized RAW equality and Save As/reopen checks repeated successfully against the packaged backend. Separate Eagle IMD/TD0 copies were opened for user testing.
