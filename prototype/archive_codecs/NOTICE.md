# Archive codec attribution

The in-memory ARC, LBR, Squeeze, Crunch and CrLZH routines in this directory derive
from [avwohl/80un](https://github.com/avwohl/80un), version 0.3.3, revision
`29f48645fbc60589f17895bc3db275232b6deb49`. The upstream pyproject identifies
avwohl as the author and specifies GPL-3.0-or-later, compatible with CP/M Image.
The upstream license text is included here.

CP/M Image removed the filesystem extraction and command-line utility routines,
bounded intermediate and decoded output, and tightened EOF, Huffman tree, and
checksum validation. The archive worker never uses a member name as a host path.

CrLZH was added from the same pinned revision for Y-marked LZH-Crunch files.
Workbench rejects truncated input instead of inventing zero bits and caps decoded
output at the preview limit. `fixtures/archive/crlzh-test.myc` is upstream's
`tests/samples/crlzh/TEST.MYC`; its decoded bytes are checked against the pinned
upstream decoder output. No host-file extraction routines are included.
