# Wide-page scrolling and layout explanation

A standalone horizontal scrollbar below the page area uses a non-transient Fusion style and explicit contrast, avoiding Cocoa scroll-area overlay hiding. It stays visible and is linked bidirectionally to the scroll area. The earlier internal-bar-only attempt was not visibly usable in maintainer macOS screenshots and is superseded. Paper and page-label minimum widths follow the zoomed image width so a narrow viewport retains a real scroll range; moving the bar reaches the right-hand content. The range becomes zero when the entire page fits.

The viewer reports the effective first-page text width and explains document-command precedence. A pending-changes message remains until Apply or Restore. These changes do not override GUIDE.MAN's explicit `.LM 1.40"` and `.RM 7.50"`; widening its paper leaves its 6.1-inch text area unchanged.

Seven focused macOS GUI results passed, with no failures or skips. The checks cover wide-page horizontal range/visibility/movement, pending/applied settings, effective-width notice, settings reset/rerender, cancellation and ordinary viewer behavior. Renderer interpretation is unchanged by this UI correction. See scrolling-macos-gui.txt.

Maintainer onscreen review on December 3, 2026 confirmed that the horizontal scrollbar works and zooming out shows the entire wide page in the native macOS preview. Document margins remain authoritative.
