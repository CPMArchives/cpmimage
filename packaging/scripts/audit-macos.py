# SPDX-License-Identifier: GPL-3.0-or-later
import json,subprocess
from pathlib import Path
from notices import BASE
from macos_dependencies import audit_dependencies
app=BASE/'dist/CPMImage-macOS-arm64/CPMImageWorkbench.app'
rows=audit_dependencies(app)
subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
(BASE/'results/macos-binary-audit.json').write_text(json.dumps(rows,indent=2)+'\n')
print('Mach-O files audited',len(rows))
