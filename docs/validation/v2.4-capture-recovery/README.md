# Coverage-qualified read-only capture recovery

2026-12-04, macOS arm64 development preview; not a cross-platform release.

RM rml22c56.td0 / IMD now offer the existing rm-sd definition as a read-only
recovery interpretation. All 24 entries (21 in user 0, two in user 15, one in
user 10; three are zero-length) and 6144 reserved boot bytes export through
Workbench and match the independent qualification in ../v2.4-rm-sd. Both
originals remain unchanged. Historical file authenticity and actual booting
have not been tested.

The initial recovery path supports CP/M 2.2, one physical head, all track
addresses present, an unambiguous contiguous sector-ID convention established
by fully recorded tracks, and a completely recorded directory. Known identical
healthy copies may agree on bytes; missing, unhealthy or conflicting copies
remain unavailable. Other recorded IDs remain in the original inspector.

The native engine remains authoritative for listing, allocation consistency
and file extraction. An independent bounded coverage walker reconstructs the
exact native file lengths/extent references and checks every export against
recorded payloads. A private probe uses synthetic slots only for the native
engine to inspect the known directory; those slots are never recovery evidence.
Files touching unavailable bytes are withheld, file previews/exports are
allowlisted, and boot export requires every reserved byte. Disk saving, editing,
conversion, working-view comparison/hex/structure tools and reinterpretation
are blocked so private probe bytes cannot be emitted or mistaken for evidence.
Original capture inspection remains available, including duplicate records.

The chooser and Image Information explain recovery limits, withheld file names
and boot availability. Native window tests open both real containers, inspect
all user areas, verify PIP.COM export, verify the truthful information text and
exercise Edit -> Export system tracks through its file picker, comparing the
6144-byte boot export hash. Detection/open/export completes in about 5.5 seconds
in these checks after caching negative empty-tail probes (normal 30s deadline).

Synthetic native-broker tests cover intact exports, unavailable file sectors,
conflicting duplicate copies, missing boot sectors, missing directory bytes,
blocked save/working hex, original metadata and source preservation. Existing
scoped-view, mixed-boot, container-inspection and catalogue suites pass. Broader
allocation variants, partial-directory recovery, multi-head recovery and RAW
recovery without sector provenance remain future work. The lcpm22 partial-
directory example is intentionally not claimed as solved.
