# Unified WordStar viewer — macOS preview

Preview: `/tmp/CPMWorkbenchV23WordStarUnifiedPreview2.app`, version `2.3.0-wordstar-unified`.

WordStar ON embeds pages in the original file viewer. Text and Hex remain available; Hex does not disable WordStar. Recognition includes later structured headers and classic marked-word tables. Manual rendering attempts remain available for arbitrary binary files. Failures and cancellation leave Text/Hex accessible. Failed previews can be retried by toggling WordStar.

Validation: seven GUI results passed (parser, integrated viewer, page display/zoom, cancellation and binary rejection, ordinary file viewer, setup/cleanup); five passed without the optional renderer. Ten private WordStar samples passed automatic opening and repeated Pages/Text/Hex switching. The packaged renderer passed twelve unchanged-input samples and all eighteen formatting checks. Historical sample documents are not redistributed here. Windows/Linux page-helper builds have not been qualified.
