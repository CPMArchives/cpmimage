# Disk-definition master and verification workflow

The user-designated master catalogue is:
`/Users/nathanael/Downloads/cpm disks/_SUPPORT/diskdefs-master`.
Its tracked mirror is `fixtures/diskdefs-master`; machine, model, ROM and disk
associations with provenance are in `fixtures/diskdefs-associations.json`.
`fixtures/diskdefs` is the smaller Workbench catalogue, not the complete master.

After a verified definition addition/correction, a new verified machine/model
association, or a move into `_VERIFIED`, synchronize the master with:

```
python3 tools/sync_diskdefs_master.py \
  --master '/Users/nathanael/Downloads/cpm disks/_SUPPORT/diskdefs-master' \
  --collection '/Users/nathanael/Downloads/cpm disks' --write
```

The synchronizer backs up original bytes, preserves research definitions and
comments, retains superseded active directives as comments, and updates the
tracked mirror and association ledger. Keep its output in the same change as
the verified discovery. If the local master is unavailable, update the tracked
mirror without deleting its additional entries, and report that local sync is
pending. Do not replace the complete master with the smaller bundled catalogue.

Before inventing a new definition, consult the master's additional research
entries as candidate layouts. Research entries and physical variants retain
their provenance and provisional status until tested. Keep image-specific view
offsets or transforms scoped to the relevant disk instead of applying them to
every machine that shares a format. Record actual machine/model/ROM descriptions
from archive evidence; a count of disks is not a count of distinct machine models.

Reuse completed conversion, inventory and verification results. Rerun a check
only when its inputs or relevant code changed. Test affected groups; reserve
whole-corpus reruns for a release checkpoint. Use 'verified' for established
format recognition and file/boot-byte readability; do not repeatedly add a
hardware-boot caveat to routine reports.
