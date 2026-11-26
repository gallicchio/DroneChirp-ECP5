# Telescope bands, HI 21 cm and spectrum rules near the GNSS notch

Date: 2026-11-23. Compiled from web sources; verify before quoting.

Purpose. The drone calibration transmitter notches the GNSS L1 band (1559-1610 MHz). The notch filter also costs pass band at 1400-1450 MHz and 1700-1750 MHz. This file collects verified facts for that trade: which telescopes observe which frequencies (with emphasis on HI 21 cm near 1420 MHz), and which bands from 10 MHz to 1950 MHz are regulated. Every row has a source URL. "Unverified" means the value could not be confirmed from a primary or near-primary source in this pass. This is engineering context, not legal advice.

HI redshift convention used throughout: z = 1420.405752 / f - 1, f = 1420.405752 / (1 + z), f in MHz. A band edge above 1420.41 MHz corresponds to z < 0 (Galactic HI at negative velocity, or no HI).

---

## Corrections to the draft

Ordered by how much they matter for the notch decision.

1. **US246 covers more than 1400-1427 MHz.** In the US, "No station shall be authorized to transmit" in 73-74.6 MHz, 608-614 MHz (except medical telemetry and white space devices), 1400-1427 MHz and **1660.5-1668.4 MHz** (plus bands above 2 GHz). The draft listed only 1400-1427 as the US equivalent of RR 5.340. Source: 47 CFR 2.106 footnote US246, https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-2/subpart-B/section-2.106
2. **Part 15 leaves only 1427-1435 MHz usable inside 1400-1450 MHz.** 15.205 restricts 1300-1427 and 1435-1626.5 MHz, so 42 of the 50 MHz at 1400-1450 are restricted. In 1700-1750 MHz only 1700-1710 and 1718.8-1722.2 MHz are restricted (13.4 of 50 MHz). The draft list of restricted bands was correct; this consequence was not stated. Source: https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/section-15.205
3. **MeerKAT "RFI-free usable ~900-1670 MHz" is wrong.** 900-1670 MHz is the specified L-band RF range (856-1712 MHz is the digitised range). The RFI-clean parts of L band, as defined in a MeerKAT RFI study, are **970-1080 MHz and 1300-1500 MHz, excluding GPS L3 at 1375.9-1385.9 MHz**. The paper says ICASA protects 970-1080 and 1300-1500 MHz for radio astronomy. Likewise UHF 544-1088 MHz is the digitised range; the RF spec is 580-1015 MHz. Sources: https://skaafrica.atlassian.net/wiki/spaces/ESDKB/pages/277315585/MeerKAT+specifications ; https://arxiv.org/abs/2211.08879
4. **Tianlai is moving into 1400-1430 MHz.** It observes 700-800 MHz today, but the dish hardware is built for 400-1430 MHz and there is a stated plan to retune to a low-z HI survey at about 1320-1420 MHz (one 2023 source says 1330-1430 MHz), z ≈ 0-0.07. Sources: https://arxiv.org/abs/2610.41940 ; https://arxiv.org/abs/2205.06086 ; https://arxiv.org/abs/2011.05946
5. **Part 5 program experimental licences cannot use restricted or passive bands.** 47 CFR 5.303(a): program licensees may not use passive-only bands, nor any band below 38.6 GHz listed in 15.205(a). Transmitting in 1400-1427 MHz needs a conventional experimental licence or STA, and 5.85(a)(2) requires an explicit justification for any passive-only band. Sources: https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5/subpart-E/section-5.303 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5/subpart-B/section-5.85
6. **The 15.209 EIRP figures are per measurement bandwidth and average.** Above 1000 MHz the limit is measured with an average detector and at least 1 MHz RBW, and there is also a peak limit 20 dB higher. So 500 µV/m at 3 m ≈ -41.2 dBm EIRP average (about per MHz), with a peak limit near -21.2 dBm. Also, a 15.209 device may not put its fundamental in 54-72, 76-88, 174-216 or 470-806 MHz, which removes large parts of the low and high bands. Sources: https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/section-15.209 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-A/section-15.35
7. **1718.8-1722.2 MHz is a secondary radio astronomy allocation (RR 5.385), not just a 5.149 band.** It is also a Part 15 restricted band and a US385 site list band. Source: 47 CFR 2.106 (5.385, US385).
8. **1330-1400 MHz has no radio astronomy allocation.** It is only listed in RR 5.149 ("administrations are urged ... to protect"). In the US, US385 allows unprotected observations at 1350-1400 MHz at listed observatories, and **US79 prohibits airborne and space-to-Earth operations in 1390-1400 MHz and 1427-1432 MHz.** Source: 47 CFR 2.106.
9. **1660-1670 MHz sub-allocations (as asked):** 1660-1660.5 MSS (Earth-to-space) + RAS; 1660.5-1668 RAS + space research (passive) primary, fixed and mobile secondary; 1668-1668.4 MSS (E-s) + RAS + SR (passive), fixed/mobile secondary; 1668.4-1670 meteorological aids + fixed + mobile + MSS (E-s) + RAS. US: 1660.5-1668.4 is passive only with US246; 1668.4-1670 radiosondes avoid use (US99). Source: NTIA Redbook Ch. 4 table, https://www.ntia.doc.gov/sites/default/files/2023-11/4_2021_edition_rev_2023.pdf
10. **322-328.6 MHz is RAS primary internationally but not allocated to RAS in the US table** (Federal fixed/mobile; US342 urges protection). **608-614 MHz is RAS primary only in Region 2** (and the African Broadcasting Area 606-614, China 606-614, India); secondary elsewhere in Regions 1 and 3 (RR 5.304-5.307). Source: NTIA Redbook Ch. 4; 47 CFR 2.106.
11. **GLONASS G1 occupies more than 1597.5-1606 MHz.** FDMA centres 1598.0625-1605.375 MHz (k = -7..+6). C/A (0.511 Mchip/s) main lobes span 1597.55-1605.89 MHz, but P code (5.11 Mchip/s) main lobes span 1592.95-1610.49 MHz, right up to the RNSS band edge and 0.1 MHz below the 1610.6 MHz RAS band. GLONASS L1OC CDMA is at 1600.995 MHz. Source: https://gssc.esa.int/navipedia/index.php/GLONASS_Signal_Plan (edges computed here).
12. **GPS L1 bandwidth.** IS-GPS-200 defines the signal within a 20.46 MHz band (Block IIA to IIF) or a 30.69 MHz band (GPS III/IIIF) centred on 1575.42 MHz, i.e. up to 1560.08-1590.77 MHz. "±12 MHz" is not the spec figure. BeiDou B1C bandwidth is 32.736 MHz (1559.05-1591.79 MHz). Sources: https://www.gps.gov/technical/icwg/IRN-IS-200M-001.pdf ; https://www.GPS.gov/technical/icwg/meetings/2021/PCN-IS-200L_RFC467_20210513.pdf ; https://gssc.esa.int/navipedia/index.php/BeiDou_Signal_Plan
13. **GPS L3 1381.05 MHz is confirmed and has a measured exclusion width.** MeerKAT excludes 1375.9-1385.9 MHz for it. Sources: https://arxiv.org/abs/2211.08879 ; https://spaceacademy.net.au/watch/nudet/nds.htm (secondary).
14. **SARAS 3:** 43.75-87.5 MHz is the observed band; the published result uses 55-85 MHz. Source: https://www.nature.com/articles/s41550-022-01610-5
15. **EDGES high band is 90-190 MHz** (not 90-200). Low band 50-100 MHz is correct. EDGES-3 band is not stated in its instrument paper abstract (unverified). Sources: https://arxiv.org/abs/1609.08705 ; https://arxiv.org/abs/1812.02660 ; https://arxiv.org/abs/2508.02577
16. **ALBATROS is 1.2-125 MHz** (Marion Island design). The Arctic stations target below ~30 MHz. It does not target the HI 21 cm signal. Sources: https://arxiv.org/abs/2008.12208 ; https://arxiv.org/abs/2407.00856
17. **OVRO-LWA is 13.4-86.9 MHz** (observatory page). Papers quote 13-87 or 13-86.5 MHz. Source: https://ovsa.njit.edu/ovro-lwa.html
18. **LEDA:** 30-88 MHz is the band; the radiometer paper says 30-85 MHz (16 < z < 34). Sources: https://arxiv.org/abs/1709.09313 ; https://arxiv.org/abs/1201.1700
19. **REACH:** 50-170 MHz is the design band; Phase I hexagonal dipole is 50-130 MHz; the KICC page says 50-200 MHz. Sources: https://arxiv.org/abs/2210.07409 ; https://arxiv.org/abs/2403.14618 ; https://www.kicc.cam.ac.uk/projects/reach
20. **HIRAX redshift is 0.775-2.55** (paper), not 0.8-2.5. Source: https://arxiv.org/abs/2109.13755
21. **uGMRT Band 5 is 1000-1460 MHz** (current spec), so it includes 1400-1460 MHz. Band 2 is listed as 120-250 MHz (125-250 MHz in the sensitivity table, notch near 175 MHz). Source: https://www.gmrt.ncra.tifr.res.in/doc/GMRT_specs.pdf
22. **GBT has more than L band in this range:** Ultrawideband Receiver 700-4000 MHz, PF1 290-395 and 680-920 MHz; PF2 910-1230 MHz is listed "not available". Source: https://science.nrao.edu/observing/call-for-proposals/2026b/gbt-proposal-guide
23. **Parkes also has a cryoPAF at 700-1200 / 1100-1950 MHz** (in use from 2025). Its top edge equals the drone's top edge. Source: https://www.atnf.csiro.au/projects/instrumentation/cryopaf/docs/CryoPAF_info_2023OCTS.pdf
24. **MWA:** 70-300 MHz (observatory page); 80-300 MHz in the 2009 design paper. **LOFAR:** 10-240 MHz overall (2013 A&A and 2011 overview abstracts); the LBA 10-90 / HBA 110-240 split (some sources 110-250) is from secondary search results only. Sources: https://www.mwatelescope.org/telescope ; https://arxiv.org/abs/0903.1828 ; https://arxiv.org/abs/1305.3550 ; https://arxiv.org/abs/1112.5094
25. **PCS is 1850-1915 / 1930-1995 MHz** today (the original allocation was 1850-1910 / 1930-1990). Source: https://docs.fcc.gov/public/attachments/FCC-23-22A1.pdf
26. **Iridium / Globalstar (US):** Globalstar 1610-1617.775 MHz exclusive; 1617.775-1618.725 MHz shared; Iridium 1618.725-1626.5 MHz exclusive. The draft's Iridium 1616-1626.5 MHz is the international figure (MeerKAT lists Iridium RFI at 1616-1626 MHz); not checked against an ITU filing. Source: https://docs.fcc.gov/public/attachments/FCC-08-248A1.pdf
27. **HI rest frequency.** 1420.405752 MHz is correct to the stated digits. A NIST-hosted measurement gives 1 420 405 751.7864 ± 0.0017 Hz. Source: https://tf.nist.gov/general/pdf/172.pdf

Draft values confirmed without change: MIST 25-105 MHz; PRIZM 30-200 MHz (70 and 100 MHz antennas); HERA 50-250 MHz (Phase I 100-200 MHz); CHIME 400-800 MHz; CHORD 300-1500 MHz; BINGO 980-1260 MHz; PUMA 200-1100 MHz; DSA-110 1280-1530 MHz; DSA-2000 0.7-2 GHz; ASKAP 700-1800 MHz; FAST 19-beam 1050-1450 MHz; GBT L band 1.15-1.73 GHz; Parkes UWL 704-4032 MHz; RR 5.340 1400-1427 MHz; DME/TACAN 962-1213 MHz; SSR 1030/1090 MHz; Inmarsat-type MSS 1525-1559 / 1626.5-1660.5 MHz; 15.209 limits.

---

## What this means for the 1400-1450 / 1700-1750 MHz trade

Facts only, no legal advice.

- **1400-1427 MHz.** RR 5.340: "All emissions are prohibited." US246: no station shall be authorized to transmit. It is also a Part 15 restricted band. Any emission there from the drone needs explicit authorization (US: an FCC conventional experimental licence or STA with a passive-band justification under 5.85(a)(2), or NTIA for federal users) and agreement with the observatory. A notch that also kills 1400-1427 MHz costs nothing under Part 15, because the drone may not radiate there intentionally anyway.
- **But 1400-1427 MHz is exactly where low-z HI lives.** 1400-1420.41 MHz is HI at z = 0 to 0.0146 (cz ≈ 0 to 4,370 km/s); 1420.41-1427 MHz is blueshifted (z < 0); only its first few MHz carry Galactic and nearby HI at negative velocity. FAST, GBT, Parkes, ASKAP (WALLABY), MeerKAT (MIGHTEE-HI, LADUMA), uGMRT Band 5, VLA L band, DSA-2000, CHORD (top edge 1500 MHz) and the planned Tianlai low-z survey all use it. If an observatory wants a beam or bandpass calibrator at the HI line, a calibrator that cannot emit at 1400-1427 MHz cannot serve that use, even with permission. Losing 1400-1450 MHz loses HI from z ≈ 0 to 0.015 plus all Galactic HI.
- **1427-1450 MHz.** Only 1427-1435 MHz is outside the Part 15 restricted list. In the US, footnote US79 prohibits airborne and space-to-Earth operations in 1427-1432 MHz (it is a footnote to the allocation; how it applies to Part 15 devices is not addressed here), and 1435-1525 MHz is aeronautical flight-test telemetry (US343). Region 1 identifies 1427-1452 MHz for IMT (RR 5.341A); Apertif reported 5G at 1452-1492 MHz. No HI lies above 1427 MHz for any plausible velocity.
- **1700-1750 MHz.** 1700-1710 MHz (meteorological satellite downlink; AWS-3 uplink starts 1695 MHz) and 1718.8-1722.2 MHz (OH 1720.53 MHz line, RAS secondary) are restricted. The rest, 1710-1718.8 and 1722.2-1750 MHz, is cellular uplink (AWS-1 1710-1755 MHz, DCS-1800 1710-1785 MHz) and is not restricted under Part 15. No HI science uses it. Telescopes that cover it: ASKAP (to 1800), MeerKAT L (digitised to 1712), GBT L (to 1730), Parkes UWL and cryoPAF, SKA-Mid Band 2 (to 1760), Apertif (to 1750), VLA L, DSA-2000.
- **Net.** Losing 1400-1450 MHz removes 8 MHz of Part 15-usable spectrum (1427-1435) and the whole HI-line calibration use case (which needs authorization anyway). Losing 1700-1750 MHz removes about 36.6 MHz of Part 15-usable spectrum and no protected science line except the 3.4 MHz OH band, which is restricted anyway.
- **RR 5.149 points straight at drones.** "Emissions from spaceborne or airborne stations can be particularly serious sources of interference to the radio astronomy service." RR 5.341 notes passive SETI research across 1400-1727 MHz.

---

## A. Instrument frequency coverage

"Coverage" is the published band. "HI z" is computed here from the band edges with the convention above.

| Instrument | Site | Coverage (MHz, as published) | Notes | HI 21 cm work | HI z (f range) | Source(s) |
|---|---|---|---|---|---|---|
| EDGES low band | MRO, Western Australia | 50-100 | Single blade dipole, total-power radiometer | Yes: global cosmic-dawn absorption | z 13.2-27.4 (50-100) | https://arxiv.org/abs/1812.02660 ; https://loco.lab.asu.edu/edges |
| EDGES high band | MRO, Western Australia | 90-190 | Not 90-200 | Yes: global EoR | z 6.5-14.8 (90-190) | https://arxiv.org/abs/1609.08705 ; https://arxiv.org/abs/1602.08065 |
| EDGES-3 | Deployed in Oregon, Devon Is., Adak Is.; now Western Australia | Unverified (memos analyse 50-190 and 60-102) | Electronics inside the antenna | Yes: global cosmic dawn | Unverified | https://arxiv.org/abs/2508.02577 ; https://www.haystack.mit.edu/wp-content/uploads/2025/05/edgesmemo_482.pdf |
| ALBATROS | Marion Island; Canadian high Arctic | 1.2-125 (Marion design); Arctic data 1-125, science focus below ~30 | Autonomous stations, baseband recording, ~20 km baselines | No: Galactic foreground maps below ~30 MHz | n/a (band would be z > 10.4) | https://arxiv.org/abs/2008.12208 ; https://arxiv.org/abs/2407.00856 ; https://arxiv.org/abs/2607.16923 |
| MIST | Remote sites: California, Nevada, Canadian High Arctic | 25-105 | Blade dipole, no ground plane, battery powered | Yes: global cosmic dawn / dark ages | z 12.5-55.8 (paper: 55.5 > z > 12.5) | https://arxiv.org/abs/2309.02996 |
| PRIZM | Marion Island | 30-200 combined | 70 MHz antenna optimised 50-90; 100 MHz antenna 70-130 | Yes: global cosmic dawn | z 6.1-46.3 (30-200) | https://arxiv.org/abs/1806.09531 |
| HERA | Karoo, South Africa | 50-250 (Phase II Vivaldi feed) | Phase I dipole feeds 100-200 | Yes: EoR / cosmic dawn power spectrum | z 4.7-27.4 (50-250) | https://arxiv.org/abs/2009.07939 ; https://arxiv.org/abs/2401.04304 |
| REACH | Karoo, South Africa | 50-170 (design) | Phase I hex dipole 50-130; KICC page says 50-200 | Yes: global cosmic dawn / EoR | z 7.4-27.4 (50-170); paper: 7.5-28 | https://arxiv.org/abs/2210.07409 ; https://arxiv.org/abs/2403.14618 ; https://www.kicc.cam.ac.uk/projects/reach |
| SARAS 3 | Lakes in southern India | 43.75-87.5 observed | Published analysis band 55-85 | Yes: global cosmic dawn (ruled out the EDGES profile) | z 15.2-31.5 (43.75-87.5); analysis z 15.7-24.8 | https://www.nature.com/articles/s41550-022-01610-5 ; https://arxiv.org/abs/2112.06778 |
| OVRO-LWA | Owens Valley, California | 13.4-86.9 | 352 dipoles; papers quote 13-87 | Global-signal work via LEDA; mainly transients, solar, sky maps | z 15.3-105 (13.4-86.9) | https://ovsa.njit.edu/ovro-lwa.html ; https://salab.caltech.edu/telescopes/ovro-lwa.html |
| LEDA | OVRO-LWA (and LWA1) | 30-88 | Radiometer paper: 30-85 (16 < z < 34) | Yes: global cosmic dawn | z 15.1-46.3 (30-88) | https://arxiv.org/abs/1709.09313 ; https://arxiv.org/abs/1201.1700 |
| LOFAR | Netherlands + European stations | 10-240 | LBA 10-90, HBA 110-240 (some sources 110-250), FM gap 90-110: split partly verified (secondary sources) | Yes: EoR power spectrum (HBA); cosmic dawn (LBA) | HBA z 4.9-11.9 (110-240); LBA z 14.8-141 | https://arxiv.org/abs/1305.3550 ; https://arxiv.org/abs/1112.5094 |
| MWA | MRO, Western Australia | 70-300 | 2009 design paper: 80-300; typical use limited by RFI | Yes: EoR power spectrum | z 3.7-19.3 (70-300) | https://www.mwatelescope.org/telescope ; https://arxiv.org/abs/0903.1828 |
| SKA-Low | MRO, Western Australia | 50-350 | Under construction | Yes: EoR / cosmic dawn | z 3.1-27.4 (50-350) | https://www.skao.int/en/science-users/118/ska-telescope-specifications |
| CHIME | DRAO, Penticton, BC | 400-800 | Four 100 m x 20 m cylinders | Yes: HI intensity mapping (BAO) | z 0.78-2.55 (paper: 0.8-2.5) | https://arxiv.org/abs/2201.07869 |
| CHORD | DRAO core (512 x 6 m); outriggers at HCRO and GBO | 300-1500 | Full array commissioning 2028 | Yes: intensity mapping and an HI galaxy catalogue | z 0-3.74 (300-1420.4); 1420.4-1500 is z < 0 | https://arxiv.org/abs/2607.09374 ; https://arxiv.org/abs/2603.03520 |
| HIRAX | SARAO Karoo site, South Africa | 400-800 | 6 m dishes; 256 then 1024 elements | Yes: HI intensity mapping; also HI absorbers | z 0.775-2.55 | https://arxiv.org/abs/2109.13755 |
| Tianlai dish array | Xinjiang, China | 700-800 now; feeds designed 400-1430 (earlier paper 600-1420) | Planned retune to ~1320-1420 (or 1330-1430) | Yes: intensity mapping; planned low-z HI survey | Now z 0.78-1.03; planned z 0-0.076 | https://arxiv.org/abs/2011.05946 ; https://arxiv.org/abs/1806.04698 ; https://arxiv.org/abs/2610.41940 ; https://arxiv.org/abs/2205.06086 |
| Tianlai cylinder array | Xinjiang, China | 700-800 | One FRB backend paper lists 685-810 | Yes: intensity mapping | z 0.78-1.03 | https://arxiv.org/abs/2007.11129 ; https://arxiv.org/abs/2406.15740 ; drone beam map: https://arxiv.org/abs/2508.01413 |
| BINGO | Aguiar, Paraíba, Brazil | 980-1260 | Fixed transit, 40 m primary | Yes: HI intensity mapping (BAO) | z 0.127-0.449 | https://arxiv.org/abs/2107.01633 |
| PUMA (proposed) | Not fixed | 200-1100 | 32,000 x 6 m dishes concept | Yes: intensity mapping | z 0.3-6 (paper); 0.29-6.1 computed | https://arxiv.org/abs/2002.05072 ; https://arxiv.org/abs/1907.12559 |
| DSA-110 | OVRO, California | 1280-1530 | FRB search and localisation | No HI program found | Band covers z 0-0.11 | https://gcn.nasa.gov/missions/dsa110 |
| DSA-2000 | Spring Valley, Nevada | 700-2000 | 2000 x 5 m dishes; under construction | Yes: HI and OH to 100 Mpc per the white paper body (seen via search snippet); intensity mapping at z ≈ 0.5 studied | z 0-1.03 | https://arxiv.org/abs/1907.07648 ; https://arxiv.org/abs/2311.00896 |
| MeerKAT UHF | Karoo, South Africa | RF 580-1015; digitised 544-1088 | Holography paper: 544-1087 | Yes: LADUMA, MeerKLASS (UHF 580-1000, z ≈ 0.4-1.45) | z 0.40-1.45 (RF); 0.31-1.61 (digitised) | https://skaafrica.atlassian.net/wiki/spaces/ESDKB/pages/277315585/MeerKAT+specifications ; https://ui.adsabs.harvard.edu/abs/2023AJ....165...78D/abstract |
| MeerKAT L band | Karoo, South Africa | RF 900-1670; digitised 856-1712 | RFI-clean: 970-1080 and 1300-1500 minus GPS L3 1375.9-1385.9 | Yes: MIGHTEE-HI, LADUMA, MeerKLASS (971-1023) | z 0-0.58 (RF) | https://skaafrica.atlassian.net/wiki/spaces/ESDKB/pages/277315585/MeerKAT+specifications ; https://arxiv.org/abs/2211.08879 |
| MeerKAT S band | Karoo, South Africa | 1750-3500 (five sub-bands; edges vary by source) | Now on the array; holography covers 1750-3499 | No (above HI) | n/a | https://ui.adsabs.harvard.edu/abs/2023AJ....165...78D/abstract ; https://arxiv.org/abs/2412.09314 |
| SKA-Mid Band 1 / Band 2 | Karoo, South Africa (includes the 64 MeerKAT dishes) | B1 350-1050; B2 950-1760 | B3 1650-3050 when funded | Yes: B1 intensity mapping; B2 HI galaxies | B1 z 0.35-3.06; B2 z 0-0.50 | https://www.skao.int/en/science-users/118/ska-telescope-specifications |
| ASKAP | MRO, Western Australia | 700-1800 | 36 x 12 m, PAF, 288 MHz processed bandwidth | Yes: WALLABY (1130-1430, z < 0.26) | z 0-1.03 | https://research.csiro.au/askap-guide/telescope-specifications ; https://arxiv.org/abs/2102.01870 ; https://arxiv.org/abs/2002.07311 |
| Apertif (WSRT) | Westerbork, Netherlands | 1130-1750 | 300 MHz instantaneous; current status not checked | Yes: imaging survey with HI | z 0-0.26 | https://arxiv.org/abs/2109.14234 |
| FAST 19-beam | Guizhou, China | 1050-1450 | Backend samples 1000-1500 | Yes: CRAFTS, FASHI (FASHI DR1 1305.5-1419.5) | z 0-0.35 | https://lssf.cas.cn/en/facilities/sa/fast/equipment/202505/t20250528_5070735.html ; https://arxiv.org/abs/2312.06097 |
| GBT | Green Bank, WV (inside NRQZ) | L 1150-1730; UWBR 700-4000; PF1 290-395 and 680-920 | PF2 910-1230 not available | Yes: Galactic and local HI (L); intensity mapping possible with PF1/UWBR | L z 0-0.235; PF1 680-920 z 0.54-1.09 | https://science.nrao.edu/observing/call-for-proposals/2026b/gbt-proposal-guide |
| Parkes (Murriyang) UWL | Parkes, NSW | 704-4032 | Tsys ~22 K over ~60% of band | Yes: HI and spectral lines | z 0-1.02 | https://arxiv.org/abs/1911.00656 |
| Parkes cryoPAF | Parkes, NSW | 700-1200 or 1100-1950 | In use from April 2025 semester | Yes: spectral-line work reported | z 0-1.03 | https://www.atnf.csiro.au/projects/instrumentation/cryopaf/docs/CryoPAF_info_2023OCTS.pdf ; https://arxiv.org/abs/2602.12677 |
| uGMRT | Near Pune, India | B2 120-250; B3 250-500; B4 550-850; B5 1000-1460 | B2 notch near 175; mobile RFI near 950 | Yes: HI at all bands (EoR at B2, IM/absorption at B3/B4, local HI at B5) | B5 z 0-0.42; B4 z 0.67-1.58; B3 z 1.84-4.68 | https://www.gmrt.ncra.tifr.res.in/doc/GMRT_specs.pdf |
| VLA | New Mexico | 4-band 54-86; P 200-500; L 1000-2000 | Older status summaries give P as 230-470 | Yes: HI emission and absorption (L) | L z 0-0.42 | https://science.nrao.edu/facilities/vla/docs/manuals/propvla/frequency-bands-and-samplers |

---

## B. HI 21 cm summary

HI rest frequency: 1420.405752 MHz (1 420 405 751.7864 ± 0.0017 Hz, hydrogen maser vs caesium, NIST-hosted paper). Source: https://tf.nist.gov/general/pdf/172.pdf

Key numbers for the notch (computed):

| Frequency (MHz) | HI meaning | cz (km/s) |
|---|---|---|
| 1427.0 | z = -0.0046; beyond Galactic HI velocities (Galactic HI lies within a few MHz of 1420.4) | -1,385 |
| 1420.41 | z = 0, Milky Way at rest | 0 |
| 1406.3 | z = 0.010 | ≈ 3,000 |
| 1400.0 | z = 0.0146 | ≈ 4,370 |
| 1399.4 | z = 0.015 | ≈ 4,500 |
| 1330.0 | z = 0.068 (bottom of the RR 5.149 redshifted-HI band) | ≈ 20,400 |

| Science class | Instruments | Band used (MHz) | z range | Needs 1400-1427 MHz? | Source(s) |
|---|---|---|---|---|---|
| Global cosmic-dawn / EoR signal | EDGES, MIST, PRIZM, REACH, SARAS 3, LEDA | 25-200 | ≈ 6-55 | No | Table A rows |
| EoR / cosmic-dawn power spectrum | HERA, MWA, LOFAR, SKA-Low, uGMRT B2 | 50-350 | ≈ 3-27 (LOFAR LBA higher) | No | Table A rows |
| Post-EoR intensity mapping | CHIME, HIRAX, Tianlai (now), BINGO, PUMA, MeerKLASS, SKA-Mid B1, DSA-2000 IM | 200-1260 | ≈ 0.13-6 | No | Table A rows ; https://arxiv.org/abs/2407.21626 ; https://arxiv.org/abs/2311.00896 |
| Low-z intensity mapping / HI galaxies reaching z = 0 | CHORD (to 1500 MHz), Tianlai planned low-z (1320-1420 or 1330-1430) | top edge at or above 1420 | 0 to ≈ 0.07 at the top | Yes | https://arxiv.org/abs/2603.03520 ; https://arxiv.org/abs/2610.41940 |
| Blind HI galaxy surveys | FAST CRAFTS/FASHI; ASKAP WALLABY (1130-1430, z < 0.26); MeerKAT MIGHTEE-HI (sub-bands 960-1150 and 1290-1520; z ≲ 0.58 full band); MeerKAT LADUMA (L: z < 0.58, + UHF: z < 1.4); Apertif | ≈ 900-1450 | 0 to ≈ 1.4 | Yes, for the z ≈ 0-0.015 slice | https://arxiv.org/abs/2312.06097 ; https://arxiv.org/abs/2002.07311 ; https://arxiv.org/abs/2409.17713 ; https://arxiv.org/abs/2011.09470 ; https://pos.sissa.it/277/004/pdf |
| Local / Galactic HI, HI absorption | GBT L, Parkes UWL and cryoPAF, VLA L, uGMRT B5, FAST, DSA-2000 (HI and OH to 100 Mpc) | 1400-1427 core | z ≲ 0.03 and Galactic | Yes; Galactic HI sits within a few MHz of 1420.4 | Table A rows ; https://arxiv.org/abs/1907.07648 |
| Historic HIPASS (Parkes) | Parkes multibeam | 1362.5-1426.5 | z ≲ 0.042 | Yes | Partly verified (search snippet of a WALLABY paper table): https://arxiv.org/abs/2002.07311 |
| No HI program | ALBATROS, DSA-110, MeerKAT S band | n/a | n/a | No | Table A rows |

Related lines in the same region (for calibrator use at L band): OH 18 cm lines at 1612.231 and 1720.530 MHz (satellite) and 1665.402 and 1667.359 MHz (main). These sit inside the RAS bands 1610.6-1613.8, 1660-1670 and 1718.8-1722.2 MHz. Source: https://arxiv.org/abs/2401.15397

---

## C. Regulatory bands, 10-1950 MHz

International allocations and footnotes are as reproduced in 47 CFR 2.106 (eCFR, current to 2026-11-18) and in the NTIA Redbook Chapter 4 (Jan 2021 ed., rev. 1/2023, based on RR edition 2020). The ITU RR 2024 edition was not checked directly.
- eCFR 2.106: https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-2/subpart-B/section-2.106
- NTIA Ch. 4: https://www.ntia.doc.gov/sites/default/files/2023-11/4_2021_edition_rev_2023.pdf

### C1. Passive / radio astronomy bands

| Band (MHz) | What | Rule / allocation | Source |
|---|---|---|---|
| 1400-1427 | HI line, EESS/SRS passive | RAS, EESS (passive), SRS (passive) primary worldwide. RR 5.340: "All emissions are prohibited in the following bands: 1400-1427 MHz, 2690-2700 MHz, ..." It is the only 5.340 band below 1950 MHz. US: US246 (no station shall be authorized to transmit), US74. Part 15 restricted. | eCFR 2.106 (5.340, US246, US74) ; NTIA Ch. 4 table |
| 1400-1727 | Passive SETI | RR 5.341: "passive research is being conducted by some countries in a programme for the search for intentional emissions of extraterrestrial origin" | eCFR 2.106 (5.341) |
| 1330-1400 | Redshifted HI | RR 5.149 only (no RAS allocation). Allocations: radiolocation, ARNS (1300-1350), fixed/mobile (1350-1400). US385: unprotected RAS observations 1350-1400 at listed sites. US79: airborne and space-to-Earth operations prohibited 1390-1400. | eCFR 2.106 (5.149, US385, US79) ; NTIA Ch. 4 table |
| 1610.6-1613.8 | OH 1612 MHz | RAS primary in all Regions, shared with MSS (Earth-to-space), ARNS, RDSS. RR 5.149; RR 5.372: no harmful interference from RDSS/MSS; epfd limits on MSS downlinks in 1613.8-1626.5. US342. | eCFR 2.106 (5.372) ; NTIA Ch. 4 table |
| 1660-1660.5 | OH main lines | MSS (Earth-to-space) + RAS primary. RR 5.149. US342. | NTIA Ch. 4 table |
| 1660.5-1668 | OH main lines | RAS + SRS (passive) primary; fixed, mobile (not aero) secondary. RR 5.149, 5.379A ("all practicable protection in the band 1660.5-1668.4 MHz"). US: 1660.5-1668.4 RAS + SRS (passive) only, US74, **US246**. | NTIA Ch. 4 table ; eCFR 2.106 (5.379A, US246) |
| 1668-1668.4 | OH main lines | MSS (E-s) + RAS + SRS (passive) primary; fixed, mobile secondary. US: part of 1660.5-1668.4 (US246). | NTIA Ch. 4 table |
| 1668.4-1670 | OH main lines | Met aids, fixed, mobile (not aero), MSS (E-s), RAS primary. US: radiosonde + RAS (US74); US99 radiosondes avoid it and notify NSF Spectrum Management. US342. | NTIA Ch. 4 table ; eCFR 2.106 (US99) |
| 1718.8-1722.2 | OH 1720 MHz | RR 5.385: RAS secondary "for spectral line observations"; RR 5.149. US385 (unprotected, listed sites). Inside 1710-1930 fixed/mobile (cellular). Part 15 restricted. | eCFR 2.106 (5.385, US385) |
| 608-614 | Continuum | RAS primary in Region 2 (US: RAS + medical telemetry, US74, US246 with medical-telemetry and white-space exceptions). Region 1 (except African Broadcasting Area) and Region 3: secondary (5.306). Primary in African Broadcasting Area (606-614, 5.304), China (606-614, 5.305), India (5.307). Part 15 restricted. | eCFR 2.106 (5.304-5.307, US246) ; NTIA Ch. 4 table |
| 406.1-410 | Continuum | RAS primary, all Regions (with fixed, mobile). US: RAS (US74) Federal and non-Federal. RR 5.149. Part 15 restricted 399.9-410. | NTIA Ch. 4 table |
| 322-328.6 | Deuterium line / continuum | RAS primary internationally (with fixed, mobile), RR 5.149. US table: no RAS allocation; US342 urges protection. Part 15 restricted 322-335.4. | NTIA Ch. 4 (322-328.6 row) ; eCFR 2.106 (US342) |
| 150.05-153 | Continuum | Region 1: RAS primary (with fixed, mobile). Australia and India: RAS primary (5.225). Not RAS in Region 2/US. RR 5.149. | NTIA Ch. 4 (150.05-153 row, 5.225) |
| 73-74.6 | Continuum | Region 2: RAS primary; US: RAS primary + US246 (no transmissions). RR 5.149 in Regions 1 and 3. Part 15 restricted. | NTIA Ch. 4 table ; eCFR 2.106 (US246) |
| 37.5-38.25 | Continuum | Fixed, mobile primary; RAS secondary internationally. US: 38-38.25 RAS primary (US81). RR 5.149. Part 15 restricted. | NTIA Ch. 4 (37.5-38.25 row, US81) |
| 25.55-25.67 | Continuum | RAS primary worldwide; US74, US342. Part 15 restricted 25.5-25.67. | NTIA Ch. 4 (25.55-25.67 row) |
| 13.36-13.41 | Continuum | Fixed + RAS primary internationally; US: RAS only, US342. Part 15 restricted. | NTIA Ch. 4 (13.36-13.41 row) |
| 606-614, 150-153, 322-328.6, 406.1-410 | Protection from MSS unwanted emissions | RR 5.208A: MSS space stations at 137-138, 387-390, 400.15-401 MHz must protect these RAS bands. | NTIA Ch. 4 (5.208A) |

### C2. GNSS (RNSS) bands

RNSS allocations (space-to-Earth): 1164-1215, 1215-1300 and 1559-1610 MHz (NTIA Ch. 4 table; RR 5.328A, 5.328B, 5.329). Occupied edges below are computed from carrier ± half the stated bandwidth or main lobe.

| Band (MHz) | What | Rule / allocation | Source |
|---|---|---|---|
| 1559-1610 | RNSS L1/E1/B1 band | ARNS + RNSS (space-to-Earth, space-to-space). US208 (sharing criteria for 1559-1626.5). Part 15 restricted (inside 1435-1626.5). | NTIA Ch. 4 table ; eCFR 2.106 |
| 1575.42 | GPS L1 (C/A, P(Y), M, L1C) | Signal defined in 20.46 MHz (Block IIA-IIF) or 30.69 MHz (GPS III/IIIF) about L1: 1565.19-1585.65 or 1560.08-1590.77 | https://gssc.esa.int/navipedia/index.php/GPS_Signal_Plan ; https://www.gps.gov/technical/icwg/IRN-IS-200M-001.pdf ; https://www.GPS.gov/technical/icwg/meetings/2021/PCN-IS-200L_RFC467_20210513.pdf |
| 1575.420 | Galileo E1 | Receiver reference bandwidth 24.552 MHz (1563.14-1587.70). E1 band 1559-1591 per ESA (search snippet only; ESA page fetch failed) | https://gssc.esa.int/navipedia/index.php/Galileo_Signal_Plan |
| 1561.098 / 1575.42 | BeiDou B1I / B1C | B1I 4.092 MHz (1559.05-1563.14); B1C 32.736 MHz (1559.05-1591.79) | https://gssc.esa.int/navipedia/index.php/BeiDou_Signal_Plan |
| 1598.0625-1605.375 | GLONASS G1 FDMA centres | f = 1602 + 0.5625k MHz, k = -7..+6. C/A 0.511 Mchip/s: 1597.55-1605.89; P 5.11 Mchip/s: 1592.95-1610.49 | https://gssc.esa.int/navipedia/index.php/GLONASS_Signal_Plan |
| 1600.995 | GLONASS L1OC (CDMA) | Nominal carrier | https://gssc.esa.int/navipedia/index.php/GLONASS_Signal_Plan |
| 1381.05 | GPS L3 (NDS, nuclear detonation detection payload) | Inside 1300-1427 Part 15 restricted band; MeerKAT excludes 1375.9-1385.9 | https://arxiv.org/abs/2211.08879 ; https://spaceacademy.net.au/watch/nudet/nds.htm (secondary) |
| 1215-1300 | RNSS (shared with radiolocation, EESS/SRS active) | RR 5.329: RNSS must not interfere with or claim protection from radionavigation under 5.331. Part 15 restricted 960-1240; 1240-1300 not restricted (amateur secondary in US) | NTIA Ch. 4 table ; eCFR 2.106 |
| 1227.60 | GPS L2 | 20.46 or 30.69 MHz band: 1217.37-1237.83 or 1212.26-1242.95 | Navipedia GPS ; IS-GPS-200 notices above |
| 1242.9375-1248.625 | GLONASS G2 FDMA centres | f = 1246 + 0.4375k, k = -7..+6. With P code main lobes: 1237.83-1253.74 | https://gssc.esa.int/navipedia/index.php/GLONASS_Signal_Plan |
| 1248.06 | GLONASS L2OC (CDMA) | Nominal carrier | Navipedia GLONASS |
| 1278.750 / 1268.52 | Galileo E6 / BeiDou B3I | E6 40.92 MHz (1258.29-1299.21); B3I 20.46 MHz (1258.29-1278.75) | Navipedia Galileo ; Navipedia BeiDou |
| 1164-1215 | RNSS L5/E5/B2 (shared with ARNS) | RR 5.328A: RNSS may not claim protection from ARNS in 960-1215. Part 15 restricted (960-1240) | eCFR 2.106 (5.328A) ; NTIA Ch. 4 table |
| 1176.45 | GPS L5, Galileo E5a, BeiDou B2a | E5a/B2a 20.46 MHz (1166.22-1186.68) | Navipedia GPS / Galileo / BeiDou |
| 1191.795 / 1207.14 | Galileo E5 (AltBOC) / E5b, BeiDou B2b | E5 51.15 MHz (1166.22-1217.37); E5b/B2b 20.46 MHz | Navipedia Galileo / BeiDou |
| 1202.025 | GLONASS L3OC (CDMA) | Nominal carrier | Navipedia GLONASS |

### C3. Aeronautical and radar bands

| Band (MHz) | What | Rule / allocation | Source |
|---|---|---|---|
| 960-1215 | Aeronautical radionavigation | RR 5.328: "reserved on a worldwide basis for the operation and development of airborne electronic aids to air navigation". Part 15 restricted 960-1240. | eCFR 2.106 (5.328) ; NTIA Ch. 4 table |
| 962-1213 | DME / TACAN | "DME systems operate between the bands 962-1213 MHz" | https://www.ntia.gov/files/ntia/publications/compendium/0960.00-1164.00_01DEC15.pdf |
| 1030 / 1090 | SSR (ATCRBS, Mode S), TCAS, IFF; 1090ES ADS-B | Interrogate 1030, reply 1090. -20 dB mask widths: 21.5 MHz (1030 interrogators), 14 MHz (1090) | NTIA compendium 960-1164 MHz (above) |
| 978 | UAT (ADS-B) | US400 | NTIA compendium 960-1164 MHz (above) |
| 1215-1400 | Radiolocation (L-band radars), EESS (active) 1215-1300 | Region 2: radiolocation primary through 1400; US: ARNS 1240-1350 | NTIA Ch. 4 table |
| 1300-1350 | ARNS (long-range ATC radars) | RR 5.337: ground-based radars and their transponders only | eCFR 2.106 (5.337) ; NTIA Ch. 4 table |
| 1435-1525 | US aeronautical flight-test telemetry | US343 | NTIA Ch. 4 (US343) |

### C4. Mobile-satellite bands around the GNSS band

| Band (MHz) | What | Rule / allocation | Source |
|---|---|---|---|
| 1518-1525, 1525-1559 | MSS downlink (Inmarsat-type L band) | MSS (space-to-Earth). Part 15 restricted (inside 1435-1626.5) | NTIA Ch. 4 table |
| 1610-1626.5 | "Big LEO" MSS uplink; also ARNS, RDSS | RR 5.364 (coordination, e.i.r.p. density limits), 5.366 (reserved for airborne aids), 5.372 (protect RAS 1610.6-1613.8). 1613.8-1626.5 also MSS downlink (secondary) | eCFR 2.106 ; NTIA Ch. 4 table |
| 1610-1617.775 / 1617.775-1618.725 / 1618.725-1626.5 | Globalstar exclusive / shared / Iridium exclusive (US) | FCC 08-248 | https://docs.fcc.gov/public/attachments/FCC-08-248A1.pdf |
| 1616-1626 | Iridium as seen at MeerKAT | RFI list (search snippet of SARAO wiki); not checked against ITU filings | https://arxiv.org/abs/2211.08879 (context) ; unverified edge 1616 |
| 1626.5-1660.5 | MSS uplink (Inmarsat-type) | MSS (Earth-to-space); 1645.5-1646.5 distress and safety only (5.375). Part 15: 1645.5-1646.5 restricted; 1626.5-1645.5 and 1646.5-1660 not restricted | NTIA Ch. 4 table ; eCFR 15.205 |

### C5. Cellular and other active bands overlapping 650-1950 MHz (summary)

| Band (MHz) | What | Source |
|---|---|---|
| 617-652 down / 663-698 up | US 600 MHz (guard 614-617, duplex gap 652-663) | https://www.fcc.gov/600-mhz-band |
| 698-806 | 700 MHz band (Region 2 allocation block; US commercial and public safety) | NTIA Ch. 4 table |
| 824-849 / 869-894 | US 800 MHz Cellular | https://www.fcc.gov/wireless/bureau-divisions/mobility-division/800-mhz-cellular-service |
| 880-915 / 925-960 | Europe 900 MHz (GSM/UMTS/LTE/NR) | https://docdb.cept.org/download/3739 (ECC/DEC/(06)13) |
| 1427-1518 | L-band IMT identification (Region 1: 1427-1452 and 1492-1518, RR 5.341A); Europe 1452-1492 downlink (Apertif saw 5G at 1452-1492) | eCFR 2.106 (5.341A) ; https://arxiv.org/abs/2109.14234 |
| 1695-1710, 1755-1780 up / 2155-2180 down | US AWS-3 | https://www.fcc.gov/wireless/bureau-divisions/broadband-division/advanced-wireless-services-aws |
| 1710-1755 up / 2110-2155 down | US AWS-1 | same as above |
| 1710-1785 / 1805-1880 | Europe 1800 MHz (DCS) | https://docdb.cept.org/download/3739 |
| 1850-1915 / 1930-1995 | US broadband PCS | https://docs.fcc.gov/public/attachments/FCC-23-22A1.pdf |

A drone over a telescope sees and is seen by all of these. MeerKAT reports GSM-900 downlink as the dominant UHF RFI and DME, GSM and GPS as known L-band RFI (https://arxiv.org/abs/2211.08879). Apertif reports Galileo E5/E6, GPS L2 and GLONASS make much of 1130-1300 MHz unusable, and 1300-1500 MHz "relatively RFI free" (https://arxiv.org/abs/2109.14234).

---

## D. US rules for a low-power test transmitter (summary, not legal advice)

**Part 15 restricted bands, 15.205(a), inside 10-1950 MHz.** "Only spurious emissions are permitted" in: 12.29-12.293, 12.51975-12.52025, 12.57675-12.57725, 13.36-13.41, 16.42-16.423, 16.69475-16.69525, 16.80425-16.80475, 25.5-25.67, 37.5-38.25, 73-74.6, 74.8-75.2, 108-121.94, 123-138, 149.9-150.05, 156.52475-156.52525, 156.7-156.9, 162.0125-167.17, 167.72-173.2, 240-285, 322-335.4, 399.9-410, 608-614, 960-1240, 1300-1427, 1435-1626.5, 1645.5-1646.5, 1660-1710, 1718.8-1722.2 MHz. The whole GNSS L1 band is inside 1435-1626.5 MHz, so the notch is consistent with Part 15. Subparts D and F (UWB) are exempt from 15.205 under 15.205(d)(6) but have their own limits (not reviewed here). Source: https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/section-15.205

**15.209 general limits and EIRP equivalents.** EIRP = E² d² / 30 (far field, isotropic). Below 1000 MHz: CISPR quasi-peak. Above 1000 MHz: average detector, min 1 MHz RBW, peak limit 20 dB above the average limit (15.35). Fundamentals under 15.209 may not be in 54-72, 76-88, 174-216 or 470-806 MHz (15.209(a) note). Sources: https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/section-15.209 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-A/section-15.35

| Frequency (MHz) | Limit | Distance | EIRP equivalent (computed) |
|---|---|---|---|
| 1.705-30 | 30 µV/m | 30 m | -45.7 dBm |
| 30-88 | 100 µV/m | 3 m | -55.2 dBm |
| 88-216 | 150 µV/m | 3 m | -51.7 dBm |
| 216-960 | 200 µV/m | 3 m | -49.2 dBm |
| above 960 | 500 µV/m (54 dBµV/m) | 3 m | -41.2 dBm average (in 1 MHz RBW above 1 GHz); peak -21.2 dBm |

**Part 15 usable spectrum per drone band (computed from 15.205 and the 15.209 TV-band exclusion).**

| Drone band (MHz) | Restricted (15.205) | Restricted + 15.209 TV exclusion | Non-restricted segments (MHz) |
|---|---|---|---|
| Low 10-250 | 52.9 MHz (22%) | 124.9 MHz (52%) | many small gaps; main ones 16.8-25.5, 25.67-37.5, 38.25-54, 88-108, 138-149.9, 216-240 |
| High 300-1500 | 501.5 MHz (42%) | 831.5 MHz (69%) | 300-322, 335.4-399.9, 410-470, 806-960, 1240-1300, 1427-1435 |
| L 650-1950 | 652.9 MHz (50%) | 808.9 MHz (62%) | 806-960, 1240-1300, 1427-1435, 1626.5-1645.5, 1646.5-1660, 1710-1718.8, 1722.2-1950 |
| Broad 10-1875 | 770.3 MHz (41%) | 1172.3 MHz (63%) | union of the above, up to 1875 |
| 1400-1450 window | 42 MHz (84%) | 42 MHz | 1427-1435 only |
| 1700-1750 window | 13.4 MHz (27%) | 13.4 MHz | 1710-1718.8, 1722.2-1750 |

**15.5.** Part 15 operation is on a no-harmful-interference basis, must accept interference, and must stop on FCC notice. https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-A/section-15.5

**Part 5 experimental licences (non-Federal).** Types (5.54): conventional (a specific project, a product development trial or a market trial), special temporary authorization (up to 6 months, 5.61), program (colleges, universities, research labs, RF manufacturers), medical testing, compliance testing, Spectrum Horizons (above 95 GHz). 5.85(a)(1): any allocated frequency if fully justified; 5.85(a)(2): passive-only bands (incl. radio astronomy) need explicit justification and acknowledgement that long-term use is not possible. 5.303(a): program licensees may not use passive-only bands or any 15.205(a) band below 38.6 GHz. 5.91: applicants for non-mobile, non-temporary stations in the NRQZ box must notify NRAO. Sources: https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5/subpart-B/section-5.54 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5/subpart-B/section-5.61 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5/subpart-B/section-5.85 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5/subpart-E/section-5.303 ; https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-5/subpart-B/section-5.91

**Federal users.** Federal stations are authorized by NTIA (Redbook), not the FCC. https://www.ntia.doc.gov/sites/default/files/2023-11/4_2021_edition_rev_2023.pdf

**Drone.** The aircraft itself falls under FAA 14 CFR Part 107 (small UAS); the radio rules above are separate. https://www.ecfr.gov/current/title-14/chapter-I/subchapter-F/part-107 (link only; content not reviewed in this pass).

**Quiet zones and observatory coordination.**

| Area | Rule | Source |
|---|---|---|
| National Radio Quiet Zone (Green Bank / Sugar Grove), box 37°30'-39°15' N, 78°30'-80°30' W, ≈ 13,000 sq mi | 47 CFR 1.924(a): notify NRAO for new or modified fixed stations; 20-day objection period. NRQZ office coordinates fixed licensed transmitters. | https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-1/subpart-F/section-1.924 ; https://greenbankobservatory.org/about/national-radio-quiet-zone/ |
| US radio astronomy sites (US385 list) | US385 lists observatories where 1350-1400 and 1718.8-1722.2 MHz observations are made; US99 asks that radiosonde use of 1668.4-1670 MHz be notified to NSF Electromagnetic Spectrum Management (esm@nsf.gov) | eCFR 2.106 (US385, US99) |
| South Africa (MeerKAT, SKA-Mid, HERA, HIRAX, REACH sites) | Astronomy Geographic Advantage Act 21 of 2007; Karoo Central Astronomy Advantage Areas; RFI regulations gazetted 15 Dec 2017 (Notice 1411), effective 5 Sep 2018; permits needed to transmit | https://www.gov.za/sites/default/files/gcis_document/201712/41321gon1411.pdf |
| Western Australia (ASKAP, MWA, SKA-Low, EDGES) | Radio quiet zone band plan: 70 MHz to 25.25 GHz, 70 km inner zone (RAS primary) within 150 km; 2011 plan remade in 2023 as the Australian Radio Quiet Zone Western Australia band plan | https://legislation.gov.au/F2011L01520/asmade/2011-07-22/text/original/epub/OEBPS/document_1/document_1.html ; https://legislation.gov.au/F2023L00286/asmade/2023-03-20/es/original/pdf |

---

## Unverified or partly verified items

- EDGES-3 frequency range (abstract silent; memos only).
- Galileo E1 band edges 1559-1591 MHz (ESA statement seen only in a search snippet).
- Iridium international band start at 1616 MHz (SARAO RFI wiki seen only in a search snippet).
- MeerKAT spec page values (580-1015 / 544-1088, 900-1670 / 856-1712, S0-S4) were taken from a search snippet of the SARAO page; the page did not render for direct fetch. The holography paper abstract (ADS) independently gives 544-1087, 856-1711, 1750-3499 MHz.
- HIPASS 1362.5-1426.5 MHz (search snippet of a WALLABY paper table).
- GPS L3 description relies on a secondary site plus the MeerKAT exclusion band.
- LOFAR LBA/HBA split edges (overall 10-240 MHz is verified).
- Instrument sites for HERA, REACH, Tianlai, FAST and uGMRT are standard knowledge; the cited sources were checked for frequencies, not for sites.
- Apertif current operating status not checked.
- FAA Part 107 content not reviewed.
- Drone-calibration precedent was checked only for Tianlai (https://arxiv.org/abs/2508.01413); LOFAR, MWA, HERA, CHIME and SKA-Low prototype drone work was not re-verified.
- Tianlai's planned low-z retune (correction 4): the abstract of https://arxiv.org/abs/2610.41940 (a review, 30 October 2026) does not mention Tianlai, so the claim rests on the review's body and on 2205.06086. Re-read those before quoting the 1320-1420 / 1330-1430 MHz figures (checked 2026-11-23).
