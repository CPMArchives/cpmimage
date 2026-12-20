# Automatic opening of verified captures

## macOS development checks

[The results](captures.csv) cover the 63 top-level groups in the private
verification archive. A group may contain several disks, and several files
can represent the same disk. The 332 paths have 327 distinct source digests.
Each group has at least one successful automatic open. All 34 RAW cases where
the previous first candidate differed from the verification record now select
the recorded definition and open successfully.

| File type | Paths checked | Automatic opens | Picker |
| --- | ---: | ---: | ---: |
| RAW | 187 | 186 | 1 |
| DSK (MYZ80) | 1 | 1 | 0 |
| IMD | 72 | 71 | 1 |
| TD0 | 72 | 71 | 1 |

The checks used renamed copies, including matching companion captures where
available. They cover every RAW and DSK path, plus selected IMD and TD0 cases.
The RAW total includes a separately reconstructed RM disk. Standalone testing
also covered the RAW files without their companions. The original damaged
RM capture needs its companion for sector recovery. The reconstructed copy
opens read-only on its own. Some converted IMDs need TD0 sector evidence.

All three picker results belong to Eagle P1. Its boot table suggests 4,096
reserved bytes. The verified 19-file interpretation starts at 8,192 bytes.
Keep the choice explicit. No automatic write permission follows from the
checks. A blank read_only_view column means the broker did not report a
special read-only view. Container and save restrictions still apply.

## Evidence and limits

The [capture records](../../../fixtures/diskdefs-verified-captures.json)
contain digests and view parameters. The existing Avatar and EPC
[reading profiles](../../../fixtures/diskdefs-reading-profiles.json) remain
separate. The catalogue builder checks definition revisions, association
records and conflicting source digests. A matching capture nominates a
definition independently of the filename. The broker still checks the
staged filesystem, reserved area and every exported file at inspection
and again on open. A new or changed capture goes through ordinary recognition.
Saved mappings and custom definitions retain priority.

* 153 records use the SHA-256 of the archive's VERIFICATION.json recorded
  in the association ledger. The separate Avatar profile covers the 154th.
  The file manifest hashes the JSON array of name, bytes and sha256 objects
  sorted by full user-prefixed name with Python json.dumps and sort_keys=True.
* 32 older records use matching exports and reserved bytes from at least
  two containers, checked against the 2.6 release inventory, with TD0
  digests bound to the association ledger. The RM reconstruction is also
  bound to the prior reconstruction report.
* MYZ80 has a 256-byte header and a short final sector. Independently
  reading the 1,024 directory slots and 16-bit allocation pointers into
  4 KiB blocks produced the same 29 files and 206,464 bytes as the reader.
  Its read-only view keeps the original track length in 128-byte units.
  No header is treated as a boot track.
* The eight AMP3 mismatches have 192 recorded directory slots and 128 in
  the preset. Both directory sizes reproduced identical exports. Automatic
  opening requires every extra slot to be unused in logical sector order
  and keeps the image read-only. Other parameter disagreements remain
  unresolved. Per-image offsets, excluded observations and traversal rules
  stay scoped to the corresponding source digest.

## Reproduction

Use a configured Workbench test environment with CPMIMAGE_ROOT and
CPMIMAGE_HELPER. Set CPMWB_VERIFIED_ROOT to the private _VERIFIED directory.
The focused suite validates the saved manifests and exercises renamed
images, changing bytes, competing definitions and read-only views.

```sh
python3 tools/build_bundled_catalogue.py --helper "$CPMIMAGE_HELPER" --check
python3 -I -B -m unittest discover -s prototype/tests -p verified_capture_check.py -v
```

To replay the recorded matrix, additionally set CPMWB_CAPTURE_MATRIX to
the absolute path of captures.csv and select test_collection_matrix. The
desktop test reviewedHistoricalImagesOpenWithoutAPicker uses
CPMWB_KRAEMER_DISKS pointing to the collection root. It checks a sequence
of normal and read-only opens and all three populated MYZ80 user areas.
