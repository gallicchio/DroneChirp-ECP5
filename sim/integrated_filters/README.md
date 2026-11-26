# Integrated filters for the four throws, and getting them onto a JLCPCB board

2026-11-23. Jason asked: "Instead of having discrete RLC filters on a PCB stackup that causes as much uncertainty in cutoff
as component tolerances, are there integrated filters that would do a better job and be more reliable and less subject to
temperature and PCB manufacturing fluctuations?" Consignment is now allowed.

**Since then, Jason chose a new band plan.** It is this study's main subject:
- **A:** 10-350 MHz;
- **B:** 200-1100 MHz;
- **C:** 900-1875 MHz with the GNSS stop;
- **D:** 200-1875 MHz with the GNSS stop.

The HI line (1400-1430 MHz) lives in C and D, 130 MHz below the GNSS stop. Today's four rows (high, low, L band,
broadband) appear only as a comparison (section 5).

**Nothing here is measured.** The sources are:
- the vendors' S-parameters, each one typical unit;
- the digitised data-sheet curves of the notch parts (sim/notch_parts);
- filters_bank.py's part and path models.

[`chains.py`](chains.py) cascades the chains and writes [`results.json`](results.json) and the figures in
[docs/images/integrated_filters/](../../docs/images/integrated_filters/). [`band_plans.py`](band_plans.py) compares the
plans instrument by instrument. The GNSS notch parts are [sim/notch_parts/README.md](../notch_parts/README.md)'s.

## Bottom line

**Update, 2026-11-24 (CLAUDE_CODE_CHAT.md Prompts 20-21; docs/REVB.md).** The N016MD9S turned out to cost $170.48
each, and rev B no longer uses it:
- **Row C is C-6:** hp900, three B8666, LFCG-1800+.
- **Row D is D-5:** hp200, lpg4 (rev A's elliptic low-pass with four PCT GNSS arms, fitted over 16 boards at once
  for 1545-1625 MHz), LFCG-1800+.
- [`cheaper_chains.py`](cheaper_chains.py) has the intermediate options.

**Update, 2026-11-25 (Prompt 32).** CHORD is the first target, and it folds 1.7-2.9 GHz onto its 300-1500 MHz band.
- **Row D is D-6:** D-5 with an LFCV-1450+ ahead of the LFCG-1800+ (band `D1500` in chains.py).
- **Row C is C-7:** hp650 in place of hp900, so that one row still covers DSA-2000 (band `C650`).
- [`chord_row.py`](chord_row.py) and sim/patterns_instrument/README.md have the reasoning. The figures are
  docs/images/integrated_filters/chains_D1500.png and chains_C650.png.

The tables below are the study as first written.

**Every good chain is a hybrid.**
- A small LC section makes each sub-GHz edge. There the values are large: lands and pads hardly matter, and Mini-Circuits
  has no high-pass below about 440 MHz.
- An integrated Mini-Circuits LTCC low-pass (LFCG) takes everything above it. These are JLCPCB stock, genuine
  Mini-Circuits Extended parts at $2-5.
- In C and D, ceramic and SAW notch parts make the GNSS stop. They are consigned.
- No catalogue part makes a 1.2-1.3:1 edge with 40 dB, or the GNSS band's shoulders.

**The chosen plan, one chain per throw.** The span runs from balun pin 1 through both switches and the stub section,
at 65 C. "Worst" is the worst of 300 Monte Carlo boards: parts, notch tolerance and tempco, board, switches. The skirts are
the chain's own rejection 10 / 20 / 50 % beyond each outer edge, nominal (worst).

| Throw | Chain | Pass band (span, nominal; worst) | Masks: nominal; worst | Skirts below / above the band | Parts per channel |
|---|---|---|---|---|---|
| **A** 10-350 | **A-1**: LC high-pass + 7th-order elliptic low-pass + LFCG-360+ | -1.6 to -3.5 dB (at 350); -4.0. Mean loss 1.98 | 420 MHz-3.7 GHz **46.8; 43.0** (40); 0.5-1.7 MHz 70; 69 (30) | 1 / 2 / 22 (at 9 / 8 / 5 MHz); 13 (10) / 47 (41) / 49 (46) | 15 LC + 1 LTCC; nothing consigned |
| **B** 200-1100 | **B-1**: LC elliptic high-pass + LC elliptic low-pass + LFCG-1200+ | -2.5 to -4.2 (at 1100); -6.3. Mean 2.41 | below 150 MHz **46.6; 44.5** (40); 1300 MHz-3.7 GHz **40.6; 32.3** (40); 2.5-3.7 GHz 74; 58 (50); GNSS 46 with no notch part | 12 (10) / 47 (42) / 48 (47); 16 (12) / 48 (37) / 50 (43) | 17 LC + 1 LTCC; nothing consigned |
| **C** 900-1875 | **C-4**: LC elliptic high-pass + B8666 + N016MD9S + B8666 + LFCG-1800+ | 900-1450: -4.8; -5.6. 1750-1875: -6.0; -6.8. **1400-1427: -4.4 dB, ripple 0.34 dB** (0.40 at 97.5 % of boards). Mean 4.27 | **GNSS 31.8; 28.2** (25); 2.5-3.7 GHz 47; 43 (40); below 700 MHz 47; 44 (40) | 13 (10) / 50 (42) / 52 (49); 6 (4) / 26 (20) / 56 (51) | 10 LC + 1 LTCC + 2 B8666 + 1 N016MD9S |
| **D** 200-1875 | **D-1**: LC elliptic high-pass + 2 x N016MD9S + LFCG-1800+ | 200-1450: -5.5; -6.9. 1750-1875: -5.1; -6.5. **1400-1427: -4.8 dB, ripple 0.67 dB** (0.76). Mean 2.80 | **GNSS 31.9; 28.1** (25); 2.5-3.7 GHz 45; 41 (30); below 150 MHz 41; 39 (30) | 12 (10) / 42 (37) / 49 (48); 6 (4) / 24 (18) / 56 (51) | 10 LC + 1 LTCC + 2 N016MD9S |

**The HI line and the GNSS stop: both can be had, on every Monte Carlo board.**
- **C-4** puts 1400-1427 MHz at -4.4 dB (span), with 0.34 dB of ripple: a smooth tilt, mostly the N016MD9S's skirt. The
  95 % range at 1420.4 MHz is -4.9 to -4.2 dB. GNSS stays >= 28.2 dB on every board.
- That GNSS figure includes the notch parts' assumed tolerance (B8666 +-1 MHz, N016MD9S +-3 MHz, depth +-1.5 dB) and
  their tempco at 65 C (B8666 -20 to -40 ppm/C, N016MD9S +-10 ppm/C).
- The parts' unknown reflection phase lowers C-4's GNSS by at most 0.2 dB, and moves its HI ripple between 0.32 and
  0.57 dB.
- **D-1** cannot use the B8666, which cuts below 600 MHz. Its two N016MD9S leave 0.67 dB of HI ripple (0.59-0.82 over
  the phases) at -4.8 dB. The ripple is again a smooth, stable tilt.
- **Today's LC rows** put 1420 MHz at -6.7 dB (span) with 1.4 (L band) and 2.6 dB (broadband) of ripple. Across boards
  the jack's 2.5-97.5 % range at 1420 MHz is 7.8 dB (L band) and 11 dB (broadband) wide.
- **Flatter than this needs a custom notch** (Knowles DLI, Mini-Circuits; sim/notch_parts). Alternatively, notching L2
  as well tilts the band the other way (below).

**If L2/G2 and L5 must be notched too** (section 4):
- Add a ceramic notch at each: NIC 524-334 is a catalogue L5 ceramic notch; Knowles DLI catalogues one at 1227 MHz;
  Reactel makes both.
- Modelled as the N016MD9S's shape moved to 1177.5 and 1234.5 MHz, they give 26.7 / 24.0 dB at L5 / L2-G2 (worst board
  24.7 / 22.3). One such part is about 2 dB short of covering all of 1215-1254 MHz.
- **The HI line gets flatter:** ripple 0.12 dB (C) and 0.24 dB (D), for 0.3 dB more loss. The L2 notch's skirt tilts
  the band the other way.
- The cost: 1100-1300 MHz is lost (-15 dB at 1270 MHz), and return loss is 4-6 dB at the island's edges.

**Pattern noise: the skirts.**
- **The LC edges** were refitted for steep skirts: 10-16 dB at 10 % beyond each edge and 42-50 dB at 20 % (37-42 dB on
  the worst board). Each edge cost 0.3-0.5 dB of loss right at the edge.
- **C's and D's upper edge** is the LTCC's: only 4-8 dB at 2.06 GHz (10 % beyond 1875 MHz), 18-26 dB at 2.25 GHz and
  51-56 dB at 2.81 GHz. Above 1875 MHz is the pattern's image region: each line f has its image at 3750 - f, so the
  images of 1750-1875 MHz sit at 1875-2000 MHz. No filter separates noise from images there. A steeper AVX organic
  part (D-2) gives 34 dB at 2.25 GHz, but it is not stocked.
- **A's lower edge at 10 MHz is soft:** 1-4 dB at 8-9 MHz, 20 dB at 5 MHz. The 0.5-1.7 MHz mask holds at 69 dB.

**Against today's plan** (sections 5 and 7):
- the median "excess" bandwidth an instrument sees (noise-carrying pass band outside its own band) falls from 415 to
  290 MHz;
- no instrument has to be calibrated through a 1.3 GHz-wide row any more. Today MWA, SKA-Low, uGMRT B3, VLA P and GBT PF1
  must use the broadband row.
- The notch parts per channel fall from 5 N016MD9S (today's rows made integrated) to 3 N016MD9S + 2 B8666 (C and D
  only).
- The filter parts per channel fall from 89 (today's LC) to 61.

**Temperature.**
- The LTCC edges move -130 to -250 ppm/C, 3-4 times an LC edge.
- The chains still change at most 0.002-0.003 dB/C in band (median 0.0005-0.0016). Over the zone's +-0.65 C that is
  under 0.003 dB.
- The 25 -> 65 C offset is at most 0.07-0.14 dB, at band edges.

**What still depends on the board:**
- **The stop band's floor.** Another 0.05 nH of common ground inductance under an LTCC part costs about 7-20 dB at
  2.5-3.7 GHz. Copy Mini-Circuits' layouts (PL-137, PL-429) with a via at every ground pad.
- **B-1's LC edge at 1.1-1.3 GHz,** the one GHz LC edge left: 40.6 dB nominal at 1300 MHz, 32 dB on the worst board.

**Consignment** (section 8):
1. The LTCC parts are JLCPCB stock.
2. Global-source or consign the N016MD9S (Knowles; 6 a board) and the B8666 (RF360; 4 a board) to JLCPCB's Hong Kong
   warehouse. Have the price approved first; it takes 2 business days.
3. Fees: 2 % handling (minimum $10) plus a refundable duty/VAT deposit, or a distributor markup. Filters may draw
   3-30 % duty.
4. Allow 2-5 weeks before the parts are "In Warehouse". The PCB+PCBA order can only be placed after that.
5. Add 4-5 spares a line, and order Confirm Parts Placement.

## 1. What integrated parts can and cannot do for these bands

**What they can do.**
- **They take the land and pad uncertainty out of the GHz edges.** In an LTCC or thin-film filter, the inductors and
  capacitors are inside the part. The vendor measures the part on its test board with port extension to the pads.
  The S-parameters therefore already contain the part's own "lands". On our board, a 0.2 nH land or a 0.15 pF pad no
  longer sits inside a resonator; it sits at a 50 ohm port, where it moves a GHz edge by a fraction of a percent.
- **Part to part, the edges are about as tight as tight LC parts.**
  - Mini-Circuits publishes two units of most LFCN models. Their 3 dB edges differ by 0.2-2.8 %, mean 1.1 %: sigma
    about 1 % a part, if the two units are independent draws. They may be from one lot, so lot to lot may be wider.
  - No maker publishes an edge tolerance. Mini-Circuits and AVX guarantee min/max loss and rejection at stated
    frequencies instead (examples in section 2).
  - Today's PCT GNSS arm moves +-1.7 % with its parts alone (FILTER_BANK.md section 3), before the lands.
- **The board still sets one thing: the stop band's floor.** It depends on how well the part's ground pads reach the
  ground plane. If our layout added a common 0.05 nH to a part's grounds (worse than the test board), the 2.5-5.7 GHz
  rejection of an LFCG would fall 10-25 dB (section 6). In band the grounding changes nothing measurable.

**What they cannot do.** No catalogue part makes the bands' steep edges. A catalogue LTCC low-pass needs about 1.3:1 in
frequency to go from its 1 dB edge to 20 dB.
- **Low band, 250 -> 290 MHz (16 %) with 40 dB.** The steepest LTCC low-pass found (LFCG-160+) is 12 dB down at 290 MHz
  and 4 dB down at 250.
- **L band, 500 -> 650 MHz with 30 dB.** HFCN-650+, HFCG-650+ and AVX HF0DA0740A7 are 2.6-3.6 dB down at 650 MHz
  (their 3 dB points are 646-662 MHz) and 25-50 dB at 500 MHz.
- **High band, a ~300 MHz high-pass.** Nothing exists below about 440 MHz (HFCN-440+), in any family surveyed.
- **The GNSS band, 1450 -> 1559 and 1610 -> 1750 MHz.** Only the SAW and ceramic notch parts of sim/notch_parts do it.
- **Wide band-pass.** None covers 320-1500 or 650-1950 MHz. The widest found: Mini-Circuits BFCG-162W+ (950-2200 MHz),
  AVX BP0CA1610A7 (1.29-2.0 GHz), Johanson 1200BP44A0575 (950-1525 MHz, 2.8 dB).
- **SAW/BAW band-pass** filters are a few percent wide. These bands are 100-140 % wide.

**So every chain below is a hybrid:**
- an LC section for the sub-GHz edge (10, 250-290, 320 or 500-650 MHz);
- one or two integrated low-pass filters for everything above about 1.7 GHz;
- the notch parts for GNSS.

At sub-GHz edges the LC values are large: 3-650 nH and 3-1000 pF. A 0.2 nH land is a few percent of the smallest
inductor there, not the 9 % of a 2.2 nH GNSS tank. That is why today's rows already meet their sub-GHz masks on the worst
boards (PATH_MODEL.md section 10.1).

**Temperature: a surprise, and why it does not matter here.** Mini-Circuits publishes -55, +25 and +100/+125 C files for
many models. Fitting the 3 dB edge across them:
- **The GHz LTCC low-pass filters move -130 to -250 ppm/C.** That is 3-4 times an LC edge, which is -12 to -62 ppm/C
  (LQW inductors +25 to +125 ppm/C, C0G capacitors 0).
- The sub-GHz LTCC low-pass filters move -40 to +30 ppm/C, except LFCG-320+ and LFHK-320+ (-300 to -370).
- The HFCN high-pass filters move -10 to +60 ppm/C. HFCG-650+ moves +485.
- Over the zone's +-0.65 C this is +-0.1 MHz at 1.8 GHz.
- From the data sheets' 25 C to the zone's 65 C, an LFCG-1800+ edge moves down about 14 MHz. That is a fixed offset,
  built into every chain below (each part is evaluated at 65 C).

![LTCC edge tempco](../../docs/images/integrated_filters/ltcc_edge_tempco.png)

## 2. The candidates

Typical values from each vendor's 25 C .s2p file, read by chains.py's reader, unless marked "spec" (the data sheet's
guaranteed min or max). Rejection is the worst value over each mask band. "Tempco" is the 3 dB edge's slope from the
temperature files. Every part is rated 2-20 W; the signal is -10 dBm. Prices and stock were read on 2026-11-23:
- **Mini-Circuits:** its own web store ("MC");
- **JLCPCB:** tools/jlc_api.py. Each code below is listed under the Mini-Circuits brand. The `HT-`, `JY-` and `HM-`
  prefixed listings beside them are unverified clones (docs/research/JLC_PARTS_SURVEY.md);
- **Digi-Key:** lists Mini-Circuits LTCC, for example LFCG-1800+, 12-week lead time, about $9-25 each (search snippet;
  Digi-Key refused the script). The non-Mini-Circuits stock comes from LCSC pages and search snippets, as marked.

**Mini-Circuits' footprints.**
- The LFCN/HFCN parts are FV1206: 3.2 x 1.6 x 0.94 mm, 4 pads, suggested layout PL-137, test board TB-270.
- The LFCG/HFCG parts are GE0805C: 2.0 x 1.25 x 0.95 mm, 8 pads (6 ground), PL-429 or PL-633, test board TB-799+.
- The LFHK parts are 1008 (2.5 x 2.0 mm), PL-798.
- Every one is measured with port extension to its pads. The suggested layouts are ground-pad-heavy with vias at every
  ground pad and a 50 ohm launch.

### 2.1 Low-pass filters with an edge near 1.6-1.9 GHz (today's high band)

| Part | Type, size | 1 dB / 3 dB (MHz) | Loss 1450 / 1500 / 1575 | Rejection 2.5-3.7 / 4.3-5.7 / 6.5-8 GHz | RL in band | Tempco | Price | JLCPCB |
|---|---|---|---|---|---|---|---|---|
| **LFCG-1525+** | LTCC 0805 | 1462 / 1741 | 1.0 / 1.1 / 1.3 | 55.6 / 60.2 / 41.6; spec >=40 at 2.35-7 GHz | 21 dB | -189 ppm/C | MC $5.86 (20) | C5252704, 15 |
| **LFCG-1575+** | LTCC 0805 | 1572 / 1847 | 0.8 / 0.9 / 1.0 | 50.2 / 54.2 / 41.4; spec >=40 at 2.4-7 GHz | 18-24 dB | -245 | MC $5.86 | C4989936, 100 |
| **LFCG-1400+** | LTCC 0805 | 1358 / 1642 | 1.2 / 1.4 / 1.9; 1750 10.0, 1875 28.6 | 50.9 / 55.2 / 40.3; spec >=40 at 2.3-6.6 GHz | 22-26 dB | -185 | MC $5.86 | C4989797, 47 |
| LFCN-1575+ | LTCC 1206 | 1649 / 1816 (two units: 1816, 1826) | 0.6 / 0.7 / 0.8 | 28.2 / 40.3 / 12.5; back to -9 dB at 8-12 GHz | 18 dB | not published (family -170) | MC $4.32 | C4989723, 6 |
| LFCN-1450+ | LTCC 1206 | 1508 / 1662 (1662, 1685) | 0.8 / 1.0 / 1.4 | 31.1 / 39.2 / 14.0 | 22-27 dB | (family) | MC $4.32 | C5445186, 430 |
| LFHK-1575+ | LTCC 1008, high rejection | 1234 / 1684 | 1.3 / 1.5 / 1.7 | 50.2 / 89.6 / 92.1; spec >=64 at 3.6-8.5 GHz | 14-19 dB | -160 | MC $21.19 | not listed |
| LFCV-1450+ | LTCC 1210 | 1357 / 1509 | 1.5 / 2.4 / 10.8; 1610 18.9 | 21.5 / 7.4 / 8.1 (comes back) | 17-20 dB | no data; -40..+85 C only | MC $6.25 | C4989879, 0 |
| **AVX LP2816A1600SNTR** | thin film LGA 7.2 x 4.2 mm, 20 W | 1758 / 1918 | 0.5 / 0.5 / 0.6 | 52.3 / 48.4 / 44.7; spec >=40 at 2.24-7.5 GHz | >=20 dB | not published | Arrow $28.76, MOQ 100, 0 stock (snippet) | no |
| AVX LP0AA1610A7 | organic (MLO) LGA 6.6 x 4.0 mm | 1665 / 1814 | 0.7 / 0.7 / 0.8 | 51.6 / 45.1 / 43.9; spec >=40 at 2.32-5.0 GHz | 13-16 dB | not published | LCSC $8.78, 0 stock; Digi-Key 99-week lead (snippet) | no |

None rejects GPS L1 while passing 1500 MHz. The closest, LFCV-1450+, is 10.8 dB down at 1575 MHz and already 2.4 dB
down at 1500 MHz. The high band's L1 mask needs the notch part.

### 2.2 Low-pass filters with an edge near 2.0-2.2 GHz (throws C and D; today's L band and broadband)

| Part | Type, size | 1 dB / 3 dB (MHz) | Loss 1750 / 1875 / 1950 | Rejection 2.5-3.7 / 4.3-5.7 / 6.5-8 GHz | Tempco | Price | JLCPCB |
|---|---|---|---|---|---|---|---|
| **LFCG-1800+** | LTCC 0805 | 1706 / 2018 | 1.1 / 1.5 / 2.0 | 41.3 / 52.9 / 40.9; spec >=35 at 2.9-7 GHz only | -171 | MC $5.86 | C4989717, 50 |
| LFCG-1700+ | LTCC 0805 | 1754 / 2015 | 1.0 / 1.4 / 1.9 | 39.0 / 52.0 / 41.9; spec >=20 at 2.4-2.8, >=35 at 2.8-8 GHz | -182 | MC $5.86 | C4989808, 59 |
| LFCN-1800+ | LTCC 1206 | 1875 / 2104 | 0.8 / 1.0 / 1.2 | 34.2 / 34.1 / 18.8 | -173 | MC $4.32 | C879884, 59 |
| LFHK-1800+ | LTCC 1008 | 1493 / 1941 | 1.4 / 1.9 / 3.2 | 36.0 / 88.6 / 88.4 | -149 | MC $21.19 | not listed |
| **LFCN-2000+** (second stage) | LTCC 1206 | 1924 / 2141 | 0.5 / 0.8 / 1.1 | 10.9 at 2.5 GHz / 23.9 / 17.3 | (family) | MC $2.99 | C6652328, 107 |
| AVX LP0DA1880A7 | organic LGA 10.2 x 4.0 mm | 1936 / 2041 | 0.6 / 0.7 / 1.1 | 46.4 / 39.2 / 23.0; **spec >=40 at 2.42-4.0 GHz** | not published | LCSC $10.87, 0 stock | no |
| **AVX LP0805H1800ASTR** | thin film 0805, 8 W | 1910 / 2058 | 0.7 / 0.9 / 1.2 | 34.7 / 28.2 / 15.3 | not published | about $3.2 (snippet); Richardson 0, MOQ 3000 | no |

The AVX LP0DA1880A7 is the only part with 40 dB guaranteed from 2.42 GHz. LFCG-1800+'s 41 dB at 2.5 GHz is typical
only: its guarantee starts at 2.9 GHz.

### 2.3 Low-pass filters near 300-500 MHz (throw A's and the low band's far stop band)

| Part | Type | 3 dB (MHz) | Loss 250 / 290 | Rejection | Tempco | Price | JLCPCB |
|---|---|---|---|---|---|---|---|
| **LFCG-360+** | LTCC 0805, 3 W | 506 | 0.5 / 0.6 | 52.8 at 650 MHz; >=39 at 0.65-3.7 GHz | -41 | MC $5.86 | C29788849, 28 |
| LFCN-320+ | LTCC 1206 | 458 | 0.6 / 0.7 | 48.5 at 650; >=40 to 3.7 GHz; spec 40 at 0.64-2.5 GHz | (family) | MC $4.32 | C879842, 459 |
| LFCN-225+ | LTCC 1206 | 362 | 0.9 / 1.2 | 48.6 at 500; spec 40 at 0.51-2.5 GHz | (family) | MC $4.32 | C879881, 3192 |
| LFHK-320+ | LTCC 1008 | 457 | 1.0 / 1.2 | spec >=66 at 0.99-3 GHz | -367 | MC $21.19 | not listed |
| AVX LP1EA0320A7 | organic LGA 11.7 x 4.4 mm | 373 | 0.5 / 0.7 | >=40 from 431 MHz to 3.26 GHz, then back to 18 dB | not published | not verified | no |

### 2.4 High-pass filters (none fits; for the record)

| Part | 3 dB (MHz) | 500 / 650 MHz | Why not |
|---|---|---|---|
| HFCN-440+ (1206) | 437 | 1.4 / 0.7 dB loss | edge too high for 320 MHz; 9.7 dB at 400 MHz; rolls off above 2 GHz (4.8 dB at 3.7 GHz) |
| HFCG-440+ (0805) | 452 | 1.6 / 0.8 | the same |
| HFCN-650+ (1206) | 662 | 24.6 / 3.6 | 3.6 dB down at the L band's 650 MHz edge, and only 24.6 dB at 500 |
| HFCG-650+ (0805) | 660 | 32.7 / 3.2 | 3.2 dB at 650 MHz; +485 ppm/C |
| AVX HF0DA0740A7 (MLO) | 646 | 50 / 2.6 | 2.6 dB at 650 MHz; 1.4-2.1 dB and RL 4.5 dB at 1.75-1.95 GHz |
| Marki MFHP-00021GSM2 (glass, $200) | about 480 | 1.5 / 0.7 | only 24.7 dB at 400 MHz |

### 2.5 The GNSS notch parts (from sim/notch_parts; not re-surveyed)

| Part | Size | 1559 / 1575 / 1610 MHz (typ, digitised) | 1420 / 1450 / 1750 MHz | Temperature | Stock |
|---|---|---|---|---|---|
| Knowles DLI N016MD9S, ceramic, reflective | 6.35 x 6.35 x 2.54 mm | 21.3 / 32 / 17.3; spec 20 at 1570-1580 | 1.0 / 1.5 / 1.4 | "temperature stable materials", no number | Knowles distributors, unverified; not at JLCPCB |
| RF360 B8666, SAW extractor, absorptive | 1.7 x 1.3 mm | 10-16 / 23-24 / 7-9 (notch_model at 65 C); depth not specified | 0.6 / 0.6 / 1.2 | LiTaO3, about -30 ppm/C (typical, not published) | LCSC C3283682, 0; Mouser about 5,480 (snippet) |
| RF360 B3470, SAW band-stop | 3.0 x 2.5 mm + 3 inductors | 14 / 28-52 / 1.3 | 0.6 / 0.7 / 1.3 | as B8666 | via RF360 sales |

### 2.6 Families that cannot help (the second agent's survey)

- **Johanson LTCC, Murata LFL/LFB/LFH, TDK DEA, Taiyo Yuden FI, TTM/Anaren XFL** are cellular and Wi-Fi harmonic
  filters. They give 20-30 dB at 2fc, about 9.5 dB return loss, and no high-pass below 1.9-2.4 GHz.
  - Example: TTM XFL1820P1S gives 7.5 dB at 2.5 GHz.
  - Example: TDK DEA162690LT passes to 2.69 GHz.
- **Kyocera AVX standard LP0402/LP0603/LP0805** filters give 15-30 dB at 2fc, and none has a cutoff between 1000 and
  1735 MHz.
- **Knowles DLI catalogue** low-pass filters start at 5 GHz and high-pass at 6 GHz. Its L-band band-pass filters are
  10 MHz wide. Anything else is custom.
- **Ceramic coaxial-resonator band-pass filters** (Knowles DLI, Mini-Circuits CBP) are 7-40 % wide. They could build a
  dedicated HI-line band but not these bands.
- **Marki glass filters** are de-embedded and tightly made, but none fits a mask edge, and they cost about $200 each.
- **No maker publishes an edge tempco in ppm/C** except through Mini-Circuits' temperature files. AVX and Marki publish
  25 C data only.


### 2.7 Parts added for the chosen plan

| Part | Used in | Type, size | Key numbers (typ, 25 C file) | Tempco | Price | JLCPCB |
|---|---|---|---|---|---|---|
| **LFCG-1200+** | B-1 (cleanup above 1.5 GHz) | LTCC 0805 | 1 dB 1255, 3 dB 1462 MHz; 52 dB at 2.5-3.7 GHz | -192 ppm/C | MC $5.86 | C2683448, 418 |
| LFCN-1000+ | B-2 | LTCC 1206 | 3 dB 1269 MHz; only 4 dB at 1300, 11 at 1400 MHz | -212 | MC $2.99 | C879868, 964 |
| LFHK-1000+ | B-2 | LTCC 1008 | 3 dB 1290 MHz; 80 dB at 2.5-3.7 GHz | -171 | MC $21.19 | not listed |
| **HFCG-880+** | C-1 | LTCC high-pass 0805, 3 W | 3 dB 871 MHz; 2.4 dB at 900; 36 dB at 700, 49 at 650 MHz | +41 | MC $5.86 | C33549001, 32 |
| LFCN-490+ | A-2 | LTCC 1206 | 3 dB 632 MHz; 0.7 dB at 350; 40 dB at 1 GHz | (family) | MC $4.32 | C3008205, 171 |
| CBP-1400BD+ | a dedicated HI band (dropped) | ceramic coaxial band-pass, 11 x 14 x 3 mm | spec <= 3.0 dB at 1320-1480 MHz; 0.04 dB ripple over 1400-1427 with B8666 + LFCG-1525+; 23 dB at 1563 MHz | -25 | MC $54, stock 17 | not listed |
| CBP-1423AF+ | the same | ceramic, 50 x 10 x 6 mm | spec <= 3.0 dB at 1333-1513 MHz; 0.1 dB ripple over HI | -15 | MC $73 | not listed |
| NIC 524-334 | L5 notch (section 4) | ceramic notch | 30 dBc at 1163.5-1188.5 MHz (catalogue listing; no data here) | - | - | no |
| Knowles DLI N012ME9S | L2 notch (section 4) | ceramic notch | catalogue notch at 1227 MHz (no data here) | - | - | no |

The ceramic coaxial-resonator band-pass filters move only -10 to -70 ppm/C. They would make a dedicated HI throw almost
perfectly flat; the plan dropped that throw.

## 3. The chosen plan's chains

**The plan's steep edges.** The integrated parts cannot make them, so each is LC:
- A's 350 -> 420 MHz (40 dB at 1.2:1);
- B's 150 -> 200 MHz and 1100 -> 1300 MHz;
- C's 700 -> 900 MHz;
- D's 150 -> 200 MHz.

Above about 1.7 GHz an LFCG takes over. In C and D, the notch parts make the GNSS stop.

### 3.1 Method ([`chains.py`](chains.py))

**The parts.**
- **Mini-Circuits parts** are their measured S-parameters at 65 C: dB and phase interpolated linearly between the
  +25 C file and the hot one (+100 or +125 C).
- Models with only +25 C files are moved in frequency by an assumed tempco: LFCN's -170 ppm/C; -20 ppm/C for AVX thin
  film.
- **The notch parts** are notch_model.py's minimum-phase models of their digitised typical curves:
  - B8666 at -30 ppm/C nominal;
  - N016MD9S at 0;
  - the reflection phase at 0 deg.

**The LC sections** use filters_bank.py's part models:
- 0.15 pF of pads a node, 0.15 nH of via, 0.20 nH of land on each inductor, inductors at +100 ppm/C;
- values fitted by least squares with the integrated parts in place, against:
  - the pass loss the section adds;
  - the stop masks with 5 dB of margin;
  - **the skirt 10 % beyond the edge (>= 15-20 dB)**;
  - return loss;
- then snapped to JLCPCB stock (filters_bank.snap_one) and refined over the neighbouring stocked values.

**Between parts:** 1 mm of the board's CPWG.

**Two views of each chain:**
- *alone*, in 50 ohm;
- *span*: in place of the ladder in filters_bank.path_abcd, through SW1, the row's lines, SW2 and the stub section, the
  convention of build/decision_scenarios.json.

**Monte Carlo, 300 boards.** Each board draws:
- each LTCC part's frequency: sigma 1 %, the spread of Mini-Circuits' published unit pairs;
- up to 0.02 nH more common ground inductance than its test board, and -0.02 to +0.05 pF of pad at each port;
- each notch part's frequency (B8666 +-1 MHz, N016MD9S +-3 MHz), depth (+-1.5 dB) and tempco at 65 C (B8666 -20 to
  -40 ppm/C, N016MD9S -10 to +10 ppm/C). None of these is published.
- the LC parts' tolerances, pads x0.7-1.3, vias x0.7-1.5, lands 0.10-0.31 nH;
- the board, both switches and the stub section (filters_bank.vary_board, vary_sw, vary_section).

**The notch parts' reflection phase is unknown** (no S-parameters exist). It is one systematic unknown, the same on every
board, so it is swept separately at 90, 180 and 270 deg (results.json `refl_phase_alone`).

**How to read the tables.**
- Pass rows: the span's lowest value in the band, nominal; then the worst board.
- Stop rows: rejection of the chain alone / the span, nominal; then **the worst board's span**.
- Skirt rows: the chain alone, nominal; then its worst board.

### 3.2 A, 10-350 MHz

![A](../../docs/images/integrated_filters/chains_A.png)

| | A-1: LC + LFCG-360+ | A-2: LC + LFCN-490+ |
|---|---|---|
| pass 10-350 (span; worst) | -3.5; -4.0 | -3.5; -3.9 |
| 420 MHz-3.7 GHz (40) | 45.5 / 46.8; **43.0** | 44.9 / 45.9; **40.1** |
| 0.5-1.7 MHz (30) | 70.0 / 70.3; **69.2** | 77.3 / 77.4; **76.3** |
| skirt above: 385 / 420 / 525 MHz | 13 (10) / 47 (41) / 49 (46) | 12 (10) / 45 (38) / 46 (44) |
| skirt below: 9 / 8 / 5 MHz | 1 / 2 / 22 | 2 / 4 / 27 |
| mean loss, span (95 %) | 1.98 (1.90-2.27) | 2.10 (2.03-2.40) |
| in-band 95 % half-width | +-0.19 dB | +-0.18 dB |
| return loss in / out | 12 / 13 dB | 17 / 15 dB |
| dB/C, max in band | 0.0019 | 0.0008 |
| JLCPCB | LFCG-360+ C29788849 (28) | LFCN-490+ C3008205 (171) |

- **The 350 -> 420 MHz edge is the LC ladder's.** Values: 2 x 650 nH and 220-820 pF in the high-pass, 6-39 nH and
  3.6-6.2 pF in the low-pass, on 0603 inductors. The LTCC part holds 0.6-3.7 GHz down where the ladder's 0603 pads
  resonate on the board (PATH_MODEL.md section 1).
- **A-1 is the pick:** 3 dB more margin at 420 MHz-3.7 GHz on the worst board. A-2's part is better stocked.

### 3.3 B, 200-1100 MHz

![B](../../docs/images/integrated_filters/chains_B.png)

| | B-1: LC high-pass + LC low-pass + LFCG-1200+ | B-2: LC high-pass + LFCN-1000+ + LFHK-1000+ |
|---|---|---|
| pass 200-1100 (span; worst) | -4.2; -6.3 | -5.0; -5.9 |
| below 150 MHz (40) | 44.9 / 46.6; **44.5** | 40.0 / 41.0; **38.8** |
| 1300 MHz-3.7 GHz (40) | 39.0 / 40.6; **32.3** | 8.3 / 10.3; **9.1** |
| 2.5-3.7 GHz (50) | 67.8 / 74.0; **57.9** | 114 / 121; **77.0** |
| GNSS 1559-1610 (not asked) | 44.9 / 46.1; 40.2 | 59.7 / 60.9; 55.9 |
| skirt below: 180 / 160 / 100 MHz | 12 (10) / 47 (42) / 48 (47) | 15 / 30 / 49 |
| skirt above: 1210 / 1320 / 1650 MHz | 16 (12) / 48 (37) / 50 (43) | 5 / 11 / 71 |
| mean loss, span (95 %) | 2.41 (2.32-2.79) | 3.46 |
| in-band 95 % half-width, median (worst f) | +-0.26 (0.8) | +-0.31 (0.6) |
| return loss | 11 / 11 dB | 4 / 6 dB |
| dB/C, max in band | 0.0032 | 0.0060 |

- **B needs no notch part.** It stops below GNSS: B-1 rejects 1559-1610 MHz by >= 40 dB on every board.
- **B-2 shows what integrated parts alone give above 1100 MHz:** 40 dB only from about 1.55 GHz. The LTCC low-pass
  filters need 1.3:1 for 20 dB.
- **So B-1's 1100 -> 1300 MHz edge is LC:** a 5th-order elliptic, series L 6.2-9.8 nH, arms 5.1-7.6 nH with 1.6-2 pF.
  - It is the one GHz LC edge left in the plan. The lands (0.10-0.31 nH) move its zeros about 2 %.
  - It gives 40.6 dB at 1300 MHz nominal but 32.3 dB on the worst board; 37 dB on the worst board at 1320 MHz.
  - It is far less sensitive than today's GNSS arms: a 200 MHz transition, not a 50 MHz notch beside a pass band.
  - Measure it on the first board, or move the mask to 1350 MHz.
- **B-1 is the pick.**

### 3.4 C, 900-1875 MHz with the GNSS stop

![C](../../docs/images/integrated_filters/chains_C.png)

| | C-1: HFCG-880+ + B8666 + N016MD9S + LFCG-1800+ | C-2: LC HP + B8666 + N016MD9S + LFCG-1800+ | C-3: LC HP + 2 x N016MD9S + LFCG-1800+ | **C-4: LC HP + B8666 + N016MD9S + B8666 + LFCG-1800+** |
|---|---|---|---|---|
| pass 900-1450 (span; worst) | -4.8; -5.7 | -4.5; -5.5 | -5.6; -6.6 | -4.8; -5.6 |
| pass 1750-1875 | -6.0; -7.2 | -5.1; -6.0 | -4.9; -5.8 | -6.0; -6.8 |
| **GNSS 1559-1610 (25)** | 24.8 / 26.6; **24.1** | 24.4 / 26.1; **23.6** | 28.7 / 30.6; **27.1** | 30.2 / 31.8; **28.2** |
| GNSS alone, worst reflection phase | 24.2 | 24.3 | 28.7 | 30.1 |
| 2.5-3.7 GHz (40) | 43.6 / 47.1; **43.0** | 42.4 / 45.9; **41.9** | 42.3 / 45.9; **41.6** | 44.0 / 47.4; **43.0** |
| below 700 MHz (40) | 37.0 / 38.4; **32.5** | 45.4 / 47.1; **43.8** | 44.5 / 45.9; **42.7** | 44.9 / 46.9; **44.4** |
| **HI 1400-1427: lowest; ripple** | -4.38; 0.28 | -4.14; 0.30 | -4.93; 0.55 | -4.48; 0.34 |
| HI ripple: 97.5 % of boards; over the reflection phases | 0.33; 0.28-0.47 | 0.33; 0.30-0.53 | 0.59; 0.55-0.91 | 0.40; 0.32-0.57 |
| 1420.4 MHz span (95 %) | -4.29 (-4.92..-4.14) | -4.04 (-4.59..-3.87) | -4.74 (-5.33..-4.58) | -4.37 (-4.89..-4.23) |
| 1450 / 1750 MHz span | -4.7 / -6.0 | -4.5 / -5.1 | -5.6 / -4.9 | -4.8 / -6.0 |
| skirt below: 810 / 720 / 450 MHz | 10 (7) / 31 (26) / 59 (55) | 14 (11) / 44 (40) / 46 (44) | 14 (10) / 49 (44) / 47 (46) | 13 (10) / 50 (42) / 52 (49) |
| skirt above: 2062 / 2250 / 2812 MHz | 8 (5) / 24 (18) / 58 (53) | 6 (4) / 25 (19) / 56 (50) | 6 (3) / 26 (20) / 52 (47) | 6 (4) / 26 (20) / 56 (51) |
| mean loss, span (95 %) | 4.73 | 3.86 | 3.84 | 4.27 (4.15-4.82) |
| in-band 95 % half-width, median (worst f) | +-0.39 (0.7) | +-0.38 (0.5) | +-0.39 (0.6) | +-0.37 (0.5) |
| return loss in / out | 6-8 / 12-8 | 11-20 / 12-8 | 11 / 10-4 | 11-16 / 11-8 |
| dB/C, max in band; 25 -> 65 C | 0.0035; 0.14 dB | 0.0027; 0.11 | 0.0028; 0.11 | 0.0032; 0.13 dB at 1830 MHz |
| notch parts | B8666, N016MD9S | B8666, N016MD9S | 2 N016MD9S | 2 B8666, N016MD9S |

**How the notch decides the HI line.**
- **The N016MD9S's lower skirt reaches into the HI band:** 0.74 dB at 1400 MHz, 1.0 at 1427, 1.5 at 1450 (digitised).
  Each N016MD9S tilts the HI band by about 0.3 dB.
- **The B8666 is flat there** (0.5-0.6 dB) and deep at 1559-1600 MHz. But at 65 C it gives only 7-9 dB at 1606-1610 MHz,
  so one B8666 with one N016MD9S (C-2) leaves 1610 MHz at 23.6 dB on the worst board.
- **C-4 adds a second B8666** (1.7 x 1.3 mm) after the N016MD9S. That lifts 1610 MHz to >= 28.2 dB on every board, and
  keeps one N016MD9S's tilt: 0.34 dB.
  - The cost: 0.9 dB at 1750-1875 MHz (the B8666 loses 1.2 dB there) and 0.4 dB of mean loss.
  - C-3 (two N016MD9S) is as robust on GNSS, but tilts HI 0.2 dB more and loses 0.4 dB more at 1420 MHz.
- **C-1 shows the integrated high-pass's limit.** HFCG-880+ is 36 dB down at 700 MHz, so the 40 dB mask fails by
  2-8 dB. Its 900 MHz edge sits 2.4 dB down. The 10-part LC elliptic high-pass (2-68 pF, 8-18 nH) does better.
- **Why C-4's GNSS margin is so steady:**
  - The B8666's -30 ppm/C moves its notch 1.9 MHz down at 65 C; a -20 to -40 ppm/C spread adds only +-0.6 MHz.
  - The N016MD9S's assumed +-10 ppm/C is +-0.6 MHz, small against its assumed +-3 MHz tolerance.
  - The two B8666 are absorptive, so the unknown reflection phase lowers GNSS by at most 0.2 dB.
- **C-4 is the pick.** Caveat: every GNSS figure rests on typical digitised curves. The B8666's rejection at
  1606-1610 MHz is not specified at all. Get the S-parameters and samples before committing.

### 3.5 D, 200-1875 MHz with the GNSS stop

![D](../../docs/images/integrated_filters/chains_D.png)

| | **D-1: LC HP + 2 x N016MD9S + LFCG-1800+** | D-2: as D-1 with AVX LP0DA1880A7 |
|---|---|---|
| pass 200-1450 (span; worst) | -5.5; -6.9 | -5.0; -6.3 |
| pass 1750-1875 | -5.1; -6.5 | -3.8; -4.8 |
| **GNSS 1559-1610 (25)** | 30.4 / 31.9; **28.1** | 29.1 / 30.7; **27.0** |
| GNSS alone, worst reflection phase | 30.1 | 29.1 |
| 2.5-3.7 GHz (30) | 42.2 / 44.7; **40.6** | 48.4 / 50.3; **45.1** |
| below 150 MHz (30) | 38.9 / 40.6; **38.9** | 40.6 / 42.4; **40.5** |
| **HI 1400-1427: lowest; ripple** | -4.83; 0.67 | -4.29; 0.66 |
| HI ripple: 97.5 % of boards; over the reflection phases | 0.76; 0.59-0.82 | 0.76; 0.57-0.83 |
| 1420.4 MHz span (95 %) | -4.60 (-5.31..-4.36) | -4.07 (-4.82..-3.81) |
| skirt below: 180 / 160 / 100 MHz | 12 (10) / 42 (37) / 49 (48) | 11 (10) / 40 (36) / 49 (47) |
| skirt above: 2062 / 2250 / 2812 MHz | 6 (4) / 24 (18) / 56 (51) | 10 (3) / 34 (32) / 72 (45) |
| mean loss, span (95 %) | 2.80 (2.68-3.27) | 2.21 |
| in-band 95 % half-width, median (worst f) | +-0.31 (0.7) | +-0.30 (0.7) |
| return loss in / out | 10-8 / 6-7 | 9-8 / 7-10 |
| dB/C, max in band; 25 -> 65 C | 0.0024; 0.10 dB | 0.019 at 1788 MHz (assumed tempco); 0.29 dB |
| stock | LFCG-1800+ at JLCPCB (50) | AVX: LCSC 0, Digi-Key lead time 99 weeks for its sibling (snippet) |

**D cannot use the B8666.** Its cellular port is a high-pass: 4.9 dB at 500 MHz, 35.7 at 300. That leaves the N016MD9S,
and two of them for GNSS margin.
- With two, GNSS holds >= 28.1 dB on every board.
- The HI band tilts 0.67 dB (0.59-0.82 over the reflection phases). The tilt is smooth and monotonic, and it comes from
  temperature-stable ceramic parts, so a lab calibration carries it to flight. But it is not flat.
- **To flatten D's HI band** there are two routes:
  - a custom notch with a sharper lower skirt (Knowles DLI or Mini-Circuits, per sim/notch_parts). Ask for <= 0.1 dB
    variation over 1400-1430 MHz.
  - notching L2 as well (section 4), which tilts the band the other way: ripple 0.24 dB.
- **D-2's AVX organic low-pass** buys 1.3 dB at 1750-1875 MHz and 10 dB at 2.25 GHz, but it has no stock and no
  temperature data. With LFCN's -170 ppm/C assumed, a ripple between its match and the N016MD9S's reflection moves
  0.3 dB at 1.79 GHz from 25 to 65 C.
- **D-1 is the pick.**

## 4. If L2/G2 and L5 must be notched too

![C and D with L2 and L5 notched](../../docs/images/integrated_filters/chains_L25.png)

The drone's ZED-F9P receivers use L1 + L2. A one-bit timing receiver may add L5. C (900-1875) and D (200-1875) cross
L2/G2 (1215-1254 MHz) and L5/E5a (1164-1191 MHz).

**Which parts could do it.**
- **Ceramic notches:** NIC 524-334 (catalogue: L5, >= 30 dBc at 1163.5-1188.5 MHz); Knowles DLI's catalogue notch at
  1227 MHz (N012ME9S); Reactel's ceramic L2 and L5 notches.
- **Extractors:** Murata's SADAG1G17AA0C0A extracts L1 + L5 from a cellular path. sim/notch_parts rejected it for the
  old L band because it rejects L5; that is now wanted. Its data are not to hand.
- **Diplexers:** no catalogue diplexer was found that passes 1300-1450 MHz and rejects both L2 and L1.

**The model.** None of these parts' data are to hand, so chains.py uses the N016MD9S's response, moved bodily to 1177.5
and 1234.5 MHz, as a stand-in. It is added ahead of C-4's and D-1's notches; their LC values are kept.

| | C-4 + L5 + L2 notches | D-1 + L5 + L2 notches | C-4 alone | D-1 alone |
|---|---|---|---|---|
| L5/E5a 1164-1191 (25?) | 26.7 / 28.5; **24.7** | 26.4 / 27.8; **24.0** | - | - |
| L2/G2 1215-1254 (25?) | 24.0 / 25.5; **22.3** | 24.1 / 26.0; **22.8** | - | - |
| GNSS L1 1559-1610 (25) | 30.1 / 31.8; **29.3** | 28.8 / 29.9; **26.1** | 28.2 worst | 28.1 worst |
| 1420.4 MHz span | -4.66 | -4.90 | -4.37 | -4.60 |
| **HI 1400-1427 ripple: nominal; 97.5 % of boards** | **0.12; 0.24** | **0.24; 0.35** | 0.34; 0.40 | 0.67; 0.76 |
| 1100 / 1150 / 1270 / 1300 MHz span | -7.7 / -19 / -15 / -8.5 | -7.5 / -19 / -16 / -8.8 | -3.5 to -4 | -2 to -4 |
| return loss in / out, the 1270-1450 island | 6 / 4 dB | 6 / 5 dB | 11-16 / 8-11 (whole band) | 8-10 / 6-7 (whole band) |

- **The HI line gets flatter, not worse.** It now sits between two notches whose skirts tilt opposite ways: ripple
  0.12 dB in C and 0.24 dB in D, for 0.3 dB more loss.
- **The cost** is everything from about 1100 to 1300 MHz (-15 dB at 1270 MHz), and return loss of 4-6 dB at the
  island's edges.
- **One N016MD9S-shaped part is about 2 dB short over all of L2 + G2** (1215-1254 MHz, 39 MHz wide) on the worst
  board. GPS L2 alone (1215.6-1239.6 MHz) is covered. The full band needs a wider custom part or two in cascade.
- **Wait for docs/gnss_timing/FRONTEND.md's numbers before adding these.** They add 2 x 6.35 mm parts a row, 2 a channel
  in each of C and D.

## 5. Today's four rows, for comparison

The same machinery on today's bands, the best chain of each:
- H1: LC HP + LFCG-1525+ + N016MD9S;
- Lo1: LC ladder + LFCG-360+;
- L1 / L2: LC HP + B8666 + N016MD9S, or 2 x N016MD9S, + LFCG-1800+;
- W1: LC HP + 2 x N016MD9S + LFCG-1800+.

Today's LC rows are PATH_MODEL.md 10.1 (S1 on the planned board: nominal; worst of 224) and decision_scenarios.json.
Figures: `chains_hband.png`, `chains_lowband.png`, `chains_lband.png`, `chains_broad.png`.

| Row | Integrated chain: 1420 / band-edge loss, span | Its masks: nominal; worst | Today's LC | Verdict |
|---|---|---|---|---|
| High 320-1500 | H1: 1420 -4.0; 1450 -4.7; **1500 -10.7** | L1 27.9; 24.5 (15 asked); 2.5-3.7 GHz 58.7; 51.3 | 1420 -3.5; 1500 -5.2; L1 16.3; 10.9; 2.5-3.7 GHz 49.8; 45.9 | integrated wins L1 and the images, loses 1450-1500 MHz. No catalogue part has both, except RF360's B3470, which needs re-matching |
| Low 10-250 | Lo1: 250 -3.8 | 290 MHz-3 GHz 45.0; 40.0; **0.6-3 GHz 68.9; 63.8** | 250 -5.1 (layout); 290 MHz-3 GHz 44.4; 42.5 | the 290 MHz edge stays LC; the LTCC is cheap insurance at 0.6-3 GHz |
| L 650-1950 | L1: 1420 -3.9, ripple 0.29; 1450 -4.3; 1750 -5.1. L2: -4.6, 0.52; -5.5; -4.8 | GNSS L1 26.0; 23.5; L2 30.9; 27.2 | 1420 -6.7, ripple 1.4; 1450 -13.3; 1750 -9.7; GNSS 37.0; 27.3 | integrated far better next to GNSS |
| Broad 10-1875 | W1: 1420 -4.7, ripple 0.70; 1450 -5.7; 1750 -5.3 | GNSS 32.4; 29.3 | 1420 -6.7, ripple 2.6; 1450 -14.1; 1750 -11.2; GNSS 35.5; 23.1 | integrated better everywhere except image rejection (still >= 40 dB) |

Two findings from these runs carry over:
- **Two reflective low-pass filters back to back do not add.** LFCG-1800+ then LFCN-2000+ gained nothing at 2.54 GHz;
  1 mm between them forms a cavity. A second low-pass needs an absorptive or matched element between.
- **An LC tapped resonator does not rescue one notch part.** One N016MD9S plus one LC arm near 1.6 GHz gave 28.8 dB
  nominal but 17.8 dB on the worst board; the lands' sensitivity comes back. That is why C-4 uses a second B8666.

## 6. Sensitivities

**Grounding** (results.json `lg_sensitivity_alone`). This is the worst stop band above 2 GHz, chain alone, when every
LTCC part gets this much more common ground inductance than its test board.

| Chain | as measured | +0.05 nH | +0.10 nH |
|---|---|---|---|
| B-1, 2.5-3.7 GHz | 67.8 | 47 | 41 |
| C-4, 2.5-3.7 GHz | 44.0 | 37 | 33 |
| D-1, 2.5-3.7 GHz | 42.2 | 35 | 31 |

- A common lead is the worst way for that inductance to act. A part with 6 ground pads, each with its own via to In1
  0.21 mm below, should do no worse than Mini-Circuits' test board.
- The stub section and the switches add 2-6 dB of span rejection at 2.5-3.7 GHz.
- **Measure the stop band on the first board.** It is the one thing the integrated parts leave to the layout.

**Temperature.**
- In band, every chain changes at most 0.002-0.003 dB/C (median 0.0005-0.0016), set by the LTCC edges' -170 to
  -250 ppm/C and the B8666's -30.
- Over the zone's +-0.65 C that is about 0.002 dB at most.
- The 25 -> 65 C offset is at most 0.07-0.14 dB, at band edges. Every number here is at 65 C.
- The exceptions are the AVX organic parts. Their temperature behaviour is unknown, and a cavity ripple makes them
  sensitive to it.

**Part to part.**
- Each chain's in-band 95 % half-width is +-0.2-0.4 dB (median over the band), 0.5-0.8 dB at its worst frequency.
- Today's layout model gives +-0.3-0.8 dB median, but 11.5-16.9 dB at 1450 MHz in the L band and broadband
  (PATH_MODEL.md 10.3).
- The chains' spread comes mostly from the notch parts' assumed +-3 MHz / +-1.5 dB and the LTCC parts' 1 %. None of
  these is a published tolerance.

**Return loss.** The N016MD9S reflects in its stop band, so return loss near the notch is poor: 4-8 dB at the edges
next to GNSS (C-3, D-1), 8-20 dB elsewhere. The 10 dB pad at the jack isolates the antenna from these. The stub section
and the attenuator see them.

## 7. Pattern noise and the band plan

**Why the skirts matter now.** Long, sigma-delta noise-shaped patterns push their quantization noise just outside each
band's edges. The designed pattern holds it only about 20-25 dB below the in-band level. At the jack (0 dB attenuation)
that is about -70 to -75 dBm/MHz, against -48 to -50 dBm/MHz in band.

What the chains add 10 / 20 / 50 % beyond each outer edge (nominal; worst board):

| Throw | below the lower edge | above the upper edge |
|---|---|---|
| A 10-350 | 1 / 2 / 22 dB (9, 8, 5 MHz) | 13 (10) / 47 (41) / 49 (46) dB |
| B 200-1100 | 12 (10) / 47 (42) / 48 (47) | 16 (12) / 48 (37) / 50 (43) |
| C 900-1875 | 13 (10) / 50 (42) / 52 (49) | 6 (4) / 26 (20) / 56 (51) |
| D 200-1875 | 12 (10) / 42 (37) / 49 (48) | 6 (4) / 24 (18) / 56 (51) |

- **The LC edges** were refitted for these skirts at a cost of 0.3-0.5 dB at the edge. So a noise-shaped pattern's
  out-of-band hump 20 % beyond an edge comes down a further 37-50 dB.
- **Above 1875 MHz** (C, D) is the pattern's image region. Each line f has its image at 3750 - f, so the images of
  1750-1875 MHz land at 1875-2000 MHz and those of 1450 MHz at 2300 MHz. Shaped noise beyond 1875 MHz is indistinguishable
  from images. The LFCG gives 18-26 dB at 2.25 GHz and 51-56 dB at 2.8 GHz; AVX's LP0DA1880A7 gives 34 dB at 2.25 GHz.
- **A's lower edge at 10 MHz is soft** (the 650 nH high-pass). Shaped noise at 5-9 MHz would come down only 1-22 dB.
  The 0.5-1.7 MHz mask is met at 69 dB.

**What each plan serves** ([`band_plans.py`](band_plans.py), [`band_plans.json`](band_plans.json)). Each instrument of
sim/notch_parts/CONTEXT.md table A takes the row covering most of its band, then the least excess. Excess is the row's
pass band outside the instrument's band, where the pattern's 20-25 dB-down noise reaches the antenna during that
instrument's calibration.

![band plans](../../docs/images/integrated_filters/band_plans.png)

| | Today's rows | The chosen plan |
|---|---|---|
| instruments fully covered (of 40) | 39 (ALBATROS starts at 1.2 MHz) | 39 |
| median excess | 415 MHz | **290 MHz** |
| instruments with more than 1 GHz of excess | 5: MWA, SKA-Low, uGMRT B3, VLA P, GBT PF1 (none fits the low band or the high band, so they take the broadband row) | **0** |
| EoR and global-signal instruments below 250 MHz | 10-196 MHz of excess (low band) | 110-296 MHz (A reaches 350 MHz) |
| CHIME, HIRAX, MeerKAT UHF, SKA-Mid B1, PUMA | 430-730 MHz (high band; PUMA 665 through the broadband row) | 0-500 MHz (B) |
| L-band HI instruments (FAST, ASKAP, MeerKAT L, GBT L, uGMRT B5, VLA L, DSA-110) | 125-755 MHz (L band) | 100-505 MHz (C); ASKAP takes D, 575 |
| wideband instruments (DSA-2000, Parkes UWL and cryoPAF, GBT UWBR) | 50 MHz (L band from 650 MHz) | 500 MHz (D from 200 MHz) |

**How much it matters.** The excess noise is not seen by the instrument being calibrated. It reaches the antenna's
neighbours in frequency and on the site:
- MRO: EDGES, MWA, SKA-Low, ASKAP;
- Karoo: HERA, REACH, HIRAX, MeerKAT;
- DRAO: CHIME, CHORD;
- OVRO: OVRO-LWA, DSA-110, LEDA.

Example: calibrating MWA through today's broadband row puts -70 to -75 dBm/MHz (at 0 dB attenuation) across ASKAP's
700-1800 MHz. Throw A confines it to 10-350 MHz and takes 40-47 dB more off everything above 420 MHz.

At 1 km and 1 GHz, free-space loss is about 92 dB. So -70 dBm/MHz becomes roughly -160 dBm/MHz into an isotropic
antenna. That is 40 dB under a 50 K system's noise per MHz, but within reach of a long integration. The narrower
plan's benefit is real for co-located instruments observing at the same time, and small otherwise.

**The price of the chosen plan:**
- wideband instruments see 500 MHz of excess in D, against 50 in today's L band;
- the narrowest low-frequency instruments see 100 MHz more in A than in today's low band;
- B-1 has one GHz LC edge (section 3.3).

## 8. Consignment at JLCPCB (as of 2026-11-23)

**First, most of the LTCC parts are not consignment at all.** JLCPCB stocks genuine Mini-Circuits LFCN and LFCG
filters as Extended parts (codes in section 2), at $2-5 each in tens: LFCG-1800+ (50), LFCG-1575+ (100), LFCN-1450+
(430), LFCN-225+ (3,192), LFCN-320+ (459), LFCN-2000+ (107). They go on the board like any Extended part: about $3 a
part type on Economic, or $1.53 on Standard. Stocks of 15-60 are thin; reserve them with a parts pre-order before
ordering. Only the notch parts (N016MD9S, B8666) and any AVX part need sourcing.

### 8.1 Two routes for parts JLCPCB doesn't stock

| | Global Sourcing (JLCPCB buys for you) | Consigned parts (you ship them) |
|---|---|---|
| How | Parts Manager > Order Parts > Global Sourcing Parts. Search the MPN, pick a supplier, pay within an hour | Since 12 Aug 2026, "Overseas Component Consignment". Ship to JLCPCB's **Hong Kong** warehouse. Legally you sell the parts to JLCPCB, which resells them only to you |
| Suppliers | "such as Digikey, Mouser, Verical"; users also see Arrow and Future | anyone, including the maker direct (Knowles, Mini-Circuits) |
| Before shipping or buying | review 1-3 business days. Orders are cancelled if "the part is not supported for assembly" | declare per part: price, maker, HS code, origin, weight, application, purchase records. The price is reviewed within 2 business days. The shipment must be approved before dispatch |
| Lead time | purchasing "normally 9-20 business days" (another page says 9-15 days); users report 1-4 weeks | customs clearance 2-3 times a week. Users of the pre-August process report 2-3 extra weeks; there are no reports on the new process yet |
| Fees | no published service fee; users report a real markup (a $0.40 Digi-Key part cost $1.10). "Band-pass filters" may add 3-30 % customs duty. Shipping free unless oversize | handling 2 % of the declared value, minimum $10 a shipment. A duty and 13 % VAT deposit, refunded pro rata to the parts actually used. Storage free for 3 years; retrieval 30 %, minimum $30 |
| Quantity | **the supplier's MOQ and multiples**: one blog example bought 443 to use 10. Shortfalls of under 3 pieces are refunded, not replaced | what you send. Add spares for attrition: JLCPCB publishes no table; an old (2021) support answer asked +4 on a 5-board order |
| Afterwards | parts land in "My Parts Lib", storage free; pickup costs 30 % of value, minimum $30 | the same |

**Packages and parts not in JLCPCB's database.**
- JLCPCB places LGA and QFN. The pitch minimum is 0.40 mm on Economic and 0.35 mm on Standard. It X-rays leadless parts
  at $0.82-1.64 a board for small runs.
- Footprints must be IPC-7351B medium or low density.
- A part without a JLCPCB library footprint gets one from its engineers in about 48 hours. The order waits "Pending"
  until you confirm.
- "Confirm Parts Placement" ($0.45) is worth buying here. The 6.35 mm N016MD9S and the 10-pad B8666 have unusual pin
  maps.
- A part with no C-number must be submitted ("Or consign the part directly") and approved before you may ship it.
  Reviews take about 48 hours.
- ECCN-listed parts are returned or discarded; check each part's ECCN at Digi-Key.
- Loose parts are now accepted with a handling fee: $0.142 a piece, or $0.017 a pin.
- Cut-tape and label rules appear only in the logged-in consignment screen. Send continuous cut tape by courier, not
  airmail.

**Mixing them with JLCPCB stock.**
- One order may mix stock, pre-ordered, Global Sourcing and consigned parts on different BOM lines.
- For one part number, only (public stock + pre-order) or (Global Sourcing + consigned) can be combined. Consigned
  stock is used first.
- **Every sourced or consigned part must be "In Warehouse" before the PCB+PCBA order can be placed.** PCB and PCBA are
  ordered together, so fabrication waits for the slowest part.
- This board is two-sided (J1 and the heaters on the bottom), so it is a Standard PCBA order whatever the parts. No
  JLCPCB page restricts consigned or sourced parts to one side or one tier, apart from parts flagged "Standard only".

**JLCPCB's pages contradict each other.**
- The old consignment terms ("$85 for 1-50 part numbers") and the old "important note" page (agent fee $45/$85, Zhuhai
  address) are still live but superseded by the August 2026 Hong Kong process.
- Most help pages show "last updated Sep 09, 2026". The Wayback Machine shows the same text from April 2025 and
  September 2025, so that date is a bulk re-stamp, not a review.

### 8.2 In five lines

1. The Mini-Circuits LTCC parts: JLCPCB stock. Pre-order the thin stocks; no consignment.
2. N016MD9S (Knowles) and B8666 (RF360; Mouser): Global Sourcing if JLCPCB's screen offers them, else buy from the maker
   or Mouser and consign to Hong Kong. Have the price approved first; it takes 2 business days. Ship by courier on cut
   tape, with +4-5 spares a line.
3. Cost: the parts plus a markup (Global Sourcing) or 2 % handling, minimum $10, plus a refundable duty/VAT deposit
   (consigned), plus $1.53 a part type on Standard. Filters may draw 3-30 % duty.
4. Lead time: 2-5 weeks before the parts show "In Warehouse". The PCB+PCBA order can only be placed after that.
5. Order Confirm Parts Placement, and expect about 48 hours of footprint work for parts new to JLCPCB.

**Sources** (all read 2026-11-23; most JLCPCB pages display "Sep 09, 2026"; see the caution above):
- JLCPCB help:
  - [how-to-use-jlcpcb-global-sourcing-parts-service](https://jlcpcb.com/help/article/how-to-use-jlcpcb-global-sourcing-parts-service) (text as of Apr 2025)
  - [global-sourcing-parts-order-terms-conditions](https://jlcpcb.com/help/article/global-sourcing-parts-order-terms-conditions)
  - [pcba-parts-sourcing-instruction](https://jlcpcb.com/help/article/pcba-parts-sourcing-instruction)
  - [how-to-use-my-own-parts-for-pcb-assembly-order](https://jlcpcb.com/help/article/how-to-use-my-own-parts-for-pcb-assembly-order)
  - [component-matching-guidelines-for-pcba-orders](https://jlcpcb.com/help/article/component-matching-guidelines-for-pcba-orders)
  - [how-to-consign-parts-to-jlcpcb](https://jlcpcb.com/help/article/how-to-consign-parts-to-jlcpcb) (now the Overseas Component Consignment guide)
  - [how-to-consign-parts-to-jlcpcb-from-mainland-china](https://jlcpcb.com/help/article/how-to-consign-parts-to-jlcpcb-from-mainland-china)
  - [consignment-part-terms-conditions](https://jlcpcb.com/help/article/consignment-part-terms-conditions) (stale fees)
  - [important-note-before-you-consign-the-part-to-jlcpcb](https://jlcpcb.com/help/article/important-note-before-you-consign-the-part-to-jlcpcb) (stale, Sep 2025 content)
  - [cosigned-parts-vat-refund-guide](https://jlcpcb.com/help/article/cosigned-parts-vat-refund-guide)
  - [components-pickup-pricing](https://jlcpcb.com/help/article/components-pickup-pricing)
  - [pcb-assembly-price](https://jlcpcb.com/help/article/pcb-assembly-price) (updated Oct 22, 2026)
  - [terms-and-conditions-of-jlcpcb-assembly-service](https://jlcpcb.com/help/article/terms-and-conditions-of-jlcpcb-assembly-service)
  - [smt-service-lead-time-overview](https://jlcpcb.com/help/article/smt-service-lead-time-overview)
  - [how-to-confirm-the-production-file](https://jlcpcb.com/help/article/how-to-confirm-the-production-file) (Nov 10, 2026)
  - [how-do-i-place-a-pcba-order](https://jlcpcb.com/help/article/how-do-i-place-a-pcba-order)
- JLCPCB news, blog and capabilities:
  - [compliant overseas component consignment service](https://jlcpcb.com/news/jlcpcb-launches-compliant-overseas-component-consignment-service) (Aug 12, 2026)
  - [reduce PCB assembly cost](https://jlcpcb.com/blog/reduce-pcb-assembly-cost-prototype) (Oct 13, 2026)
  - [PCB assembly capabilities](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)
  - [ElectronicParts](https://jlcpcb.com/EDA/ElectronicParts)
- Wayback snapshots:
  - [how-to-consign, Jul 2026](https://web.archive.org/web/20260706224238/https://jlcpcb.com/help/article/how-to-consign-parts-to-jlcpcb)
  - [consignment terms, Oct 2025](https://web.archive.org/web/20251015122914/https://jlcpcb.com/help/article/consignment-part-terms-conditions)
- User reports:
  - [EEVblog, sourcing parts for assembly](https://www.eevblog.com/forum/projects/sourcing-parts-for-assembly-at-jlcpcb/) (Jun-Jul 2026)
  - [EEVblog, stuck with JLCPCB](https://www.eevblog.com/forum/manufacture/stuck-with-jlcpcb/) (Feb 2026)
  - [EEVblog, parts consignment](https://www.eevblog.com/forum/manufacture/parts-consignment-to-jlcpcb/) (May 2024)
  - [Contextual Electronics forum](https://forum.contextualelectronics.com/t/alternatives-to-jlcpcb-lcsc/3589?page=2) (Jun 2024)
  - [techoverflow, which distributors](https://techoverflow.net/2024/04/09/which-distributors-can-jlcpcb-source-components-from) (Apr 2024)
- Vendors:
  - Mini-Circuits data sheets `https://www.minicircuits.com/pdfs/<model>.pdf`, S-parameters `https://www.minicircuits.com/pages/s-params/<model>_S2P.zip`, prices on `https://www.minicircuits.com/WebStore/dashboard.html?model=<model>`
  - Kyocera AVX [MLO low-pass](http://datasheets.kyocera-avx.com/AVX-MLO_LP-Filters.pdf), [MLO high-pass](http://datasheets.kyocera-avx.com/AVX-MLO_HP-Filters.pdf), [LP2816](https://datasheets.kyocera-avx.com/AVX-LP2816HPF.pdf), [LP0805H](http://datasheets.kyocera-avx.com/AVX-LP0805HP.pdf), S-parameters under `https://www.kyocera-avx.com/download/software/MLO/Filters/` and `.../software/LP.zip`
  - [Knowles DLI RF filters](https://info.knowlescapacitors.com/hubfs/KNO-RF-Filters.pdf)
  - [Johanson low-pass](https://www.johansontechnology.com/low-pass-filters)
  - [Marki SMT catalogue](https://markimicrowave.com/assets/dda79924-1f0e-4412-9562-2dc6d41869ba/MM_Catalog_SMT_Die_9-2026.pdf)
  - [Digi-Key LFCG-1800+](https://www.digikey.com.mx/en/products/detail/mini-circuits/LFCG-1800/13927008) (snippet only)


## 9. Recommendation

| Throw | Build | Why | Before committing |
|---|---|---|---|
| A 10-350 | **A-1**: 15-part LC ladder (2 x 650 nH high-pass, 7th-order elliptic low-pass) + LFCG-360+ | 43 dB at 420 MHz-3.7 GHz on every board, 1.98 dB mean loss; all JLCPCB stock | reserve LFCG-360+ (28 in stock), or use A-2's LFCN-490+ (171) for 3 dB less margin |
| B 200-1100 | **B-1**: LC elliptic high-pass + LC elliptic low-pass + LFCG-1200+ | no notch part needed (GNSS >= 40 dB); 2.41 dB mean loss; steep skirts | its 1.1-1.3 GHz LC edge: 32 dB at 1300 MHz on the worst board. VNA it on the first board, or ask 40 dB from 1350 MHz |
| C 900-1875 | **C-4**: LC elliptic high-pass + B8666 + N016MD9S + B8666 + LFCG-1800+ | GNSS >= 28.2 dB on every board including tolerance and tempco; HI at -4.4 dB with 0.34 dB of tilt | the B8666 is unspecified at 1606-1610 MHz and both notch parts are typical curves: get RF360's S3P and the B8666's ANT-CELL limit, Knowles' S2P, and samples |
| D 200-1875 | **D-1**: LC elliptic high-pass + 2 x N016MD9S + LFCG-1800+ | GNSS >= 28.1 dB; HI at -4.8 dB with 0.67 dB of smooth tilt | as C. For a flatter HI band, a custom notch (<= 0.1 dB over 1400-1430 MHz) |
| C, D if L2/L5 must go | add a ceramic L5 notch (NIC 524-334 class) and an L2/G2 notch (Knowles N012ME9S class, or custom for the full 39 MHz) | HI ripple falls to 0.12-0.24 dB | wait for docs/gnss_timing/FRONTEND.md's numbers |

**Layout consequences:**
- C and D each carry 1-2 N016MD9S (6.35 mm square). Their chains are about 28-30 mm long against 16-19 mm for today's
  ladders. The planned board's 33.5 mm switch spacing gives 32-35 mm rows.
- Every LTCC part wants Mini-Circuits' footprint with a via at each ground pad.

**What changes against today's LC rows:**
- The GHz edges no longer depend on lands, pads or etch.
- The HI line sits 2 dB higher, and flatter, in C and D than in today's L band and broadband.
- Image rejection at 2.5-3.7 GHz is 3-16 dB lower, but meets every mask.
- 28 fewer parts a channel; 6 N016MD9S and 4 B8666 a board to consign.

## Files

- `<model>/`: each part's .s2p files as the vendor ships them.
  - Mini-Circuits: `_Plus25degC` / `_Minus55degC` / `_Plus100degC` or `_Plus125degC`, or `_UNIT 1` / `_UNIT 2`.
  - The AVX organic (MLO) zips: also their footprint DXF and PDF.
  - These are vendor data. Like the data sheets in datasheets/, they should probably be git-ignored rather than
    committed; that is Jason's call. chains.py reads them as numbers only.
- [`chains.py`](chains.py), [`results.json`](results.json): the cascades, fits, Monte Carlo, sensitivities and skirts.
  - `--band A,B,...` reruns only those (the rest is kept).
  - `--plot` redraws the figures from build/integrated_filters_curves.npz.
- [`band_plans.py`](band_plans.py), [`band_plans.json`](band_plans.json): today's rows against the chosen plan,
  instrument by instrument.
- `docs/images/integrated_filters/`:
  - the chosen plan: `chains_A.png`, `chains_B.png`, `chains_C.png`, `chains_D.png`, and the L2/L5 variant
    `chains_L25.png`;
  - today's rows: `chains_hband.png`, `chains_lowband.png`, `chains_lband.png`, `chains_broad.png`;
  - `band_plans.png` and `ltcc_edge_tempco.png`.
