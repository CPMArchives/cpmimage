# Separate-copy console editing and command columns

User-selected workflow: image-modifying commands targeting the console's active saved source create a separate copy at a new user-chosen filename, edit that copy, and offer Open edited copy in a new Workbench tab. The original, its session and private unsaved changes remain unchanged. New copies use no-clobber publication and retain destination ownership through execution. The displayed transcript identifies the redirected command. Read-only filesystem checks and host exports do not create image copies. Other open image targets remain protected.

The command list adapts to up to three columns; long argument/format/path lists retain one column. The running input is labeled Reply to command. Completing fsck.cpm suggests -n for checking without repairs; explicitly removing -n uses the copy workflow.

Mac ARM64: thirteen backend cases pass, covering a locked active source, edited copy contents, unchanged original bytes, refusal to replace an existing copy destination and no-copy read operations. Native Cocoa GUI cases pass for the save/copy/open workflow, command grid/completion, physical arrow flags and process-tree cancellation. An initial native dialog test used the assumed filename rather than the name actually accepted by the platform dialog; its corrected check verifies the selected path is in the scratch directory and the Open action points to the actual edited file.

Windows/Linux follow-up and packaged runtime checks are pending. Earlier baseline evidence remains separate; this is not final combined release qualification.
