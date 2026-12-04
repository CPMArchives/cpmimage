# eagle-pc-320 — cpmtools diskdefs submission candidate

**Status:** Locally qualified; not submitted.  
**Prepared:** December 4, 2026.  
**Proposed destination:** Michael Haardt, michael@moria.de, original [cpmtools upstream](https://www.moria.de/~michael/cpmtools/). The [GitHub repository](https://github.com/lipro-cpm4l/cpmtools) is an unofficial fork; do not describe a contribution there as original-upstream acceptance. Contact checked against [Michael's homepage](https://www.moria.de/~michael/) on the preparation date.  
**Local implementation:** Workbench source commit 7b443a26d590; bundled in fixtures/diskdefs.  
**Proposed identifier:** eagle-pc-320, subject to the upstream maintainer's preferred naming.

## Proposed entry

The [standalone entry](eagle-pc-320.diskdefs) can be used as a small diskdefs catalogue:

```text
diskdef eagle-pc-320
# LibDsk observed Maslin capture: 40 cylinders, 2 heads, 8 sectors/track, 512 bytes/sector; IDs 1..8.
# Recording: MFM, 250 kbps. Tested RAW order: SIDES_OUTOUT (all head 0, then all head 1).
# Base preset ibm320 has SIDES_ALT defaults; these comments do not change or convert byte order.
   seclen 512
   tracks 80
   sectrk 8
   blocksize 2048
   maxdir 64
   skew 0
   boottrk 1
   os 2.2
   libdsk:format ibm320
end
```

This is one filesystem definition for matching images, not one definition per image file. No format-name-specific mapping code is required in Workbench. The `os 2.2` line selects cpmtools directory semantics; it does not claim that the disk boots CP/M-80 rather than CP/M-86.

## Why a separate entry

The existing ibmpc-514ss describes a 160 KiB single-sided geometry and does not fit this capture. The bundled ibmpc-514ds has the same total 320 KiB physical capacity but reserves two logical tracks. The qualified Eagle interpretation reserves one 4096-byte track and uses side-major order. With the wrong two-track interpretation, DISKUTIL.CMD appears to reference blocks past disk end. With the qualified interpretation all of that file is present and exports completely.

No normalized filesystem equivalent was found in Workbench's previous catalogue, pinned cpmtools 2.23 (139 parsed definitions), or either of the user's local catalogues (131 each). Physical LibDsk presets were compared separately. This is a bounded catalogue check, not a claim that no other public collection has an equivalent definition. Existing IBM entries are unchanged.

## Input provenance

Maslin archive relative path: sydex/eagle/eagle-pc.td0. The local 1995 and 1997 archive copies have the same SHA-256 as the TD0 used in qualification:

```text
TD0  80d4bc5d396191d88906ef77124b80ae2bff3fdd77cf545eab965ee782a8dfb9
IMD  eda9e9983b873c1d6b24697960e031f4afd077ae1f438a547352134a52f1d144
RAW  5e8959869390422856e72236d5eb331f9cae9c2057703a2a1d69073e238b38cf
```

The IMD and RAW are derived views, not independent historical captures. The TD0/IMD record 40 cylinders × 2 heads × 8 sectors × 512 bytes, IDs 1–8, uniformly MFM/250 kbps, with no capture-sector findings. The supplied RAW matches ascending-ID alternating-head flattening exactly. Historical images are not included in this repository or automatically attached to a submission. The proposed name describes the tested capture and does not establish compatibility with every Eagle PC disk.

## Required RAW ordering

Use a normalized RAW containing all head-0 tracks in cylinder order, then all head-1 tracks, with ascending sector IDs within each track. A diskdefs entry does not encode this track-order conversion. The libdsk:format preset does not by itself promise the required side order for direct IMD/TD0 access.

A POSIX reproduction using the qualified IMD and ImageDisk IMDU is:

```sh
imdu eagle-pc.imd head0.raw -B -Q -X1=0-255
imdu eagle-pc.imd head1.raw -B -Q -X0=0-255
cat head0.raw head1.raw > eagle-side-major.raw
CPMTOOLS_DISKDEFS=./eagle-pc-320.diskdefs cpmls -f eagle-pc-320 eagle-side-major.raw
CPMTOOLS_DISKDEFS=./eagle-pc-320.diskdefs cpmcp -f eagle-pc-320 eagle-side-major.raw 0:DISKUTIL.CMD diskutil.cmd
CPMTOOLS_DISKDEFS=./eagle-pc-320.diskdefs cpmcp -f eagle-pc-320 eagle-side-major.raw 15:CPM.SYS cpm.sys
```

The qualified normalized RAW hash, all 23 file sizes/hashes and original-source hashes are in [qualification.json](../validation/v2.4-eagle/qualification.json). The reserved track plus 158 allocation blocks exactly covers 327,680 bytes. Parameter-block-like sequences within the image agree with DSM 157, DRM 63, BSH 4, BLM 15, EXM 1 and OFF 1; this is supporting evidence, not a general automatic DPB detector.

## Validation and remaining follow-up

All 23 files, including user-15 CPM.SYS and DISKUTIL.CMD, agree across Workbench IMD, TD0 and interpreted RAW and independently extracted IMDU/cpmtools bytes. Structural checks are clean; originals remain unchanged. Unchanged IMD Save As is identical and reopens; normalized RAW saves match the full oracle and reopen. See the [complete qualification record](../validation/v2.4-eagle/README.md).

The macOS preview is locally qualified. Linux/Windows requalification and review of the identifier/usage notes remain appropriate before external submission. When a submission is authorized and made, record its date, destination, exact patch, correspondence or issue URL and upstream disposition here and in the contribution index. Do not mark this accepted merely because it ships in Workbench.
