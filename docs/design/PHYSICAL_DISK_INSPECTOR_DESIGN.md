# Approved Physical Disk Inspector design

Approved by the user on December 3, 2026. This locks the design; implementation is a separate next step. The interactive reference is physical-disk-inspector-approved.html.

Keep the filename prominent and source metadata expandable. Use a cylinder/sector map with head selectors above linked sector details and recorded bytes. Selecting a sector updates its details and bytes immediately without opening a separate window.

Display offset, hexadecimal bytes and ASCII side by side. Printable ASCII bytes 0x20–0x7e appear as characters; other bytes appear as dots. Selecting either representation highlights the same byte in both. Keep both representations aligned and scrolling together, with readable sizing as the window changes. The mockup's excerpt is illustrative; the implementation must provide all available bytes.

Retain explicit missing-payload states without substituting bytes or ASCII dots for missing data. Recorded errors remain visible when their bytes contain readable text. Preserve source identity, complete fingerprints, track metadata, recorded addresses, scan order, duplicate observations, unavailable sectors, deleted-data marks and uncertainty under appropriate visible status and expandable technical evidence. Inspection remains read only.

The uniform 40-cylinder grid and sample boot text are illustrative only. Actual layouts must accommodate recorded track geometry, variable sector sizes, repeated or nonsequential IDs, absent IDs and incomplete track information without inventing geometry or conflating density with filesystem ownership. Preserve independent access to repeated observations and distinguish physical position from recorded sector address.
