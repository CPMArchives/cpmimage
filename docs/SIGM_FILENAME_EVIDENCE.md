# SIG/M filename usage evidence

Analyzed December 6, 2026, from the [complete SIG/M catalogue](http://cpmarchives.classiccmp.org/cpm/Software/UserGroups/SIGM/-CATALOG.ALL) supplied by the user.

Source SHA-256: `c72b764efd142b15d3d4fce3d016219e7dee4faac3795a0bf8ae524eee4a6820`.

## Method and scope

Parsed the fixed-width name and extension fields of every numbered volume/item row. All 5,492 numbered rows parsed successfully, covering 310 distinct volumes. Removed right-hand field padding and excluded the separating period from character counts. Descriptions, headers, unnumbered catalogue/abstract entries and summary lines were not counted. Counts describe catalogue entries, not unique filenames or independent disk-directory verification.

## Observed punctuation

| Character | Occurrences in name/type fields | Example |
| --- | ---: | --- |
| `!` | 3 | `COMPARE.!!!` (19.31) |
| `$` | 7 | `X$UTIL.SAM` (53.39) |
| `&` | 3 | `NAME&ADD.DOC` (28.23) |
| `+` | 21 | `CUB++.DAT` (69.7) |
| `-` | 404 | `BDOS-PAT.ASM` (4.3) |
| `/` | 61 | `BMAP7/11.ASM` (4.4), `DIRS10/1.ASM` (4.9) |
| `@` | 4 | `TALK@.LIB` (50.30) |

No lowercase letters, literal question marks or asterisks appeared in these numbered filename fields. Absence from this catalogue does not establish that a character cannot occur on a CP/M disk.

## Workbench implications

- Treat slash names as established CP/M usage, not malformed host paths. Add regression cases for the observed punctuation, including punctuation in extensions and repeated punctuation.
- Require uppercase for new/imported and renamed CP/M names pending independent confirmation of lowercase support (user decision, December 6). Preserve existing lowercase bytes when browsing or exporting; this catalogue does not establish an on-disk uppercase-only rule.
- Keep exact file identity separate from wildcard selection and host filename translation. Question marks and asterisks remain wildcard syntax for ordinary CP/M commands.
- Do not restrict accepted characters to this observed set. Qualify other characters against the relevant CP/M implementation and Workbench backend.

The [Digital Research CP/M 2.2 CCP source](https://github.com/brouhaha/cpm22/blob/main/ccp.asm) supplies implementation evidence: `translate` uppercases command input, while `delim` and `fillfcb` do not treat `/` as a filename delimiter. Documented conventions, utility-specific parsing and actual directory bytes must be distinguished.
