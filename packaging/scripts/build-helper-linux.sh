#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Uses the qualified native cpmtools/libdsk build configured by prototype/build-linux.sh.
set -eu
BASE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ROOT=$(CDPATH= cd -- "$BASE/.." && pwd)
BUILD="$ROOT/prototype/build";PREFIX="$BUILD/deps"
if [ ! -f "$BUILD/libdsk-1.5.22/configure" ]; then
 tar xzf "$ROOT/vendor/libdsk-1.5.22.tar.gz" -C "$BUILD"
 cp "$BUILD/cpmtools-2.23/config.guess" "$BUILD/libdsk-1.5.22/config/config.guess"
 cp "$BUILD/cpmtools-2.23/config.sub" "$BUILD/libdsk-1.5.22/config/config.sub"
fi
sh "$BASE/scripts/apply-libdsk-td0-patch.sh" "$BUILD/libdsk-1.5.22"
if [ ! -f "$PREFIX/td0-1522-inventory-v4" ]; then
 (cd "$BUILD/libdsk-1.5.22" && CPPFLAGS="-include sys/sysmacros.h" ./configure --prefix="$PREFIX")
 make -C "$BUILD/libdsk-1.5.22/lib" -j2
 make -C "$BUILD/libdsk-1.5.22/include" install
 make -C "$BUILD/libdsk-1.5.22/lib" install
 touch "$PREFIX/td0-1522-inventory-v4"
fi
python3 "$BASE/scripts/apply-cpmtools-patches.py" "$BUILD/cpmtools-2.23"
(cd "$BUILD/cpmtools-2.23" && {
 if [ -f Makefile ]; then make distclean; fi
 ./configure --with-libdsk="$PREFIX" --with-diskdefs=diskdefs
 make cpmfs.o device_libdsk.o -j2
})
cc -DCPMIMAGE_READ_ONLY_NAMES '-DDISKDEFS="diskdefs"' -I "$BUILD/cpmtools-2.23" -I "$PREFIX/include" -c "$BUILD/cpmtools-2.23/cpmfs.c" -o "$BUILD/cpmtools-2.23/cpmfs-readonly.o"
cc -DCPMIMAGE_READ_ONLY -DCPMIMAGE_TELEDISK -I "$BUILD/cpmtools-2.23" -I "$PREFIX/include" \
 "$ROOT/experiments/process-comparison/helper.c" "$BUILD/cpmtools-2.23/cpmfs-readonly.o" "$BUILD/cpmtools-2.23/device_libdsk.o" \
 -L "$PREFIX/lib" -Wl,-rpath,"$PREFIX/lib" -ldsk -o "$BUILD/helper-readonly"
