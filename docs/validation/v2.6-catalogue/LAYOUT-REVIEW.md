# Which RAW matches can share a definition?

14 December 2026 · [Original duplicate audit](DUPLICATES.md) · [All 183 pair decisions](layout-pairs.csv) · [Sources and hashes](duplicate-audit.csv)

**Four pairs now share one layout each.** Two cover their entire groups and two are subsets. The master went from 660 to 656 definitions. The runtime went from 369 to 365. The remaining 75 repeated RAW groups contain 193 identifiers. The tables and pair ledger below use the original 77 groups so decisions can be traced to the source audit.

| Group decision | Count | Groups |
| --- | ---: | --- |
| Share the entire group | 2 | G67, G68 |
| Share one pair and keep the other members separate | 2 | G21, G75 |
| Keep separate with at least one documented physical or device difference | 45 | G01, G02, G04, G05, G07, G08, G11, G13, G15, G16, G18, G19, G23, G25, G27, G29, G30, G31, G32, G33, G34, G35, G40, G41, G45, G46, G47, G48, G50, G51, G52, G53, G57, G58, G61, G62, G63, G64, G65, G69, G70, G71, G73, G74, G76 |
| Keep separate on interleave evidence, sometimes with other concerns | 6 | G24, G36, G37, G38, G42, G72 |
| Preserve media variants without another physical split | 2 | G03, G06 |
| Share only the two CPMSIM presets | 1 | G55 |
| Keep separate for allocation differences or missing evidence | 19 | G09, G10, G12, G14, G17, G20, G22, G26, G28, G39, G43, G44, G49, G54, G56, G59, G60, G66, G77 |

G30 also contains a pair of media variants. Its third member requires a separate geometry, so it appears in the 45-group row.

## Consolidated aliases

| Group | Searchable alias | Keep as definition | Evidence |
| --- | --- | --- | --- |
| G68 | `zen9` | `ibm-3740` | 1.44 line 10703, ZEN9 already indexed under ibm-3740. The upstream Zenith Z-100 entry has identical directives. Both 22DISK editions already associate ZEN9 with the IBM layout, including the 26-ID sequence. The SIGMV006 check returned both names. |
| G67 | `22disk-trsc` | `morsddd` | 1.44 line 9617, TRSC SEE MOR1. MOR1 belongs to morsddd. Skew 3 and the explicit zero-based table 0,3,1,4,2 yield the same order. Keep the SCopy MORROW-1 allocation discrepancy open. |
| G21 | `22disk-cas2` | `22disk-fuj2` | 1.44 line 1665, CAS2 SEE FUJ2. Same 40 × 2 layout, IDs 1–16 and interleave 3. Preserve the conflicting SCopy CASIO proposal separately. |
| G75 | `22disk-zeng` | `22disk-osbb` | 1.44 line 10863, ZENG SEE OSBB. Both use IDs 1–5 on both sides. The Ampro pair uses 17–21. |

For G21 keep `22disk-neca` (80 × 1) and `22disk-roy1` (interleave defaults to 1) separate. For G75 keep `amp4`, `amp6` and `ampro800` separate. The two Ampro records disagree in their secondary exports and the third lacks a confirmed ID base.

### Compatibility and provenance

The master keeps each former block in its original position as comments under a
`# Workbench layout alias` marker. Its two SHA-256 values identify the exact
alias and target revisions, in that order. Removing the marker and hash line
and stripping the initial `#|` from each archived line restores the previous
master byte for byte. The [snapshot checks](../../../prototype/tests/catalogue_snapshot.py)
also reconstruct the earlier assembly for source comparisons.

The [builder](../../../tools/build_bundled_catalogue.py) checks both hashes,
the native geometry and the full sector permutation. It stores the four old
records separately in `diskdefs-provenance.json` under `layout_aliases`.
The 656 remaining definition blocks and their provenance records are unchanged.
`zen9` retains no recorded verification. The other three aliases retain
provisional status. No machine evidence or write permission transfers.

The picker searches old names and models. Automatic detection considers each
retained definition once. Saved selections and explicit Workbench requests
can still use an old identifier with its original definition hash. Sidecars
remain standalone. The Workbench console expands the compatibility records
for cpmtools. With the bare generated `fixtures/diskdefs` file outside
Workbench, use the retained identifiers. External catalogues supply their
own names.

### Checks on 14 December 2026

The local master and mirror have SHA-256
`d4eee6b29b11f4c876abba088b7c844d518142a914255f958c80a377d5548de6`.
A sync preview with the existing 186 associated disks produced identical bytes.
The macOS GUI tests covered identifier and model search, remembered choices,
favorites and interpretation previews. The broker tests checked original
hashes, stale choices, explicit identifiers, sidecars and external catalogues.
Using the console catalogue, bundled cpmtools formatted temporary RAW images
and copied a 12,288-byte file under one name and extracted it under the other.
All eight directions matched byte for byte. This checks RAW compatibility only.

## Separate media and presets that share RAW parameters

| Group | First choice | Second choice | Why preserve each variant |
| --- | --- | --- | --- |
| G03 | `22disk-mit2` | `22disk-sei1` | 1.44 line 5589, MIT2 SEE SEI1. 3.5-inch Mitsubishi and 5.25-inch Seiko. Preserve both media descriptions and the 96 tpi specification on SEI1. |
| G06 | `22disk-amsd` | `22disk-ams1` | 1.44 line 947, AMSD SEE AMS1. 3.5-inch and 5.25-inch PCW descriptions. Keep the SCopy JOYCE-2 disagreement open. |
| G30 | `amp5` | `amp3` | 1.44 line 604, AMP5 SEE AMP3. Larry labels AMP3 as 5.25-inch and AMP5 as 3.5-inch. The upstream amp3 comment also says 3.5-inch. Keep that discrepancy and the evidence specific to amp3. |
| G55 | `bettercpm-default` | `bettercpm-ccs-40ds` | BetterCP/M 1.2 distributes both CPMSIM presets. Their physical sector IDs remain unconfirmed. |

All eight names remain searchable and selectable. Each retains its own
definition, verification and source history. The picker shows the medium or
preset and identifies its partner in the diagnostics. AMP3 carries a disputed
medium label. Its verified image evidence stays with AMP3.

The [reviewed pairs](../../../fixtures/diskdefs-raw-pairs.json) record both
revision hashes and the source of each link. The builder checks the active
directives, native geometry and sector order. A changed revision requires
a fresh review. External catalogues and pairs affected by a local override
receive no link. In G03, `scp624` still needs an address map. In G30,
`22disk-cal1` uses 40 × 2 instead of 80 × 1. G55 supplies no evidence for
the physical `22disk-ccs1` definition.

Workbench explains that two choices share a RAW layout only when they are
the only populated, clean matches and both full, unmodified RAW evaluations
agree. Additional clean matches, incomplete images or alternate mappings
retain the ordinary ambiguity warning. Ranking and write permissions stay
unchanged.

### RAW checks on 14 December 2026

For each pair, bundled cpmtools wrote a 24,064-byte test file to a temporary
RAW image under each name. Both cpmtools and Workbench extracted identical
bytes under the partner name in all eight directions. With the full catalogue,
each complete test image also matched other definitions and retained the
ambiguity warning. In an isolated test
with the two CPMSIM presets, a complete 368,640-byte image produced the
shared-layout explanation. A 55,296-byte image with the same file retained
the ambiguity warning. These tests establish RAW compatibility only.

## How to read the review

The 77 groups cover 199 identifiers. Group numbers follow the first occurrence of each RAW hash in the source ledger. Every unordered pair appears once in the CSV. The two Acorn pairs outside the RAW comparison remain on hold as recorded in the [duplicate audit](DUPLICATES.md).

| Decision | Pairs | Meaning |
| --- | ---: | --- |
| Alias | 4 | Strong source linkage and matching settings. |
| Retain media variants | 3 | Linked, with separate media descriptions. |
| Physical difference | 90 | Different geometry, recording, IDs, traversal, skip conventions, media or devices. These pairs span 47 groups. |
| Interleave | 12 | The only physical distinction found was the interleave setting. Three of these pairs also disagree on allocation. |
| Allocation | 8 | Differences in capacity, directory reservations, extent mask or reserved sectors. No further physical difference established. |
| RAW presets | 1 | Two names for the same CPMSIM settings. |
| Hold | 65 | Missing evidence, conflicting descriptions or an uncorroborated match. |
| **Total** | **183** | **Each pair counted once.** |

53 groups contain at least one physical or interleave distinction, including G21 and G75. An unresolved pair remains separate pending evidence. A single physical difference rules out merging the whole group, even when two other members can share a definition.

### Evidence and limits

The [RAW comparison](scopy/raw-groups.csv) establishes agreement on the normalized filesystem parameters. The next comparison uses the [Kraemer sources](kraemer/README.md), [SCopy records](scopy/README.md), master comments and existing image observations. The source columns list attached records. Consult the [source ledger](duplicate-audit.csv) for upstream and collection references. A short source list can include inherited information from a SEE link.

For the seven 22DISK pairs above, the older 22DISK conversion and Larry's 1.45B records agree on normalized physical and allocation fields. The two members in each pair also have matching 1.45B cpmtools, LibDsk and FlashFloppy settings. The line numbers refer to the archived `diskdefs.22disk`. G68 uses the exact named ZEN9 record already attached to IBM 3740. The other six have explicit historical SEE links, following the [prior peer review](kraemer/PEERS.md). Shared export errors remain open, including doubled cylinder counts in the two-sided exports for G03, G06, G21 and G75. Agreement supports sharing parameters without qualifying a writer.

In the CSV, `side1` and `side2` are the first and second physical sides. Their recorded head numbers can differ from 0 and 1. SIDES means ALT, CYLINDERS means OUTBACK and EAGLE means OUTOUT. Ordered sector IDs and physical interleave are separate fields. Interleave 1 can be a source default. Confirm interleave with a track capture before treating it as measured. DSM is the highest allocation block, AL0 reserves directory blocks, EXM is the extent mask and reserved space is compared in sectors.

## All 77 groups

Each row names every member. Where two members can share parameters, only the indicated pair is eligible. Exact values for every comparison are in the [pair ledger](layout-pairs.csv).

| Group | Master identifiers | Decision and evidence |
| --- | --- | --- |
| G01 | `trsj`, `trsl`, `trsw` | Keep separate. trsj uses 40 × 2 OUTOUT. trsl and trsw use 80 × 1 on 5.25-inch and 3.5-inch media respectively. |
| G02 | `22disk-ccs3`, `22disk-ccs6` | Keep separate. side2.head 0 → 1 |
| G03 | `scp624`, `22disk-mit2`, `22disk-sei1` | Retain media variants `22disk-mit2` and `22disk-sei1`. scp624 lacks a complete recorded address map. |
| G04 | `22disk-fut1`, `22disk-kay4` | Keep separate. Differences include first side sector IDs, interleave, second head ID, second side sector IDs. |
| G05 | `amp2`, `22disk-bee1`, `22disk-vis1`, `bettercpm-ampro-little-board-ds` | Keep separate. Differences include cylinders, first side sector IDs, interleave, second head ID, second side sector IDs, side order, sides. The BetterCP/M preset lacks the full physical map. Check the first ID on each side. |
| G06 | `22disk-ams1`, `22disk-amsd` | Retain media variants. 3.5-inch and 5.25-inch PCW descriptions. Keep the SCopy JOYCE-2 disagreement open. |
| G07 | `22disk-peo1`, `22disk-peo2`, `22disk-tel6` | Keep separate. Differences include AL0, DSM, EXM, side order. |
| G08 | `mordsdd`, `22disk-arc1` | Keep separate. Differences include cylinders, second head ID, second side sector IDs, side order, sides. |
| G09 | `22disk-san1`, `sanyo-mbc1000` | Hold. Sanyo 40 × 2 ALT and IDs 1–16 look promising. Confirm interleave and keep the capture evidence scoped to MBC-1000. |
| G10 | `scopy-conitec`, `scopy-prof80-4` | Hold. Only SCopy supports the CONITEC and PROF80-4 match. |
| G11 | `22disk-ams0`, `22disk-ams4` | Keep separate. AMS0 and AMS4 have different media descriptions and no historical link. Check the PCW boot parameters and 175 versus 176 blocks. |
| G12 | `22disk-big6`, `22disk-ccs7`, `22disk-heu2` | Keep separate. Differences include DSM. CCS7 lacks primary 22DISK parameters. |
| G13 | `22disk-otf1`, `22disk-xer7` | Keep separate. order SIDES → CYLINDERS, side1.head 0 → 240, side2.head 1 → 242 |
| G14 | `trsomsssd`, `22disk-trs1` | Hold. Both name Omikron Model 1. Confirm the sector IDs and interleave for trsomsssd. |
| G15 | `scopy-siemens5`, `scopy-siemens6` | Keep separate. side2.head 1 → 2 |
| G16 | `microbee40`, `dreamdisk40`, `22disk-bee2`, `22disk-bee3` | Keep separate. Differences include cylinders, second head ID, second side sector IDs, side order, sides. The upstream presets need complete head, ID and interleave evidence. |
| G17 | `22disk-adv4`, `22disk-hol1` | Hold. ADV4 says DSDD and HOL1 says DSHD. Resolve 608 versus 609 allocation blocks. |
| G18 | `heassdd8`, `22disk-trs6` | Keep separate. heassdd8 specifies MFM LOW and TRS6 MFM HIGH. Keep mixed-density image exceptions local. |
| G19 | `22disk-qdp2`, `22disk-trs2` | Keep separate. AL0 192 → 128, DSM 242 → 243, EXM 0 → 1, encoding FM → MFM |
| G20 | `nsfd`, `mdsad350` | Hold. North Star RAW agreement alone leaves physical ordering unresolved. |
| G21 | `22disk-cas2`, `22disk-fuj2`, `22disk-neca`, `22disk-roy1` | Alias `22disk-cas2` to `22disk-fuj2` only. Differences include cylinders, interleave, second head ID, second side sector IDs, side order, sides. |
| G22 | `22disk-att1`, `22disk-oli4` | Hold. Confirm side-specific IDs against the combined RAW track and offset. No historical cross-reference. |
| G23 | `22disk-bio1`, `22disk-ele1`, `22disk-hou1`, `22disk-ibm2`, `22disk-tek1` | Keep separate. Differences include DSM, EXM, first head ID, interleave, second head ID, side order. |
| G24 | `22disk-sma1`, `22disk-trs3` | Keep separate. interleave 3 → 5 |
| G25 | `22disk-osb9`, `22disk-per1` | Keep separate. AL0 248 → 192, side2.head 1 → 0 |
| G26 | `trsg`, `22disk-trs9`, `bettercpm-mm-standard-system` | Hold. Check Montezuma sector maps and interleave. The later 22DISK code TRSG describes a different record. |
| G27 | `22disk-atr2`, `22disk-nec9`, `22disk-tim1` | Keep separate. Differences include second head ID, track skip. |
| G28 | `22disk-ims7`, `22disk-tela` | Keep separate. reserved 0 → 8 |
| G29 | `memotech-type4F`, `memotech-type18` | Keep separate. 8 MB Silicon Disc and SD card have different device identities. Share only the logical calculation. |
| G30 | `amp3`, `amp5`, `22disk-cal1` | Retain media variants `amp5` and `amp3`. Differences include cylinders, interleave, second head ID, second side sector IDs, side order, sides. |
| G31 | `trst`, `trsu` | Keep separate. trst uses 40 × 2 OUTOUT and trsu uses 80 × 1. |
| G32 | `22disk-gra1`, `22disk-ibx1`, `22disk-xer6` | Keep separate. Differences include DSM, interleave, side order, track skip. Confirm OUTBACK in both IBX1 and XER6 captures. No historical cross-reference. |
| G33 | `22disk-col2`, `22disk-col9` | Keep separate. side2.head 0 → 1 |
| G34 | `22disk-big3`, `22disk-big4`, `22disk-wav4` | Keep separate. Differences include first head ID. BIG3 and WAV4 have a historical link but conflicting density and rate descriptions. Reconcile the LibDsk and FlashFloppy values. |
| G35 | `scopy-conitec2`, `scopy-mc-flo3`, `scopy-prof80-3`, `scopy-scp-2` | Keep separate. Differences include cylinders, second head ID, second side sector IDs, side order, sides. SCopy alone supports CONITEC2, PROF80-3 and SCP-2 as one set. |
| G36 | `22disk-adv3`, `22disk-cas1` | Keep separate. DSM 300 → 303, interleave 2 → 1 |
| G37 | `ibm-8ss`, `ibm-8ds`, `22disk-ibm1`, `22disk-trsb`, `22disk-xera` | Keep separate. Differences include interleave. XERA names a double-sided 17 × 256 layout while its linked parameters describe a single-sided 8 × 512 layout. Both upstream IBM names specify 40 tracks. SS and DS labels alone cannot establish cylinder counts or recorded IDs. |
| G38 | `22disk-kay0`, `22disk-xer2` | Keep separate. DSM 82 → 83, interleave 5 → 1 |
| G39 | `22disk-fuj4`, `22disk-lex2` | Keep separate. DSM 160 → 159. FUJ4 uses ALT and LEX2 leaves order unspecified. |
| G40 | `22disk-sag1`, `22disk-xerf` | Keep separate. interleave 1 → 3, side1.head 0 → 240, side2.head 1 → 242 |
| G41 | `22disk-tra1`, `22disk-zor1` | Keep separate. Differences include cylinders, interleave, second head ID, second side sector IDs, side order, sides. |
| G42 | `22disk-atr1`, `22disk-wav1` | Keep separate. interleave 3 → 1 |
| G43 | `scp780`, `korvet`, `22disk-jet2` | Hold. The upstream korvet comment questions the link to scp780. Confirm the map against JET2. |
| G44 | `scopy-pms`, `scopy-siemens2` | Hold. Only SCopy supports the PMS and SIEMENS2 match. |
| G45 | `22disk-com3x`, `22disk-mic8`, `22disk-sup3` | Keep separate. Differences include DSM, side order. |
| G46 | `22disk-ims8`, `22disk-imsa` | Keep separate. IMS8 describes 5.25-inch DD and IMSA 8-inch SD. Both lack primary parameters. |
| G47 | `scopy-video5`, `scopy-video5a` | Keep separate. VIDEO5A specifies 48 tpi on a 96 tpi disk. Retain the SCopy distinction. |
| G48 | `22disk-itt2`, `22disk-itt3` | Keep separate. DSM 270 → 271, order CYLINDERS → EAGLE |
| G49 | `1715`, `osborne1`, `22disk-osb2` | Hold. Check the upstream 1715 and Osborne sector maps against OSB2. |
| G50 | `22disk-sup2`, `22disk-wre1` | Keep separate. SUP2 specifies 48 tpi and WRE1 specifies 96 tpi. |
| G51 | `dec_pro`, `trsp`, `trsq` | Keep separate. DEC observations support 80 × 1. trsp uses 40 × 2 ALT and trsq uses 80 × 1. DEC and trsq still need an ID comparison. |
| G52 | `memotech-type03`, `memotech-type52` | Keep separate. type03 maps a two-sided floppy into logical tracks. type52 describes a RAM disc. |
| G53 | `osborne4`, `22disk-osb7`, `22disk-osb8` | Keep separate. Differences include second side sector IDs. osborne4 lacks a complete physical map. Check the starting ID on the second side. |
| G54 | `22disk-comb`, `compupro-ssdd-256` | Hold. Preserve the SOL-20 image-specific 9,984-byte offset. Resolve the extent mask before merging. |
| G55 | `22disk-ccs1`, `bettercpm-ccs-40ds`, `bettercpm-default` | Share the two BetterCP/M RAW presets only. The two CPMSIM presets lack full physical metadata. CCS1 records head 0 on both sides. |
| G56 | `22disk-com8`, `22disk-haz2` | Hold. HAZ2 references COM8. Their titles say SSHD and SSDD despite matching MFM HIGH parameters. Resolve the density labels. |
| G57 | `HP25`, `22disk-hew2`, `22disk-hew3` | Keep separate. Differences include data rate, encoding. HP25 includes a 40 × 2 capture with a scoped view. Its logical 66 tracks cannot establish either single-sided HP layout. |
| G58 | `22disk-est1`, `22disk-new2`, `22disk-pro1` | Keep separate. Differences include DSM, second head ID, side order. |
| G59 | `scopy-robot-1`, `scopy-scp-6` | Hold. Only SCopy supports the ROBOT-1 and SCP-6 match. |
| G60 | `22disk-ama1`, `22disk-ims2`, `22disk-kc85` | Hold. AMA1 specifies 512 bytes in FlashFloppy and 1,024 elsewhere. Resolve 390 versus 391 allocation blocks. KC85 lacks original physical parameters. |
| G61 | `kpiv`, `22disk-kay2`, `22disk-kay3` | Keep separate. Differences include second head ID. The kpiv sample has head IDs 0/0 and sectors 0–9 then 10–19, consistent with KAY2. Check interleave and the exported cylinder counts. |
| G62 | `22disk-spe5`, `22disk-xer4`, `22disk-xer9`, `22disk-xere`, `22disk-xerg` | Keep separate. Differences include AL0, DSM, first head ID, interleave, second head ID, side order. |
| G63 | `22disk-col4`, `22disk-col6` | Keep separate. side2.head 0 → 1 |
| G64 | `22disk-com1x`, `22disk-lan1`, `22disk-tos2` | Keep separate. Differences include DSM, interleave, side order. |
| G65 | `22disk-bar1`, `22disk-san2`, `sanyo-mbc1200` | Keep separate. BAR1 describes 3.5-inch media and SAN2 5.25-inch media. No corroborating cross-reference. The MBC-1200 capture alone cannot establish equivalence with the Barudan or MBC-1250. |
| G66 | `korvet3`, `22disk-cmc1` | Hold. korvet3 lacks a complete comparison to the CMC1 address map. |
| G67 | `morsddd`, `22disk-trsc` | Alias `22disk-trsc` to `morsddd`. |
| G68 | `ibm-3740`, `zen9` | Alias `zen9` to `ibm-3740`. |
| G69 | `amp1`, `22disk-oem1`, `bettercpm-ampro-little-board` | Keep separate. Differences include first side sector IDs, interleave. Check the BetterCP/M preset for zero-based versus one-based IDs. |
| G70 | `22disk-spe1`, `22disk-xer3`, `22disk-xerb` | Keep separate. Differences include first head ID, interleave. |
| G71 | `22disk-adv2`, `22disk-mic5`, `22disk-mor6` | Keep separate. Differences include second head ID. MIC5 says 10 × 512 but links to MOR6 with 4 × 1,024. Resolve the extent mask and exported extent factor. |
| G72 | `22disk-hit1`, `22disk-nec2` | Keep separate. interleave 1 → 6 |
| G73 | `trsi`, `trsk`, `22disk-trsa` | Keep separate. trsi uses 40 × 2 OUTOUT, trsk uses 80 × 1 and TRSA uses 40 × 2 ALT. |
| G74 | `22disk-sie1`, `22disk-sie3` | Keep separate. SIE1 describes 5.25-inch media and SIE3 3.5-inch media. No corroborating cross-reference. |
| G75 | `amp4`, `amp6`, `ampro800`, `22disk-osbb`, `22disk-zeng` | Alias `22disk-zeng` to `22disk-osbb` only. Differences include first side sector IDs, second side sector IDs. AMP4 and AMP6 differ in media metadata and FlashFloppy ID base (1 versus 17). Check a track capture. ampro800 lacks the recorded ID map needed to choose between ID bases 1 and 17. |
| G76 | `22disk-tos1`, `22disk-tos4` | Keep separate. side2.head 1 → 0 |
| G77 | `22disk-nec5`, `wavemate-bullet-ssdd` | Hold. Confirm Wave Mate sector IDs and interleave against NEC5. |
