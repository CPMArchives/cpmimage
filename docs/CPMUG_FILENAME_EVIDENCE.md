# CPMUG filename usage evidence

Analyzed December 6, 2026, from the [CP/M Users Group index](http://cpmarchives.classiccmp.org/cpm/Software/UserGroups/CPMUG/00-index.txt) supplied by the user.

Source SHA-256: `3b32904a85cfe4c2ac56e3ef36c6c0b5934b7a4593d0c5ca37e045afbb741f09`.

## Method and scope

Examined all 1,703 numbered `Cvolume.item` rows: 1,693 named entries across 69 distinct represented volumes, plus 10 deleted-entry placeholders. Extracted the filename field without using description text. Excluded archive headers, unnumbered catalogue/document entries and deleted placeholders. Accepted the two named rows with incomplete size metadata (`C88.32 INV.` and `C90.02 BIZMII.BAS`) rather than silently dropping them. Counts describe catalogue entries, not unique filenames or verified directory bytes.

## Observed punctuation

Each occurrence below is in a separate entry; the separating period is excluded.

| Character | Entries | Example |
| --- | ---: | --- |
| `"` | 2 | `REMOV".ASM` (C39.41), `REMOV".COM` (C39.42) |
| `#` | 6 | `BEE#.FEX` (C35.02), `ARIT#.SUB` (C91.03) |
| `$` | 2 | `FLUB$.SUB` (C51.15) |
| `%` | 8 | `ARITH%.MUS` (C83.01), `MUMATH%.DOC` (C83.06) |
| `&` | 5 | `CHECKOU&.FEX` (C35.03) |
| `-` | 56 | `Z-LCTOUC.ACT` (C04.25) |
| `/` | 116 | `S/TREK.BAS` (C03.32), `BASIC/5.ASM` (C11.01) |

Two entries use mixed case as printed: `DISTest&.FEX` (C35.09) and `TestProt.BAS` (C78.30). The catalogue alone does not establish whether this case was recorded in the original directory, introduced in an archive, or changed during catalogue preparation. No literal `?` or `*` appeared in the extracted filename fields.

## Combined implications

Together with the [SIG/M analysis](SIGM_FILENAME_EVIDENCE.md), this gives 7,185 named indexed entries and 177 slash-containing entries. These are entry counts, not deduplicated files. The combined observed punctuation is `! " # $ % & + - / @`.

Add quote, hash, percent and mixed-case cases to filename regression coverage. In particular, test literal quote and slash names without shell interpretation or host-path splitting. Preserve source directory bytes during inspection; restrict new/imported and renamed CP/M names to uppercase pending independent confirmation (user decision, December 6). Do not infer an exhaustive character whitelist or original disk bytes from catalogue text alone; validate archive/directory samples when implementing these operations.

## Attribute-display ambiguity and pending historical example

The user reports that BetterCP/M and some DIR utilities use lowercase letters to indicate a set attribute bit for that filename character. CP/M directory name/type bytes combine seven-bit characters with high-bit attributes, so a displayed lowercase letter must not automatically be treated as a stored lowercase character. The exact BetterCP/M/DIR version and rendering behavior still need confirmation; neither of this index’s mixed-case examples is attributed to that mechanism without evidence.

The user also recalls Z-System’s help executable as `//.COM`. Retain this as a pending-confirmation regression candidate for repeated literal slashes, not a verified archive finding. Inspect an original archive/directory sample before asserting its identity.

Workbench should display attributes separately, preserve underlying source bytes and unedited attribute flags, and verify that attribute changes cannot silently rename files. Until lowercase support is confirmed, new/imported and renamed filenames remain uppercase; compatibility browsing must not silently rewrite existing names.
