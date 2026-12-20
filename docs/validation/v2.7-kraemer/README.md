# Kraemer catalogue and historical disks, December 20, 2026

## Catalogue decisions

The [reconciliation](reconciliation.csv) follows all 590 source IDs. Each line refers to the new file. The [change table](delta.csv) compares the sixteen affected records with the 656-entry master before the update. An empty RAW column means the native comparison found no equal projection, including cases the parser could not represent.

| Treatment | IDs |
| --- | ---: |
| Equivalent, including archived layout aliases | 214 |
| Provisional research records, including aliases | 248 |
| Conflicting with a named definition | 64 |
| Matching RAW parameters only | 47 |
| Other unresolved review | 17 |

These counts refer to Larry's source records. The master now has 667 active names. The 367 executable entries include two new EPC definitions. The other 300 comprise 295 deliberate research holds and five entries with other capability findings. The picker also offers the boot-derived Amstrad option.

Both attachments have the same filename and header date. Keep the two dated archives separate under the collection's `_SUPPORT/diskdefs-sources`. The December 20 archive also preserves the preceding master, provenance and association ledger. Each of the two private originals remains outside the repository.

| Input | SHA-256 |
| --- | --- |
| December 14 file | `0c1803f56f6fdd10548becbe5d0bccddb5251e41a13bf58e3a3e5f7f90fe1481` |
| December 20 file | `b3af250cec81fceea10ac1b94d834d168a73dac4519ede8b900462be221e2032` |
| Master before this update | `d4eee6b29b11f4c876abba088b7c844d518142a914255f958c80a377d5548de6` |

The 574 unchanged records retain their reviewed dispositions. All 582 previous IDs and their cpmtools projections survive. KC85 was already present. BIG0 is the additional ID absent from the email. The eight new IDs remain held. Three specify more blocks than fit after the stated reservation.

| ID | DSM | Maximum DSM | Additional question |
| --- | ---: | ---: | --- |
| KRA2A | 281 | 272 | Three directory blocks required, two reserved. Check 191 versus 192 entries. |
| KRA3 | 569 | 561 | Fifteen directory blocks required, two reserved. Check OS version. |
| PLY3 | 66 | 63 | Check sector count, block size, directory size and offset against the formatter. |

DSM counts from zero. The maximum is the number of complete allocation blocks left after OFS or SOFS, minus one. The 22DISK record supplies these fields. A smaller declared area can be intentional. KRA1, KRA2 and PLY2 need confirmation before increasing any limit. Preserve standalone COMPLEMENT in all four Krause records. BIG0 and A1 disagree on rate. PLY1 uses a different sector sequence in its cpmtools projection.

Larry reduced DSM by one on eight existing entries. Each new value equals the computed maximum.

- ADV7 now matches DAV1 on physical fields, both sector lists, disk parameters and native geometry. The searchable alias adds no machine verification.
- AMS0, ICL3 and SCH1 retain their holds. ICL3 uses a 36-sector reservation and SCH1 starts at sector ID 193. OLY4 now has DSM 311 while OLY3 still has 312. Separate the Olympia People from the Olytext and preserve the earlier link in the historical snapshot.
- DEC1 still lacks a unique physical match. MAG1 retains an extent discrepancy. RML1 now agrees with the recorded DSM 73 but repeated IDs still require investigation.

## Avatar TC1

Use `avatar-tc1` together with the explicit OUTBACK profile for each of the two populated captures. Read side zero from cylinder 0 to 39 and side one from 39 to 0. Apply filesystem skew once. The original companion RAW files use alternating tracks. Applying the definition directly to those bytes would skip the required reordering.

| Capture | Result |
| --- | --- |
| AVARTAR2.IMD | Both side-major orders list the same 19 names. OUTBACK matches 19 of 19 separate files. OUTOUT matches 4. |
| AVATAR1A.IMD | 26 files exported. Only OUTBACK reproduces L80.COM from both Oettle & Reichler 008 and P112 P110CPM2/0/L80.CPM. The capture log describes added tools. |
| AVARTAR1.IMD and AVTR-TC1.IMD | Reversing the second side leaves every byte unchanged. These captures cannot settle traversal. |

Before automatic recognition, the development build could infer OUTOUT on an unprofiled AVARTAR2.IMD. A clean directory alone is insufficient. Keep the tested mapping beside its specific copy. The AVA1 comparison retains its catalogue-wide RAW-only disposition. The two capture results do not establish a default for every Avatar image. No original sidecars were installed.

## Oettle & Reichler EPC

Both CP/M Plus layouts use 80 cylinders, alternating heads, four reserved tracks and 128 directory slots. The source text files include labels and STAT output. The file AUTODPB1.ASM on the disks supplies the geometry and translation tables for drive types 1 and 3. The Oettle&Reichler.txt names OR03 and OR01 use the opposite numbering. Use the geometry to match them.

| Definition | Images | Sectors per track | Allocation block | DSM | ID order |
| --- | --- | --- | --- | ---: | --- |
| oer-epc-702 | 001, 004 | 9 × 512 | 2 KiB | 350 | 1,4,7,2,5,8,3,6,9 |
| oer-epc-780 | 005, 006, 008, 009 | 5 × 1024 | 4 KiB | 194 | 1 through 5 |

The RAW pairs 001/004 and 005/009 are identical within each pair. Count four unique payloads. All four of those numbered captures export the same 84 files across the two geometries. Disk 006 has 81 files with 64 exact matches to 005. Disk 008 has 34 files and is labelled nonbootable. Boot-byte comparisons include the reserved region on all six disks.

On 005.IMD the picker previously ranked 22disk-dat2 first. It describes 10 × 512 instead of the observed 5 × 1024. The 780 KiB capacity and 32 records per block establish 195 blocks. SCopy PC8000 specifies 194 blocks. Leave its DSM 193 unresolved. PC8000-2 agrees with the 702 KiB geometry but its CP/M 2.2 assumption remains provisional. None of the labels establishes a general PC8000 machine association.

## Automatic recognition

The [reading profiles](../../../fixtures/diskdefs-reading-profiles.json) use the definition revision, traversal, reserved-byte hash and user-zero export manifest. The six populated references come from [the image investigation](images.json). The sparse Avatar reference uses the same reserved area and the one AVATAR.SYS export from the [previous independent check](../v2.4-recognition/short-checksum-qualification.json). Filenames of disk images play no part in matching.

Automatic opening requires one confirmed profile. A populated directory, clean allocation, an exact reserved area and matching names, sizes and hashes for every file are required. The broker checks the source and definition again on open. Explicit mappings take precedence. A complete search retains competing candidates. An IMD interpretation using the actual sector units ranks above a regrouped view when other evidence ties. No broader machine or write certification follows from a match.

| macOS ARM64 control | Result |
| --- | --- |
| AVARTAR2 and AVATAR1A | OUTBACK reproduced 19 and 26 exports respectively. The competing OUTOUT manifests differed. Automatic IMD saves reproduced the previous explicit-profile results. Reordered RAW inputs stay read-only. |
| AVARTAR1 and AVTR-TC1 | The two IMDs, shared RAW payload and original TD0 reproduce AVATAR.SYS. The bytes cannot distinguish side order. Open read-only. |
| EPC 001/004, 005/009, 006 and 008 | All six IMDs and four unique RAW payloads match the reviewed EPC layouts. A modified 005 boot area prevents automatic opening while preserving the recorded sector-size preference. |
| Negative controls | A changed Avatar side one prevents automatic selection. An intervening mapping or changed source invalidates the pending open. TeleVideo vsx-cpm and Multitech mic504_1 share the 702 KiB layout's byte count and retain their own exports. |

The desktop test opens four renamed scratch copies without a picker and checks the selected definition and file count. The broker tests cover detached and paired sources, reserved bytes, file contents, original preservation and missing or conflicting evidence. The earlier five-platform write results below apply to the explicit profiles at that checkpoint. Automatic recognition has been exercised locally on macOS.

## RAW and IMD write qualification

All 60 Save As cases passed. Each target exercised six distinct payloads in both RAW and IMD. The saved RAW bytes, saved IMD bytes and exported test files matched across macOS ARM64, Windows ARM64 and x86-64, and Linux ARM64 and x86-64. The Windows and Linux runs used ARM64 guests with x86-64 emulation. This covers the broker and native helpers. It does not qualify installers or automatic recognition.

| Copies | Selected definition | Checks specific to the copies |
| --- | --- | --- |
| AVARTAR2, AVATAR1A | `avatar-tc1` | Wrote on side one. Required an explicit OUTBACK mapping on IMD and retained it on reopen. Rechecked NULU152A.LBR or L80.COM against known bytes. RAW used an OUTBACK projection. Keep the alternating companion originals unchanged. |
| 001 | `oer-epc-702` | Reached the final two allocation blocks, 349 and 350. |
| 005, 006 | `oer-epc-780` | Rejected the addition on a full disk, then replaced AUTODPB1.ASM in scratch. |
| 008 | `oer-epc-780` | Added a file and checked the reserved region on a nonbootable disk. |

The test discards and reapplies each edit, saves to a new file, reopens it and compares the exported bytes. An independent allocation check restricts changes to the intended directory slot and data blocks. The IMD check preserves the comment, track order, recording modes and sector addresses. Original hashes match all ten source pairs. The duplicate EPC payloads and the two Avatar captures with indistinguishable side orders do not count toward the six.

The [write evidence](../../../fixtures/diskdefs-historical-writes.json) ties each result to a definition revision, mapping and input hashes. The [platform report](write-qualification.json) records passing test counts and the SHA-256 of each target's results serialized with Python `json.dumps(results, sort_keys=True, separators=(',', ':'))` in UTF-8. One write test contains twelve cases. The four guest targets also ran the Kraemer, SCopy, SIGM export, catalogue workload and OUTBACK controls. The macOS catalogue count includes inherited tests from unittest discovery. The guest runs use the catalogue suite's explicit test list.

## Reproduction and scope

The [image evidence](images.json) records hashes and counts without redistributing disk contents. Every companion RAW file matches the corresponding IMD decoded in alternating track order with sectors sorted by ID. Export checks compare a sorted JSON map of lowercase user-zero filenames to file length and SHA-256, using compact separators. Stock cpmtools exports independently matched all eight populated test manifests. The separate write suite requires private inputs under `avatar` and `Oettle-Reichler` and skips when CPMWB_KRAEMER_DISKS is unset.

Run from the repository root with the Workbench Python environment, the native helper in CPMIMAGE_HELPER and a private scratch directory. COLLECTION points to the local collection root.

```sh
sources="$COLLECTION/_SUPPORT/diskdefs-sources"
python3 tools/reconcile_kraemer_update.py \
  "$sources/2026-12-14-kraemer/originals/LKREGCPM2017145-exp-comp.txt" \
  "$sources/2026-12-20-kraemer/originals" "$SCRATCH/catalogue" "$CPMIMAGE_HELPER"
python3 tools/check_kraemer_images.py "$COLLECTION" "$SCRATCH/evidence"
python3 tools/build_bundled_catalogue.py --helper "$CPMIMAGE_HELPER" --check
CPMIMAGE_ROOT="$PWD" CPMIMAGE_HELPER="$CPMIMAGE_HELPER" \
  CPMWB_KRAEMER_DISKS="$COLLECTION" CPMWB_WRITE_RESULTS="$SCRATCH/write.json" \
  python3 -I -B -m unittest discover -s prototype/tests -p kraemer_write_check.py -v
CPMIMAGE_ROOT="$PWD" CPMIMAGE_HELPER="$CPMIMAGE_HELPER" CPMWB_KRAEMER_DISKS="$COLLECTION" \
  python3 -I -B -m unittest discover -s prototype/tests -p kraemer_recognition_check.py -v
QT_QPA_PLATFORM=offscreen CPMIMAGE_ROOT="$PWD" CPMIMAGE_HELPER="$CPMIMAGE_HELPER" \
  CPMIMAGE_PYTHON="$(command -v python3)" CPMWB_KRAEMER_DISKS="$COLLECTION" \
  "$BUILD/gui-check" reviewedHistoricalImagesOpenWithoutAPicker
```

Compare the staged master and update ledger to fixtures, the snapshot to prototype/tests and the CSVs to this folder. The image check writes the two explicit mapping profiles, images.json and the proposed EPC evidence rows in scratch. The association ledger keeps one row per unique RAW payload. Recheck a changed definition before attributing its previous evidence. The historical snapshot restores only the pre-update records needed by the earlier assembly tests.
