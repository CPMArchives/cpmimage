# CP/M Image Workbench v2.2.1

This update fixes opening mixed-layout ImageDisk archives and dropping disk images onto an existing tab.

- INTGR.IMD opens directly to its CP/M file list in a clearly marked read-only tab. No saved RAW copy or side-selection step is required. The complete original image remains unchanged and inspectable.
- Image Information identifies the original archive and explains the read-only view. Files can be copied out intact. Complete-image conversion is offered only when the full two-sided payload and filesystem can be verified; unsupported images remain read-only. INTGR does not have a verified editable conversion.
- Dropping RAW, IMD, TD0 and other recognized disk-image files onto the file list or user-area list opens new tabs. Ordinary file import and internal CP/M file transfers retain their existing behavior.
- The bundled imdchk now reports successful checks correctly and detects truncated final sector payloads. This is a documented local correction against the pinned ImageDisk tools; other upstream tool revisions are unchanged.
- Recent Images and Pinned Images appear directly below New Image in the File menu.

The cpmwb command and bundled cpmtools, LibDsk and ImageDisk CLI selectors remain available. Existing image formats retain their supported import/Save paths. Read-only TD0 inspection remains available for captures with recorded sector errors; this update does not promise filesystem recovery from those captures.

Browser-style tab movement is planned for v2.3 and is not included.

Release publication is pending review and final builds from the merged source commit. Packages, corresponding source and SHA-256 checksums will be attached to the release after validation.
