# WordStar default page-offset correction

The pinned WordTsar initial state and full-layout reset both used a one-inch page offset. The prototype now uses WordStar's documented 0.8-inch (1152-twip) default on odd and even pages, preserving explicit `.PO` overrides and additive `.LM` settings. GUIDE.MAN requests `.LM 1.40"`, so its body starts 2.2 inches from the paper edge. Its deliberate binder margin and stored paragraph indentation remain intact.

Reference: WordStar 7 Reference, Page Layout, PDF pages 193–194: https://www.sfwriter.com/reference%20%28wordstar%207%29.pdf#page=194

The rebuilt macOS renderer passed all twelve unchanged-input historical samples and twenty-one checks. Added assertions verify the default body position, GUIDE.MAN's stored margin and actual body position, and a synthetic explicit offset on both odd and even pages. The GUIDE.MAN page 2 image was inspected. Results: offset-samples-and-checks.json. No historical document content is committed. Windows/Linux renderer qualification remains outstanding.
