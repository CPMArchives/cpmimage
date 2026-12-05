# Upstream contribution candidates

Locally qualified Workbench additions to review for submission to their original projects. Preparing this record does not submit or publish anything.

| Candidate | Destination | Status | Evidence |
| --- | --- | --- | --- |
| [Lobo MAX-80 5.25-inch candidates](lobo-max80-5inch-candidates.diskdefs) | Potential cpmtools coverage | Investigation candidates only; not bundled or submitted | [lcpm22](../validation/v2.4-lcpm22/README.md), [lcpm30a](../validation/v2.4-lcpm30a/README.md); incomplete source coverage and LibDsk observations recorded |
| [nec-apc-turbodos](nec-apc-turbodos.md), [standalone entry](nec-apc-turbodos.diskdefs) | Original cpmtools, Michael Haardt | Qualified locally; not submitted | [116-file qualification](../validation/v2.4-nec-apc/README.md) |
| [td143ssdd8 correction](td143ssdd8.md), [standalone entry](td143ssdd8.diskdefs) | Original cpmtools, Michael Haardt | Qualified locally; not submitted | [98-file qualification](../validation/v2.4-td143/README.md) |
| [eagle-pc-320](eagle-pc-320.md), [standalone entry](eagle-pc-320.diskdefs) | Original cpmtools, Michael Haardt | Qualified locally; not submitted | [23-file qualification](../validation/v2.4-eagle/README.md) |

For cpmtools, the original upstream is [Michael Haardt's site](https://www.moria.de/~michael/cpmtools/). [lipro-cpm4l/cpmtools](https://github.com/lipro-cpm4l/cpmtools) explicitly describes itself as an unofficial fork. As checked December 4, 2026, Michael's [contact page](https://www.moria.de/~michael/) lists michael@moria.de and requests email contact. Submission to a fork would not by itself establish inclusion in the original distribution.

- [compupro-ssdd-256](compupro-ssdd-256.md): new entry, locally qualified; not submitted.
- [zen8](zen8.md): logical extent correction, locally qualified; not submitted.

- [alspa-acidos](alspa-acidos.diskdefs): mixed boot/data capture entry, locally
  qualified on 61kcpm3b; not submitted.
- [xerox820ii-ssdd](xerox820ii-ssdd.diskdefs): mixed boot/data capture entry,
  locally qualified on 5sys-ii; not submitted.
  Both retain the original boot prefix through a byte offset and include
  observed LibDsk layout information. These entries describe the qualified
  captures, not every disk for those machines. See
  [mixed-prefix verification](../validation/v2.4-recognition/README-mixed-prefix.txt).

- [sanyo-mbc1000](sanyo-mbc1000.diskdefs): recorded-DPB and 32-file qualification;
  not submitted.
- [televideo-802](televideo-802.diskdefs): shared by 802-cpm, tpc-1 and ts-803;
  recorded-DPB and 80-file qualification; not submitted.
  See [recorded-parameter verification](../validation/v2.4-recognition/README-recorded-parameters.txt).

Batch qualification adds eight local entries, not submitted upstream:

- [cdc-110](cdc-110.diskdefs)
- [impactech-pt20](impactech-pt20.diskdefs)
- [magic-cpm224](magic-cpm224.diskdefs)
- [multitech-mic540](multitech-mic540.diskdefs)
- [ncr-dmv-cpm80](ncr-dmv-cpm80.diskdefs)
- [sanyo-mbc1200](sanyo-mbc1200.diskdefs)
- [wavemate-bullet-ssdd](wavemate-bullet-ssdd.diskdefs)
- [zorba-dsdd](zorba-dsdd.diskdefs)

See [the 176-disk checkpoint](../validation/v2.4-recognition/batch-176/README.txt) for file, boot-byte and source-preservation evidence.
