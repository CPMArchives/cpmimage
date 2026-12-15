# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply our recorded bridge fix to the pinned cpmtools2.23 build tree."""
import subprocess,sys
from pathlib import Path
source=Path(sys.argv[1]).resolve();patch=Path(__file__).resolve().parents[1]/'source/cpmtools-2.23-odd-tracks-libdsk.patch'
if 'if (tracks <= 43 || (tracks % 2) != 0)' not in (source/'device_libdsk.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch)],cwd=source,check=True)

else:
 # Upgrade the comment on already-patched local build trees; no semantic change.
 target=source/'device_libdsk.c';text=target.read_text()
 text=text.replace('/* Preserve every logical track when probing cannot identify the layout.', '/* CPMImage local modification, 2026-11-10: preserve every logical track.')
 if text!=target.read_text():target.write_text(text)

# Only dedicated read-only cpmfs objects define this opt-in name policy.
if 'CPMIMAGE_READ_ONLY_NAMES' not in (source/'cpmdir.h').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-readonly-names.patch')],cwd=source,check=True)

if 'Stored square brackets are literal names' not in (source/'cpmdir.h').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-readonly-literal-brackets.patch')],cwd=source,check=True)

if 'cpmImageReadDefinition' not in (source/'cpmfs.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-diskdefs.patch')],cwd=source,check=True)

if 'Cannot write RAW sector' not in (source/'device_libdsk.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-writable-raw.patch')],cwd=source,check=True)

if 'CPMIMAGE_FORMAT_HELPER' not in (source/'mkfs.cpm.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-mkfs-addressing.patch')],cwd=source,check=True)

if 'after preparing the directory' not in (source/'cpmfs.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-mkfs-helper-geometry.patch')],cwd=source,check=True)

if 'cpmImageReadDirectory' not in (source/'cpmfs.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-diagnostic-directory.patch')],cwd=source,check=True)

# RCP/M reproduction d0e08be: directory bytes must not choose RAW sidedness.
if 'Raw images have linear track order.' not in (source/'device_libdsk.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-raw-linear-order.patch')],cwd=source,check=True)

# Keep extension-only historical filenames visible without accepting blank names.
if 'CPMImage extension-only filename qualification' not in (source/'cpmfs.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-extension-only-names.patch')],cwd=source,check=True)

# Historical lowercase names use the same case-insensitive lookup as callers.
# The bridge rejects differently spelled case-fold collisions before lookup.
if 'Historical disks may store lowercase names' not in (source/'cpmfs.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-readonly-casefold.patch')],cwd=source,check=True)

# Preserve explicit 22DISK allocation limits independently of device geometry.
if 'workbench:blocks' not in (source/'cpmfs.c').read_text():
 subprocess.run(['patch','-p1','-i',str(patch.parent/'cpmtools-2.23-allocation-limit.patch')],cwd=source,check=True)
