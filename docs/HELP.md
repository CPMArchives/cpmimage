# BetterW/B Help

BetterW/B is pronounced **Better Workbench**. The name changed in the 2.6 preview. Existing settings, disk definitions and the `cpmwb` command carry over.

## Menu keyboard access

On Windows and Linux, use **Alt+F/E/V/W/S/H** to open File, Edit, View, Workbench, Settings or Help. Menu access letters use the platform's usual underline indicators. On macOS use **Option+F/E/V/W/S/H** while browsing; the native system menu-bar labels stay unchanged. Access letters are underlined inside the dropdown menus, and pressing an assigned letter immediately activates its enabled command. Option combinations continue to enter characters in text fields, editable lists and input-method controls, and do not redirect input from modal dialogs. Leave text entry before using these direct menu shortcuts.

Once a menu is open, whether by mouse or keyboard, press its indicated letter to activate an enabled command or open a submenu. These single-letter commands do not apply outside an open menu. Existing Command/Ctrl shortcuts, arrow navigation, Enter and Escape remain available.

**File:** O Open, N New, R Recent, P Pinned, F Format, S Save, C Convert to Editable Image, A Save As, D Discard, X Export, I Image information, L Load catalogue, U Use bundled diskdefs, E Disk Format Editor, T Pin/Unpin current image.

**Edit:** C Copy, X Cut, V Paste, R Rename, I Import, E Export files, D Delete, U Move to user area, A Attributes, S System Tracks, M Edit IMD comment. **System Tracks:** E Export, R Replace, V View. For example, **Option+E, S, V** on macOS (or **Alt+E, S, V** on Windows/Linux) views reserved system tracks.

**View:** V View File, O Toolbar, B Workbench Toolbar, U Show All User Areas, T New Tab, W Close Tab, M Move Tab to New Window, F Full Screen. Full Screen is checked while active; choose it again to leave full-screen mode.

**Workbench:** D Disk Analysis, P Physical Disk Inspector, F Filesystem Structure Inspector, C Compare Images, K Filesystem Check, I Investigate Unknown Format, O Compare Physical Captures.

**Settings:** F Filename translations, K Keep automatic save backups, S Save disk definitions beside images, H Show routine disk-definition save warnings, O Convert single-file exports to text, M Format favorites.

**Help:** A About, H application Help, O Online Help, L License notices. macOS may place About in the application menu instead.

On macOS keyboards with media/dictation functions on the top row, hold **Fn** to send a function key: **Fn+F2** for Rename, **Fn+F4** for Attributes and **Fn+F6** for Move to user area. The same commands are available through the menus.

## Zoom keyboard shortcuts

Focus a zoomable view or one of its zoom buttons. Use **Cmd+ / Cmd− / Cmd0** on macOS, or **Ctrl+ / Ctrl− / Ctrl0** on Windows/Linux, for Zoom in / Zoom out / Fit or Reset. Unshifted **Cmd/Ctrl+=** also zooms in; **Cmd/Ctrl+Shift+=** works where `+` shares the `=` key. Keypad plus/minus are supported.

These commands apply to file text/hex previews, WordStar pages, allocation maps, physical track maps and sector bytes. Upper-map and lower-byte zoom remain independent. Shortcut hints appear on the zoom buttons. Editable text fields retain their typing and editing commands; focus the view again to zoom it.

## Physical track map zoom

In the Physical Disk Inspector, use the upper **− / Fit / +** controls to resize track rows independently of the lower hex view. **+** makes cells easier to select; use the right-hand scrollbar for tracks outside the viewport. **Fit** restores an overview of all tracks in the current head filter. Zooming preserves the selected sector, and keyboard navigation scrolls it into view. Use arrows to navigate cells, **Page Up/Down** to move by a viewport, **Home/End** for the first/last cell in a row, and **Cmd+Home/End** (macOS) or **Ctrl+Home/End** (Windows/Linux) for the first/last filtered track. **Enter** inspects the selected cell.

Right-click a filename to access the same View, Export, Copy, Cut, Paste, Rename, Move, Delete and Attributes actions used by the menus. Right-clicking an unselected file selects it; right-clicking within a selection preserves that selection. Commands that currently operate on a single file are disabled for multiple selections. Attributes supports up to 256 selected files: mixed checkboxes preserve each file’s value until you explicitly set or clear that flag. Expand **Advanced attributes** for F1–F4; their meanings depend on the operating system and utilities. Other recorded flags are shown read-only and preserved. Attribute changes affect the private working image until Save and can be reversed with Discard. Read-only images retain viewing, copying and export; file changes are disabled.

## Open an image

Choose **Open image** and select a disk image. If the format picker appears, compare the suggested definitions or search the catalogue. A plausible directory is evidence for an interpretation. Confirm the disk definition before making edits.

### Automatic opening of reviewed disks

Workbench can recognize the reviewed Avatar TC1 and Oettle & Reichler EPC disks even if you rename the image. It checks the reserved tracks, directory, allocation and contents of every file against a reviewed layout. Your explicit mapping or saved format choice takes precedence. Other disks with the same capacity can still require a choice.

On the two populated Avatar IMDs, file contents distinguish OUTBACK from OUTOUT even though the filenames agree. When saving a new IMD, keep its format sidecar with it. The companion RAW files store alternating sides. Workbench reorders those bytes in a private read-only view. When reversing side one makes no difference, Workbench can show the files but leaves the side order unresolved.

### Why an image did not open or opened read-only

Look above the file list. The notice explains what Workbench found and shows the actions available for this image. In the format picker, check the first line of the findings for the selected definition.

- **Could not open** means Workbench could not verify that interpretation. For example, a file may need data beyond the end of the image. Check the selected format or try a complete copy. **Opening details…** shows the diagnostic code. When Workbench has retained the source, use **Try another format…**, **Inspect bytes…** or **Inspect disk…** directly from the notice.
- **Read-only** means you can browse and export listed files. More than one side order might produce a plausible directory, or saving might lose recorded information. Check exported contents when the order is uncertain. A deleted data mark describes a sector. It does not establish that anyone deleted a CP/M file.
- **Read-only recovery** lists only the files Workbench could recover in full. Choose **Image details…** for the withheld filenames and known sector locations. An unavailable boot sector can block system track export even when every file is readable.
- **Read-only inspection** lets you examine original records when Workbench cannot open the whole image as a filesystem. **Inspect disk…** remains available after you close the initial inspection window.

For a separately opened IMD side, **Convert to Editable Image…** checks whether Workbench can preserve the complete disk in a new image. It leaves the original unchanged.

## Preview another interpretation

Click the current **Image layout** to open **Interpret using…**. With the definition list focused, Up/Down previews the selected definition’s directory in the dialog. The active file list and private edits stay unchanged. **Apply** runs the normal format-change checks; **Cancel/Escape** retains the original interpretation.

The default list excludes established byte-extent conflicts. **All definitions** also offers excluded entries with an explanation. RAW has no recorded geometry: a matching byte count does not prove sides, sector order or file integrity. Previews read the directory records needed by cpmtools; they do not extract file contents. Failed previews show a concise explanation. Rapid navigation supersedes stale results.

This development increment previews ordinary catalogue definitions, including the current private filesystem view. Generated reading-layout proposals retain their existing checked review workflow. Broader original-container mapping trials, geometry-aware side filtering and opening uninterpreted images for persistent physical inspection remain planned.

## Edit disk format definitions

The **Workbench** menu is always available. Use **View → Workbench Toolbar** to show or hide its icons. The toolbar starts hidden.

Open **File → Disk Format Editor…**, or choose **Disk Format Editor…** from the format picker. Use **New** to enter a definition, **Duplicate** to copy a catalogue entry under a new identifier, or **Import format…** to review a diskdefs file, a 22DISK text definition or a Workbench interpretation.

### Import a 22DISK definition

1. Select the text file. Workbench accepts both the original spelling (`DENSITY FM, HIGH` and `SECTORS 26,128`) and Larry Kraemer’s spelling (`DENSITY FM HIGH` and `SECTORS 26 128`). Leave the sector lists as supplied.
2. If the file contains several definitions, search by name or description. For Larry’s combined file, select the **22DISK** row for the desired name and choose **Review definition**. A **diskdefs** row with the same name is a separate conversion that may omit physical details.
3. Check the proposed sector order, recording mode, reserved space and CP/M version. **View source…** shows the original entry, including after saving. A 22DISK import assumes CP/M 2.2. Annotated diskdefs can specify `sides`, `datarate`, `fm`, `heads`, `cylinders` and `secbase`. Review any assumed values before use.
4. If a setting needs evidence from a disk, the editor shows the source and the reason for review without replacing the current draft. A missing `END` prevents selection of that block.

**Directory and extent conflicts.** `AL0/AL1` marks the blocks reserved for the directory. Each entry needs 32 bytes. `EXM` controls how much file data one entry describes. The editor reports both problems when they occur together. Check the disk parameter block on a system disk before changing either value.

For the **P112** kit, choose `p112` for the 2005 Z-System RAW images (two system tracks, 256 directory entries) or `p112-old` for the original 1996 boot image (one system track, 128 entries). The 22DISK P112 entry in Larry’s file combines the larger directory with the smaller reservation and stays under review.

**SKIP and boot tracks.** For a 22DISK entry with a track reservation (`OFS`), the editor compares how many blocks fit if track 0/0 counts toward the reservation or comes before it. Open the Physical Disk Inspector and check **Source details** on a capture. If OFS is 2 and includes track 0/0, look for the directory after the measured first track and one more track. A 3,328-byte first track followed by an 8,192-byte track puts the directory at byte 11,520 in the decoded data. Check the sector contents before choosing a layout. The definition stays under review even if only one count fits.

**Allocation limits.** DSM is the last block CP/M may use. For example, DSM 255 lets CP/M use blocks 0 through 255, including the directory. A disk can have additional sectors beyond this range. Workbench keeps the full disk geometry and excludes those sectors from file allocation.

If the declared blocks exceed the available space, Workbench keeps the source under review and shows the byte shortfall. Check the block size, the number of sides and cylinders, and the boot reservation against a system disk. `OFS` counts tracks and `SOFS` counts sectors. A partial block cannot hold a complete allocation block. Check the disk parameter block before editing DSM. Changing from 257 blocks to 256 changes how CP/M reads file pointers.

When a 22DISK definition sets a smaller limit, **Calculated layout** shows the limit and how many complete blocks it excludes. Check the geometry and reservation against a known image before editing. You can rename the interpretation. The editor locks the layout because changing the block size, skew or boot reservation would move the protected sectors. Select **New definition** to investigate another layout.

Use **Export interpretation…** to transfer this format. Save keeps a `.cpmformat.json` file with the image. A smaller allocation limit uses version 4, or version 5 when the definition also specifies unusual head labels. Keep the two files together. Earlier versions of Workbench cannot apply these records. The `workbench:blocks` line in the preview is private to Workbench’s helper. A standalone cpmtools diskdefs file cannot carry the complete interpretation.

**Recorded head labels.** The first number after `SIDE1` or `SIDE2` is the head label written into sector headers. For example, Xerox XER7 uses 240 and 242 on physical sides 0 and 1. Two sides can even use the same label. Workbench keeps these labels in a version-5 interpretation and locks the layout to the source definition.

Choose **Test against image** with an IMD to check all recorded labels, cylinders, sector IDs, sizes and recording modes. A missing side, a wrong label or a damaged sector prevents an editable open under that definition. Save a copy in the original container and keep its `.cpmformat.json` file. The IMD copy retains the physical sides, scan order and recorded labels.

A complete RAW image can be used if you know it already follows the declared track and sector order. It has no sector headers to check. Use IMD for a definition that also requires complemented data, such as SHA1. Keep original TD0 captures for inspection.

**Recorded cylinder numbers.** If a 22DISK definition specifies COLUMBIA or EVEN-ODD, the editor suggests an address to check in Physical Disk Inspector. For example, on a 40-cylinder COLUMBIA disk, look at physical track `1/1` for sector headers marked `41/1`. EVEN-ODD predicts `3/1` there. Check the pattern across both sides of an IMD or TD0 capture. A matching address alone cannot tell you the order in which CP/M reads files. These definitions remain under review.

When a two-sided 22DISK entry omits `ORDER`, Workbench reports the alternating-side default. The editor keeps a valid smaller extent mask as an explicit **Logical extent factor**. To check it, compare a file large enough to span two directory entries.

**Different sector orders on the two sides.** With alternating sides (`ORDER SIDES`), Workbench can keep a separate sector order for each head. For example, the Sharp MZ 3541 entry SHA5 has 40 cylinders with five sectors on each side. The editor shows 40 logical tracks of ten sectors. The first five positions in the skew table describe head 0 and the last five describe head 1. The two reserved physical tracks occupy one logical track. The inspector still shows each side separately.

Keep the version-5 interpretation with the image. The two sides can have different sector IDs and gaps in the numbering. For RAW, store just the recorded sectors in ascending ID order on each physical track. Leave out padding for absent IDs. If a change would erase an imported sector map, the editor asks you to use **New** for the different layout.

### Check and save a format

Enter the sector size, track groups, and sectors per track as cpmtools should see them. For a synthetic RAW layout, these groups can be logical. An IMD, JV3, or DMK may supply physical sector IDs and track information, while the definition still supplies the CP/M allocation, directory, and boot settings. **Use mapped sector layout** fills only the sector size, track count, and sectors per track from a verified mapping. CP/M skew applies to the resulting RAW slots.

Use **Validate** to check the definition. Use **Test against image** with an IMD, JV3 or DMK to check the explicit physical layout. RAW bytes alone cannot confirm recording mode or sector IDs. Check that the RAW file is already in the expected track order.

Use **Save format…** to add a personal definition under a unique identifier or update an existing personal entry. To apply a change, reopen the image with that entry. **Export interpretation…** saves the source, CP/M definition and physical layout together in a `.cpmformat.json` file. **Export diskdefs…** is available for ordinary standalone definitions.

The editor continues to read compatible existing mapping sidecars. Opening, checking, or exporting from an image preserves those sidecars. Use **Preview mapping conversion…** to compare an existing sidecar with the proposed strict form. Confirm the replacement only after reviewing supplied defaults and any metadata that would be removed.
## Browse and export files

Select a numbered user area or choose **All** to browse across user areas. The **User** column identifies each file's area in that view. A CP/M record holds 128 bytes. The logical byte count can include padding from the original import.

With the file list focused, select one file and press **V** or **Return**, or double-click the file. You can also choose **View → View File…**. The viewer reads the current working image, including unsaved changes. The viewer checks ordinary text first, then checks whether ignoring the high bit produces readable text. It opens the latter in Text mode with **Highbit ON**; binary data opens in Hex. Valid UTF-8 stays unchanged. Press **T** to switch between text and hex. Press **7** in Text mode to toggle high-bit display. With Highbit off, bytes that cannot be displayed as text appear as `\xNN` instead of blocking the preview. These display choices never change file or export bytes. Text can end at a Ctrl-Z marker in the final CP/M record even if that record contains leftover bytes. Hex shows the original bytes, including bytes after Ctrl-Z. You can select and copy the display. Press **Esc** to close the viewer. Previews are limited to 1 MiB.

The **Interpret as** selector defaults to **Auto**: supported archives open to their contents list, and Squeezed, Crunched and CrLZH (LZH-Crunch) files are decoded automatically. Choose **Original bytes** to bypass interpretation, or press **Q**, **Z** or **Y** in the viewer to force those three compression formats respectively. Interpretation changes reuse the same window. A failed attempt explains the error and displays the original bytes. Use **Original** or **Decompressed** to choose the stream when both are available.

Open an **LBR** or **ARK** to see its members and sizes. Use **Up** and **Down** to select a member, then press **V** or double-click to open it in a separate window. Press **Esc** to return to the archive and the selected member. Each window remains usable after closing its parent. Archives or decoded streams exceeding the 1 MiB preview limit fall back to a bounded raw preview. ARK methods 5–7 can be listed and viewed as stored bytes. Extended ARK headers are outside the supported variants. In a member’s viewer, choose **Export member…** to save the active Original or Decompressed byte stream. For a member that is itself an archive, open **View archive bytes…** first. Text display and Highbit settings do not change the exported bytes. To export several files from the current archive, select their rows, choose **Decompressed when available** or **Original bytes**, and click **Export selected…**. Existing destination names are skipped and reported. A nested archive is exported as one file.

Choose **File → Export…**, click the Export toolbar icon, or press **X** while either pane has focus. With the file list active, Export copies only the selected files. With the User areas sidebar active, Export copies the selected area into its numbered folder. Select **All** in the sidebar to export all populated areas into separate numbered folders. Use **Tab** or **Shift+Tab** to switch panes without changing the selections. **Escape** leaves this browse loop and focuses Image layout, or Image information when the layout control is unavailable; normal Tab navigation then reaches the surrounding controls. The keyboard context-menu command opens the file popup for the current selection.

In the batch export review, check each file you want converted to text. Conversion changes CRLF to LF and stops at the first Ctrl-Z marker. Unchecked files retain their stored bytes.

### WordStar documents

Classic CP/M WordStar documents are recognized from their stored text and formatting markers, rather than their filename alone. They open with **WordStar ON** and readable high-bit text. The reading view supports bold, double strike (shown bold), underline, italics, strikeout, superscript and subscript. Soft spaces become spaces, stored line breaks are retained, and form feeds appear as **[Page break]**. Recognized `.CW` command lines set character width and are hidden in WordStar mode. Recognized `.UL ON/OFF` lines are also hidden and control whether underline extends across spaces; inline underline controls still turn underlining on and off. Alternate (`01h`) and normal (`0Eh`) pitch controls select their respective widths; text height stays unchanged. Width is approximated on screen rather than calibrated to a physical printer. Other printer and page-layout commands remain visible; unsupported controls remain visible as escapes. The optional page renderer also recognizes later WordStar headers.

Use **−**, **+** and the percentage reset button to zoom the viewer from 50% to 250%. Zoom changes text size while retaining relative WordStar character widths and emphasis.

In previews with the optional page renderer, **WordStar ON** displays read-only pages inside the same viewer. Recognized classic and later WordStar documents open in this mode automatically. Page zoom and **Rendering details…** are available above the pages. Page text is displayed as images; switch to Text to select and copy raw readable text. WordStar can be attempted for any file, including from Hex. If rendering fails or is cancelled, the viewer explains the result and Text and Hex remain available.

**Page settings…** expands preview-only defaults. Choose Letter, Legal, A4, wide-carriage (14⅞ × 11 inches) or custom paper dimensions; adjust the page offset, left indent, right text boundary, top/bottom margins and header/footer gaps. All measurements are in inches. The wide preset supplies a 13.2-inch right boundary; document commands still take precedence. **Apply to preview** rerenders the document; **Restore WordStar defaults** resets and rerenders. These choices belong only to the open viewer and do not change the file. Zoom changes the displayed size, while paper and margin settings change the layout. Unapplied changes are labeled until you click Apply. A persistent horizontal scrollbar lets you pan across wide pages, and the viewer reports the effective first-page text width. Increasing paper width does not enlarge text constrained by explicit document margins.

WordStar defaults are a Letter page, 0.8-inch page offset, zero additional left indent, 6.5-inch right boundary, 0.5-inch top margin, 1⅓-inch bottom margin and ⅓-inch header/footer gaps. The default line height is 1/6 inch; explicit document commands override these defaults.

Press **W** or click **WordStar** to switch between the formatted reading view and ordinary Text. Highbit stays on when leaving WordStar mode; **7** then lets you inspect the unmasked text. **T** leaves pages for Text; subsequent presses switch between Text and original Hex bytes. Formatting affects the display and copied readable text, never the file or exported bytes.

## Edit and save an image

Import, rename, move, or delete files in the private working image. **Save** publishes changes to the active image. **Save As** publishes to a new destination. **Discard** restores the last saved contents. If Save reports an interrupted transaction, follow the recovery prompt before retrying.

## Create and format images

Use **New Image** to select a disk definition and initialize a filesystem. **Format Image** erases the working filesystem of an open image after confirmation. Reserved system data can be preserved or supplied separately. The changes reach the destination when you save.

## Command line

Use `/img=PATH` to open an image and `/f=FORMAT` to select the definition for subsequent startup images. Use `/diskdefs=PATH` to select the catalogue for the invocation.

For headless operation, use a utility selector such as `/cpmls -f ibm-3740 disk.raw`.


## Inspect sector and system-track bytes

Open **Workbench → Physical Disk Inspector**. The fitted map shows recorded tracks and scan positions; choose a head or click a cell to inspect that specific observation. Repeated sector IDs and track records remain separate. The inline read-only viewer shows hexadecimal bytes beside ASCII; selecting either highlights the matching byte in both. Nonprintable bytes appear as dots. Unavailable payloads are explicitly marked and never filled in. Recorded error flags remain visible alongside readable data.

The inline viewer reads the original source and verifies its fingerprint. For a newly created image it identifies working RAW bytes. **Source details** expands provenance and complete fingerprints. **Technical evidence** replaces the sector table with JSON for the current selection. Mapped image sessions also offer a separate working-byte viewer that can include unsaved changes. RAW images show logical slots.

**DMK images.** If Workbench cannot find a CP/M layout, choose **Inspect disk…** in the opening notice. For an open disk, use **Workbench → Physical Disk Inspector**. The map lists entries by their offset within each track. The column number is the entry's position in that list. Use the track selector to check an empty or incomplete track.

Select an entry to see its FM or MFM encoding, recorded sector ID and any warnings. A CRC mismatch means the recorded bytes failed a consistency check. A deleted data mark alone does not imply a CRC failure. **Technical evidence** shows the original pointer, source offsets and separate ID and data CRC results. When a sector uses doubled FM encoding, Workbench checks that both copies agree before displaying the decoded bytes. If copies disagree or a header prevents decoding, choose **Original bytes…** in the inspection-only dialog to examine the file directly.

**JV3 images.** If Workbench reports write protection or a damaged sector layout, choose **Inspect disk…** in the opening notice. This opens the original recording without creating an editable disk. Each row of the map groups sectors by cylinder and head. Columns follow the order of the used descriptors for that track in the file. JV3 does not record the physical spacing of sectors.

Select a cell to see the recorded density, sector ID and any warnings. Duplicate IDs remain separate. A partial sector shows only the bytes present and the count expected. **Technical evidence** includes file offsets, the flags byte and the decoded data mark. **Source details** shows header locations and how much space unused slots occupy. Choose **Original bytes…** from the inspection-only dialog to examine the file directly, even when a damaged header prevents a sector list.

For IMD and TD0 captures, compare **Track** (the physical cylinder/head) with **Recorded** (the address in the selected sector header). The latter appears when they differ. On a 40-cylinder disk, physical track 1/1 would record 41/1 under **COLUMBIA** numbering and 3/1 under **EVEN-ODD** numbering. The scan position still picks the same sector.

When the sector headers consistently follow one of these patterns, the inspector shows its name beside **Source details**. Expand the details to see the range on each side. **Investigate Unknown Format → Recorded tracks** also shows the addresses side by side. Numbering alone cannot establish the order in which CP/M reads the tracks. Incomplete or ambiguous observations can leave the pattern unnamed.

**FM → MFM · possible 22DISK SKIP** means track 0/0 uses FM and the remaining observed tracks use a consistent MFM layout. Open **Source details** to see the measured sizes. Track 0/0 is still available for inspection. A RAW file by itself cannot establish recording density.

**Go to directory** selects the first CP/M directory sector in the original capture. Beside the track selector, **Directory · 2/0 · ID 1** means cylinder 2, head 0, sector ID 1. The sector can appear anywhere in the scan order. **View byte** counts from zero in the decoded disk image after sector translation. Hover over the location to see the boot prefix size and how many additional bytes CP/M reserves.

The button appears for an open, read-only IMD or TD0 with a mixed boot layout when Workbench can trace the directory to one intact recording. A density change alone leaves the location unknown. You can still inspect individual sectors when the button is absent.

**Trace a file across tracks.** In the Filesystem Structure Inspector, select a file, choose one of its highlighted blocks and click **Inspect sectors…**. For a fully mapped mixed layout, the list above the physical map follows CP/M's reading order. Pick the next sector there even when it lies on another head or track. The map itself stays in the original scan order.

**Trace a sector back to CP/M.** Select a map cell. The line beside **Technical evidence** identifies boot bytes, reserved space, directory slots, directory padding, data or bytes outside the allocation area. Block numbers, directory slots and byte offsets start at zero. **Inspect block…** selects the block on the allocation map and highlights its file if exactly one file references it. An unallocated block can still contain old data.

The separate byte viewer uses the recorded sector size, including smaller boot sectors. If different track orders could give the same bytes, Workbench can sometimes locate the directory while withholding block links. The inspector explains the limitation. Reopen the image if the original capture has changed.

In **Investigate Unknown Format**, enter only the counts you know. If a definition counts track 0/0 in its reserved tracks, use the full logical track count and leave **Prefix bytes** at zero. If the logical volume starts after track 0/0, enter its measured size in **Prefix bytes**, count only the remaining tracks, and enter only the additional **Reserved sectors**. For example, a 2,304-byte FM track followed by one reserved track of ten 512-byte sectors puts the directory at byte 7,424 in the decoded view. Select a candidate to check the calculation. Different side orders can give the same filenames. Compare file contents before choosing.

Choose **Edit → View Reserved System Tracks…** to inspect the reserved region defined by the current disk definition. Use **Previous Page** and **Next Page** to browse the bytes. The viewer includes private edits and never writes to the image.

### TeleDisk images with recorded errors

Opening a TD0 that records sector errors displays **Read-only TeleDisk Inspection**.
The status line states how many sectors are affected and that no editable working
image was created. Choose a cylinder/head to see each recorded sector and its
findings, then select a row to view its available hex bytes. Recorded capture
errors and stored-payload checksum results are shown separately. Data without an
ID, repeated IDs, missing data and empty tracks remain visible; missing bytes
are never filled in. The archive stays unchanged. These uncertain bytes cannot
be edited, repaired or saved through this inspection window.

## Review a filesystem repair

Choose **Workbench → Filesystem Check…**, select the active tab or an external
image, and click **Run Check**. If the check finds problems, click **Review
Repair Plan…**. The plan identifies the directory slot and shows each proposed
byte change in hexadecimal and decimal. Offsets start at zero within a 32-byte
directory entry. EX is at +12 and S2 is at +14. The keep mask shows which bits
of the extent number will survive.

The source SHA-256 identifies the last opened or saved bytes. The working
revision identifies the checked session, including unsaved changes. The disk
definition has its own SHA-256. When comparing an open reference, check the
filename, user area and extent before drawing conclusions from a matching slot.

External checks, read-only views, incomplete lists and layouts without verified
directory mapping are for review only. **Apply to Working Image…** is available
only when every finding is an out-of-range extent byte with a known correction.
It clears those bits in a private copy after confirmation and reruns the check.
Choose **Save** to write the change or **Discard** to abandon unsaved changes.

## Recover a file from Compare Images

Open both images in separate tabs and choose **Workbench → Compare Images**. Run the comparison and select a file in **Files**. The details identify each copy by image and user area and show its size, attributes, and any available read result.

Use **View Left** or **View Right** to inspect the chosen copy in Text/Hex. Use **Export Left** or **Export Right** to save its stored bytes from the current working image, including any unsaved changes. Choose a new filename if the destination already exists.

## Visual allocation map

The **Filesystem Structure Inspector** keeps the allocation map above a file list on the left and a details pane on the right. Drag either divider to give the map or tables more room. **+**, **−** and **Fit whole disk** change the map scale; zoomed views scroll. Detail pagination does not limit whole-map coverage.

Click a filename to immediately highlight every valid block reference across all its extents and show its directory records beside the file list. User areas distinguish identical filenames; the filter narrows the visible filenames. The Records column reports the sum of recorded extent record counts rather than assuming an exact byte length. The unified file-record table includes extent metadata and **Referenced blocks**; the map and file list remain visible. **Show all directory slots** reveals unused and metadata slots as well as file entries. Full row fields remain available under **Technical evidence**.

Click a map block, or use arrow keys/Home/End and Enter, to update the selected-block summary without replacing the file records. **Inspect sectors…** sits beside that summary and is enabled where verified mapping is supported. **Technical evidence** retains exact directory-slot and pointer references and a link to each directory slot. Hover for block numbers, states and owners when numbers no longer fit in cells. The **Findings** page runs the existing checker against the same working-image revision and links findings back to their block or directory slot. Ctrl+Left/Right or Ctrl+Tab switches between Structure and Findings; ordinary arrows keep navigating within tables and the map. Inspection does not apply repairs.

Amber identifies directory blocks, green allocated blocks, dark unallocated blocks, gray unknown states, and purple conflicting file references. Bright outlined blocks belong to the selected file. The text descriptions and table supplement color. Unallocated does not mean blank, allocation does not establish file integrity, and reserved system tracks are outside allocation space. The map and file references are loaded completely from one working-image revision; failed or stale reads clear the map rather than publishing partial coverage.

## Move tabs between windows

Drag a tab along its tab bar to reorder it. Pull it away from the bar and release over the original window’s content or the desktop to open a new Workbench window. Drop it on another Workbench window’s tab bar to choose its position, or on that window’s content to append it. These transfers work between windows of the same running Workbench instance. **View → Move Tab to New Window** provides an alternative to dragging. Press **Esc** during a drag to cancel it.

The same image session moves, including unsaved edits, selected user area, file selection, read-only state and open utility dialogs. Moving the last tab closes the now-empty source window. Moving a tab does not save, discard or reopen its image; normal Save/Discard/Cancel and format-editor draft protection still apply when closing it.

## Convert TeleDisk images from the command line

Run `cpmwb /td02imd INPUT.TD0 [OUTPUT.IMD]`. The default output names are `INPUT.IMD` and `INPUT.TXT`. The TXT report is also printed to the terminal; redirecting it with `> INPUT.TXT` is supported. Use `--report NAME.TXT` to choose another report name, or `--report -` for terminal output only. Existing output files are never replaced. Keep both outputs on the same local filesystem.

This is Workbench’s independent LibDsk-based converter, not the original DOS utility; DOS switches are not supported. Conversion does not repair recorded errors or establish that the image contains a complete filesystem. Workbench checks sector contents, addresses, availability, deleted-data and recorded CRC-error states before publishing the IMD. TD0-only findings, including missing sector IDs, are retained in the TXT report rather than represented as IMD flags. Keep the original TD0. Run `cpmwb /td02imd --help` for options.

## Interpret complemented payloads

In the Disk Format Editor, enable **Use explicit physical layout**, enter or review the source layout, then select **Complement data bytes**. This is an explicit interpretation for existing IMD, JV3 and DMK captures. Test it against the image before saving the format. Workbench maps physical track/sector slots first, complements payload bytes, and lets cpmtools apply filesystem skew once. Headers, comments, recorded addresses and sector order remain source evidence.

Reads and file exports use the decoded filesystem bytes. Edits stay private until Save. Save and Save As retain the original container type and reverse payload complementation before writing, with a decoded-byte round-trip check. Discard restores the private saved state. Other output types and creation of a new complemented image are currently unavailable; export individual files for decoded content.

Save can publish an **image-name.cpmformat.json** interpretation record beside the image. Keep it with the image when transferring it to another Workbench installation. The saved format also survives application restarts. **Export interpretation…** produces the same versioned format information; **Import format…** accepts it. A plain FDF cannot encode complementation and is not substituted for this metadata. Older versions ignore version-3 stored records and cannot apply this interpretation. Legacy mapping-sidecar publication does not accept the complemented flag.

Physical inspection continues to show original recorded bytes, with a note explaining the filesystem interpretation. Changing to an ordinary format cannot silently remove a required complemented interpretation. Unsupported, stale or mismatched mappings fail without publishing output or replacing the active working state.

## Investigate an unknown format

Choose **Workbench → Investigate Unknown Format…** and select the original source. Start with **Look for a disk format**. Optional parameters are hidden under **I know some disk parameters**; enter only values you know. The results explain possible formats, how many files can be read, formats that did not work and recorded tracks where available. Select a result to see its meaning and next step; use **Show technical evidence** for the detailed record. Recorded capture geometry can constrain draft hypotheses, including an observed nonuniform prefix. Prefix bytes are an explicit offset before the logical tracks; they are retained, not discarded. File length alone does not establish RAW geometry. A readable directory and a clean consistency check narrow the possibilities without proving the historical format or file contents.

For a complete two-sided IMD or TD0 with reliable track addresses, select a result that offers **Compare side orders…**. Look under **Formats that did not work** as well as **Possible formats**. A definition can fail because more than one order passed its directory checks. RAW images and explicit mappings follow their existing workflows.

Besides uniform disks, Workbench can compare **SKIP** trials with one FM track at 0/0 followed by uniform MFM tracks. Check whether the definition counts the FM track in its reserved tracks or puts it before the logical volume. The comparison counts its measured length once. Each column shows the physical cylinder and head where that order looks for the directory. For example, after two tracks ALT reaches 1/0, while OUTOUT and OUTBACK reach 2/0. The exported report includes a checksum of the bytes before the directory for each order.

When Workbench recognizes **COLUMBIA** or **EVEN-ODD** headers, look at the top of **Formats that did not work** for definitions matching the physical track count, sector size and sectors per track. If you know the disk parameters, you can also supply them to test a hypothesis. Compare side orders reads the sectors at their physical positions and leaves the recorded cylinder labels intact. The result stays under review.

For **COLUMBIA**, first run **Compare side orders…** with the bytes as captured. If the format notes mention `COMPLEMENT`, check **Try complemented bytes (invert every data bit)** and run the comparison again. Workbench inverts the sector data only in its private copies. The report keeps both results. Selecting another definition clears the checkbox.

ALT alternates sides at each cylinder. OUTOUT reads all of side 0 and then all of side 1, both in ascending order. OUTBACK reverses side 1. The comparison reads files from private copies in each order that passes the directory and allocation checks. It lists differences first. **Absent** means the file was missing from a fully read directory. A dash means there was no complete file set to compare for that order.

To test a side order, select a file marked **Bytes differ**, preferably one that extends onto side 1. Choose **Check against known copy…** and pick an independent binary copy of that file. The filename can differ. Workbench compares the length and SHA-256 of the exact bytes, including any padding. Text conversion or trimming can cause a difference. Select any displayed hash to copy its full value.

For a SKIP comparison you can also select **Boot region**. Use a binary copy of all decoded bytes before the directory, including the FM track, in ascending sector ID order within each track. Workbench can check these bytes even when the directory is unreadable.

Each order shows whether the bytes match, differ, are absent or are unavailable. Several orders can match if the file fits on side 0. Even a single match applies only to the selected bytes. Workbench leaves the layout unchanged.

Below the selected row's result, Workbench shows which orders match **all the copies checked in this comparison**. For example, if the boot region matches OUTOUT and OUTBACK but a file matches only OUTBACK, only OUTBACK matches both. An order with missing evidence stays unresolved unless another check rules it out.

If the references point to incompatible orders, check that the copies come from the same disk version. Supplying different bytes for the same file or boot region flags conflicting copies. The latest result for that row remains visible and the summary retains both checks. Export the report and start a new investigation to test a different set of copies. COLUMBIA comparisons keep captured and complemented bytes separate.

**Export investigation…** includes the checks, reference sizes and hashes. Reference paths and contents stay out of the report. Each order is limited to 128 files and 32 MiB of file data. Each comparison holds up to 16 distinct reference checks using files up to 128 MiB each. A report holds up to 16 comparisons. Trying both byte settings for one definition counts as two.

Select a candidate and choose **Review this format…** to check and refine its definition against the investigated source. **Create custom format…**, beside Review, opens a blank editor without requiring a candidate. The investigation results remain available while the editor is open.

The compact **Format Editor** places two-column cpmtools fields beside live generated diskdefs, followed by two-column LibDsk layout fields and their profile preview. The **Matching existing formats** section updates as settings change and distinguishes exact displayed settings, incomplete possibilities and similar definitions with differences. **Use this definition** explicitly replaces the draft with an editable copy; browsing alone never changes it. A settings match does not establish image readability.

Supported LibDsk presets are referenced by name. **Use explicit physical layout** enables cylinders, heads, starting sector ID, side order and recording mode; logical track groups are calculated from cylinders and heads. These explicit mappings are saved with the definition separately from diskdefs and verified before structured-image reads. They cannot be combined with a preset or a RAW prefix offset. Explicit profile checks currently support IMD, JV3 and DMK; other source containers are rejected for that check rather than guessed. Ordinary physical profiles use version 2 and complemented payloads use version 3. Imported allocation limits use version 4. Recorded head labels use version 5, which can also carry a limit or complementation. Older releases preserve and ignore unsupported versions. Imported per-track overrides are retained. RAW files do not record density or physical sector IDs.

Calculations update immediately. Incomplete or conflicting definitions cannot be saved; native validation remains authoritative. **Test against image** checks source layout, directory readability and applicable filesystem consistency. Changes invalidate the displayed image test. Advanced fields retain explicit skew tables, directory reservations, extent factors and mapping conversion. Mapping-sidecar publication is a separate confirmed operation. A valid definition can still describe a different image; checking compatibility is separate from internal validity.

 Nothing is saved merely by analyzing or reviewing. Export the investigation as JSON to share source hashes, known parameters, observations, definitions/mapping evidence, candidate failures, declared backend versions and the actual helper fingerprint. Successful and failed file exports from the same source session are recorded when the source fingerprint matches; exports from unrelated or unlinked derived views are not attributed to this report. Malformed captures can still produce a report of their decoder finding.

## Compare original physical captures

Choose **Workbench → Compare Physical Captures…** and select two recordings of the same physical disk. You can compare IMD, TD0, DMK and JV3, including two different formats. Use explicit `.dmk` and `.jv3` extensions for those recordings. Workbench cannot reliably distinguish them from other images named `.dsk`. To compare files on different disks, use **Compare Images…**.

The comparison uses the original recordings and excludes unsaved edits. Differences and uncertainty appear first. Switch to **All recorded evidence** to include matching observations. Select a row for an explanation or expand **Show technical evidence** for the full record. Workbench can confirm matching sector bytes even when one recording lacks information about a data mark, checksum or encoding.

**DMK and JV3.** DMK lists entries by track offset. JV3 lists descriptors in file order, which cannot establish physical sector order. Neither format supplies a recording rate. Check the encoding of individual records on a mixed track. A bad DMK sector ID checksum leaves the address uncertain, so Workbench keeps those observations separate. A bad data checksum still allows inspection of the recorded bytes.

The comparison window has four pages: **Differences and uncertainty**, **All recorded evidence**, **Recorded bytes** and **Physical disk information**. Select a page by name, use the footer arrows, or press **Ctrl+Left / Ctrl+Right** to cycle between pages. **Ctrl+Tab / Ctrl+Shift+Tab** are also available when the operating system reserves Ctrl-arrow. Bare arrows keep navigating tables and text. Evidence selection, independent observation choices, scrolling, fitting and source-inspector browsing stay in place when switching pages. The two evidence pages retain their own entry position and selection.

The Capture A and Capture B selectors sit above their corresponding result panes. Filenames are bold; full paths are shown in the file picker rather than the comparison panes. Select a difference and choose **Recorded bytes** to see both samples together, with differing bytes highlighted and vertical scrolling linked. Turn off **Link scrolling** to scroll the captures independently. **Fit bytes to pane** scales both panes together as their available space changes; turn it off for the standard font size. Large records retain scrollbars at a readable minimum size. Where several observations exist, select each one independently. Workbench leaves duplicate IDs unpaired. A partial payload shows only the bytes present. Workbench leaves missing bytes blank and highlights differences only between complete payloads.

Choose **Physical disk information** to browse both full original-source inventories inside the comparison window. Source metadata is collapsed under **Source details** to leave room for sectors. The page gives both inventories the full available inspection area. A unique matching track is selected, matching sector observations are highlighted and scrolled into view, and either side can be browsed independently. Missing tracks or repeated addresses are explained instead of guessed. **Open separate byte viewer…** displays the selected observation below that side’s inventory. The working image stays unchanged. Changed sources or a new comparison invalidate old requests.

For compressed TD0 captures, the current inventory cannot establish original track boundaries or recording metadata, so those track groups remain ambiguous instead of claiming sector equality. Export JSON or TXT evidence for examination outside Workbench. Reports cannot replace either compared source. Equal observed bytes do not establish reliable contents, filesystem equality, or a successful repair.

## Mixed boot-track browsing

Qualified read-only IMD views handle complete reserved boot tracks with equal byte capacity, or a nonuniform physical prefix whose complete byte length exactly matches an explicit definition offset. The data geometry, sector IDs and recorded addresses must be verified. All source bytes are retained without padding or omission. The Teletek Systemaster definition covers a 3,328-byte single-density first track followed by 76 double-density tracks. Other unequal capacities, partial reserved-track boundaries and uncertain sectors remain unsupported. The complete original capture remains preserved and inspectable; this does not enable reverse mapping or in-place editing of those captures.

### Side-order detection and changing formats

For complete uniform two-sided IMD captures and strictly validated TD0 inventories, Workbench tests alternating sides and all of side 0 followed by all of side 1. It uses recorded sector IDs in ascending logical order, retains physical scan interleave, and leaves filesystem skew to cpmtools. Automatic selection requires exactly one order with a populated directory and clean structural checks. An empty directory is weak evidence; multiple passing orders remain ambiguous and require an explicit profile. This identifies a usable interpretation, not historical integrity. Explicit mapping files and saved profiles take precedence. Mixed, sparse, damaged or inconsistent-address captures keep their existing inspection/profile paths. RAW files do not retain track/head addresses, so RAW reordering requires a separate geometry hypothesis.

If Workbench reports **Side-order checks were incomplete**, retry the scan. A timeout reading one directory or checking its consistency leaves that order unresolved, even if another order passed. If you already know the layout, you can supply an explicit mapping profile.

Changing the format of an open image checks its private working bytes, including unsaved edits, before committing. An incompatible choice opens a warning dialog and leaves the old filename, format, directory and unsaved changes in place. Cancelling the chooser also leaves them in place. A compatible reinterpretation does not discard edits. A definition requiring a different physical mapping must be reviewed separately against the original capture.

## RAW layout hypotheses

RAW files do not record cylinders, heads or track order. If the ordinary format search fails, choose **Try RAW layouts…** in **Choose disk format**. State the cylinder count, two heads, sectors per track, bytes per sector and the order used to create this RAW. Starting values are examples, not detected geometry. The byte count must match exactly; no data is padded or discarded. Workbench tests alternating and side-major logical views under matching filesystem definitions, leaving sectors within tracks unchanged and applying filesystem skew once. A unique populated, structurally clean interpretation is required; ambiguity and empty directories do not qualify.

For the tested `bondw14.raw` conversion, the hypothesis is 40 cylinders, 2 heads, 18 sectors per track, 256 bytes per sector, source order **Alternating sides**. The chosen bw14 filesystem uses **All of side 0, then all of side 1**. Open it as a private interpreted RAW, then use Save As to publish a separate normalized image. The source cannot be overwritten. Geometry is a hypothesis, not recovered physical metadata.

Candidate rows with no files say **Weak match — empty directory**. Such a result does not identify the format or prove the disk is empty. Populated-directory candidates rank ahead of empty-directory guesses.

A diskdefs logical track need not equal one recorded physical track. For complete uniform two-head IMD/TD0 captures, Workbench also tests definitions that count both heads together as one logical track (twice the sectors per logical track). This does not change the recorded physical geometry or discard a head. A uniquely populated, structurally consistent interpretation remains required.

The qualified Maslin `eagle-pc` capture uses **eagle-pc-320**, a 320 KiB filesystem variant with one reserved logical track and side-major interpretation. The generic **ibmpc-514ds** definition reserves two tracks and is retained separately. IMD/TD0 detection tests their recorded track orders; for the supplied alternating RAW derivative choose 40 cylinders, 2 heads, 8 sectors per track and 512 bytes per sector in Try RAW layouts, then open eagle-pc-320. The selected interpretation is supported by full-file extraction, not a filename-based machine identification.


### 2.4 preview: qualified read-only filesystem views and near matches

Some captures contain different boot/data track layouts or additional captured tracks. Workbench can offer a read-only filesystem view when the bounded data region passes structural checks and every listed file can be read completely. The original capture remains unchanged, including its boot prefix and extra records. Export files normally; editing and image saving are unavailable for these views. Inspect the original capture to see all recorded tracks.

When known definitions do not provide a supported populated match, Workbench can test a bounded set of neighbouring definitions. Proposals explain the changed parameter, complete extraction results, ambiguity and work limits. Choose **Review Candidate…** to inspect and test the draft before saving a definition. No proposal is applied or saved automatically. Empty-directory matches remain weak evidence. RAW source-order trials still require an explicit geometry/source-order hypothesis.

Supported LibDsk observations and qualified layout notes are retained as comments in reviewed definitions. A RAW hypothesis is labelled explicitly; comments do not reorder image bytes or establish historical machine identity.


A bounded extra-track filesystem view may exclude at most two additional physical tracks. Excluding a substantial part of a capture is not accepted as a whole-image format match. Such cases need further investigation. If only empty-directory interpretations exist, the chooser explicitly reports **Format not identified**; an empty listing does not prove an empty disk.


When RAW bytes support multiple populated filesystem interpretations, the chooser reports **Format ambiguous**. Candidate order is not a machine identification. Several definitions may list the same filenames but interpret file bytes differently; use supplied format provenance, file/reference comparisons and explicit layout evidence before choosing. For the qualified momd3r23 capture, choose mordsdd (search by name); the first alphabetic candidate is not the correct content interpretation.

## Command Console (v2.5 development)

Choose **Workbench → Command Console…**. The upper pane retains commands and streaming output; the lower pane lists suggestions and help. At an empty prompt all bundled commands appear in up to four columns, adapting to the pane width. Long format identifiers and paths remain in a single column. Type to filter them, use **Up/Down** to select, and press **Right Arrow** at the end of the line to accept gray completion text. Within the line, Right Arrow moves the cursor normally. **Enter** runs the typed command; **Escape** dismisses suggestions without deleting it. The help search filters the lower suggestions by name or description.

For example, type `cpml`, press Right Arrow to accept `cpmls -f `, accept or choose a format, then accept or type the image pathname. Commands use their actual syntax: `cpmls -f ibm-3740 "disk image.raw"`. CP/M filenames use the utilities' user-area notation, such as `0:BINARY.BIN`. LibDsk geometry names are separate from CP/M diskdefs; `dskid --formats` lists runtime LibDsk formats.

Opening the console from an image supplies its format, saved source pathname and directory as defaults. Its catalogue snapshot includes saved/custom definitions and the active session definition. The header identifies the saved source and warns when private unsaved edits are not included. Console commands operate on those saved bytes, not the private working image. For mapped captures, a command still needs the appropriate native source format/container options.

**Copy transcript** copies retained commands and output to the clipboard. Select text in the scrollback and use the normal Copy shortcut for a passage. Scrollback retains the latest 20,000 lines. **Previous command** / **Next command**, or Cmd+Up/Down on macOS and Ctrl+Up/Down elsewhere, browse the last 200 commands. Choose the working directory with the field or **Choose…**.

Modifying utilities ask for confirmation. If the command targets the console’s active saved image, choose a **new filename** for a separate copy. The utility edits that copy; the original image, current tab and private unsaved edits stay unchanged. The transcript shows the actual redirected command and copy path. Afterward, **Open edited copy…** offers the result in a new Workbench tab. Existing filenames are never replaced when creating the copy. Other direct file writes remain outside Save/Discard, and ownership locks still protect other open images and aliases/hard links. **Cancel command** stops the command process tree; writes already performed remain. While a command runs, the field is labeled **Reply to command**; type a reply there and press Enter or **Send input**. Completing `fsck.cpm` suggests `-n` for a read-only check; remove `-n` explicitly when you want repairs on a separate copy. This is a line-oriented utility console, not a shell or full-screen terminal emulator: shell expansion, redirection and pipes are not interpreted, and full-screen terminal programs require a real terminal. Device writes are outside its regular-file ownership workflow.

## Zoom keyboard shortcuts

Where a view has zoom controls, use **Cmd+** / **Cmd−** / **Cmd0** on macOS, or **Ctrl+** / **Ctrl−** / **Ctrl0** on Windows and Linux. The unshifted **Cmd= / Ctrl=** also zooms in. **0** resets text and WordStar pages to 100%, or restores **Fit** for maps and sector bytes. In the Physical Disk Inspector, focus the upper map or lower bytes pane to zoom it independently. Hidden preview modes are not affected. The same shortcuts also control Command Console text.

## Reviewed batch recovery

In **Compare Images**, select several file rows (Shift or Cmd/Ctrl), then choose **Review recovery batch…**. Each row starts at **Skip**. Review its source image, user area, size, attributes, readability and content fingerprint, then explicitly select a source copy. Files found on only one side are verified before recovery.

Export to an existing folder using the configured filename translation; edit export names to resolve collisions. Defaults include the user area so repeated names remain distinct. Existing host files are never overwritten. Cancellation retains completed exports and reports each row's outcome.

Alternatively, select an editable compared image as the destination. Review each user-prefixed CP/M name and explicitly enable replacement where needed. Complete copies are prepared first, then imported together into the private working image. A failed import leaves its previous private state intact. **Save** publishes the result; **Discard** reverses the changes. Stored bytes remain unchanged, with supported F1–F4/Read-only/System/Archive attributes transferred. Other recorded attribute bits are shown but not transferred. Up to 256 selected files can be reviewed in one batch.

An image without a working filesystem can remain open for physical inspection. **Interpret using…** trials definitions without changing it; failed application retains the original. IMD, TD0, DMK and JV3 recordings retain their recorded-sector inspector. Other uninterpreted containers offer a paged original-byte view without inventing physical geometry. Recorded container capacity can exclude definitions from the default list; **All definitions** retains scoped trials and their explanations. RAW length alone never establishes physical sides.

### Physical inspector details

The sector table normally shows scan order, recorded sector ID, size in bytes, available density and status. Checking **Technical evidence** replaces that table with diagnostic JSON; the selected sector bytes remain visible. Uncheck it to restore the sector table.

The interpretation chooser initially selects a recognized candidate when one is available, while retaining other physically plausible definitions for investigation. Recognition does not establish historical machine identity. Some scoped mixed-track interpretations cannot produce a directory-only native preview; checked **Apply** can still succeed. The original capture remains unchanged.


## Expanded catalogue status (2.6 development)

The default catalogue is generated from Workbench's expanded master. Format
selection shows **image verified**, **provisional**, or **no recorded verification**
separately from the evidence for the currently opened image. Source notes identify
upstream cpmtools, 22DISK-derived research and Workbench additions. Upstream
inclusion and machine-name associations do not establish correctness.

**Synthetic RAW** and **Synthetic IMD** results describe separate tests on
complete generated images. A save result covers a private copy that Workbench edited,
saved and reopened. An **explicit ALT mapping** means the test supplied
the alternating order of the two sides. The image opened read-only without it.
An absent result means no test is listed here. Workbench still checks whether
the image you open can be edited safely.

If a RAW image ends early, Workbench checks the directory and allocated
sectors before filling unused space in the private copy. When an allocation
extends past the end, Workbench rejects that reading instead of guessing a
shorter boot area. On damaged IMDs, use the Physical Disk Inspector to see
which sectors are missing or flagged. When the layout and directory permit
read-only recovery, export intact files individually.

Verification belongs to the exact tested definition and recorded image/view.
Changed or user-overridden definitions do not inherit it. Existing saved
definitions take precedence when an expanded bundled identifier collides with
them; the picker explains that override. New saved definitions still require a
nonconflicting identifier.

Unsupported research entries are visible in All definitions and the Disk Format
Editor, with the significant unsupported directives reported. They cannot be
applied or tried automatically. Duplicate an entry and resolve its import
findings before saving a supported definition. Source notes remain in the
bundled definition comments; the editor's catalogue-status tooltip includes
source notes and exact verification references where recorded.

Catalogue status never replaces the current-image checks or write confirmation.
Loading an external catalogue continues to use that catalogue's definitions.


## Explicit OUTBACK layout (2.6 development)

In the Disk Format Editor, enable **Use explicit physical layout** and choose
**Side 0 ascending, side 1 descending (OUTBACK)**. This changes traversal, not
recorded cylinder/head addresses or sector interleave. Existing explicit
profiles retain their track order when reloaded.

OUTBACK structured output and **Export interpretation…** retain the mapping in
a versioned interpretation record. Keep the matching **image-name.cpmformat.json**
with the image, and use that interpretation on reopen. A plain FDF cannot carry
OUTBACK traversal; output requires its interpretation sidecar.

**Try RAW layouts…** also accepts an explicit OUTBACK source-order hypothesis.
RAW geometry and source order are assumptions rather than observed evidence.
Trials require an exact size match and refuse competing successful orders;
a readable directory alone does not settle them. Automatic structured-capture
OUTBACK identification and historical/cross-platform qualification remain work
in progress.

On a matching Xerox 16/8 TD0, the **XER7** reading choice uses OUTBACK and
counts 163 allocation blocks, including the directory. The physical tracks
have room for 175 complete blocks. Workbench leaves the extra space out of
the free-space total and keeps the original capture available for read-only
inspection.
