#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$1"
grep -q "^PACKAGE_VERSION='1.5.22'$" configure || { echo 'Expected LibDsk 1.5.22' >&2; exit 2; }
if ! test -f lib/wbtele.h; then
 patch -p1 < "$base/source/libdsk-1.5.22-workbench-inventory.patch"
fi
if ! grep -q 'filename, DSK_REPORTFUNC report' lib/drvntwdm.h; then
 patch -p1 < "$base/source/libdsk-1.5.22-windows-open-callback.patch"
fi

if ! grep -q 'cpmimage_imd_set_mode' lib/drvimd.c; then
 patch -p1 < "$base/source/libdsk-1.5.22-imd-explicit-mode.patch"
fi

if ! grep -q 'A TD0 terminator is the count byte' lib/wbtele.h; then
 patch -p1 < "$base/source/libdsk-1.5.22-td0-short-terminator.patch"
 # Upstream makefiles may not list the added inventory header dependency.
 touch lib/drvtele.c
fi

if ! grep -q 'Workbench: preserve single-NUL and double-NUL' lib/drvtele.c; then
 patch -p1 < "$base/source/libdsk-1.5.22-td0-comment-lines.patch"
 touch lib/drvtele.c
fi

if ! grep -q 'cpmimage_tele_apply_imd_modes' lib/wbtele.h; then
 patch -p1 < "$base/source/libdsk-1.5.22-td0-exact-imd-mode.patch"
 touch lib/drvtele.c
fi

if ! grep -q 'static int wb_legacy_eof' lib/wbtele.h; then
 patch -p1 < "$base/source/libdsk-1.5.22-td0-legacy-eof.patch"
 touch lib/drvtele.c
fi
