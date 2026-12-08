# Technical references

These references inform investigation and independent validation; they do not override measured bytes or Workbench's engineering specification. A successful comparison tool is corroboration, not proof of filesystem identity.

## VDK-80 / TRS-80 Virtual Disk Kit

Miguel Dutra's TRS-80 Virtual Disk Kit 1.7, Linux port by Mike Gore. [Repository](https://github.com/magore/VDK-80-Linux), reviewed December 8, 2026 at commit `c71a720ddee000378dc5163285e5df427946c75f`.

- [VDI physical disk interface](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/vdi.h) and [OSI filesystem interface](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/osi.h).
- [CP/M discovery and validation](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/cpm.cpp). Several file operations are unimplemented; do not use as a CP/M extraction oracle.
- [DMK](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/dmk.cpp), [JV1](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/jv1.cpp) and [JV3](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/jv3.cpp) adapters.
- [NewDOS/80](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/nd.cpp), [TRSDOS I](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/td1.cpp), [III](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/td3.cpp), [4](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/td4.cpp), [RapiDOS](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/rd.cpp), [DoubleDOS](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/dd.cpp) and [MicroDOS/OS-80](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/md.cpp): candidate structural evidence for future identification, not authorization for foreign writes.
- [CLI and handler selection](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/v80.cpp); run any later experiments only on disposable copies because it opens source images read/write.
- [Accompanying historical documentation](https://github.com/magore/VDK-80-Linux/tree/c71a720ddee000378dc5163285e5df427946c75f/docs); versioned examples are historical, not current-port test results.
- [Copyright/license](https://github.com/magore/VDK-80-Linux/blob/c71a720ddee000378dc5163285e5df427946c75f/COPYRIGHT.md): GPLv3-or-later; retain attribution/notices for any later source incorporation. Workbench's audit incorporates no VDK source code.

[Workbench comparison, gaps and qualification recommendations](research/VDK80_GAP_ANALYSIS.md).

## Container format documentation

- Tim Mann, [Common File Formats for Emulated TRS-80 Floppy Disks](https://www.tim-mann.org/trs80/dskspec.html), revised July 4, 2008: JV1/JV3, including density-specific DAM meanings, free-sector sizes, protected headers and second descriptor block.
- [TRS-80 file structures, including DMK](https://www.trs-80.com/sub-tips-file-formats.htm): header, track and IDAM representation reference. Mann also links David Keil's [original DMK technical documentation mirror](https://www.classiccmp.org/cpmarchives/trs80/mirrors/www.discover-net.net/~dmkeil/trs80/trstech.htm); that mirror was inaccessible during this audit, so it is a follow-up reference rather than inspected evidence.

## Existing Workbench reference context

Keep VDK-80 alongside the pinned cpmtools/LibDsk sources and licenses in `packaging/dependencies.json`, `vendor` and `licenses`, rather than substituting for them. Larry Kraemer's [LibDsk/cpmtools tutorial](https://retrocmp.de/emulator/z80pack/howto_libdsk-cpmtools.pdf) and the existing ANADISK/historical archive evidence remain complementary investigation material. This audit did not requalify those references or change their conclusions.
