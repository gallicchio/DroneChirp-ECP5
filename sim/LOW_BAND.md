# The switched low band, 10-250 MHz

> Superseded (2026-11-22) by [FILTER_BANK.md](FILTER_BANK.md): four paths between two ADRF5040 SP4Ts. This
> document is the PE4259 version, kept for comparison.

Jason's decision (2026-11-22): each channel gets a second filter for the global 21-cm and low-frequency
experiments, ALBATROS (1.2-125 MHz, its science below 30 MHz), MIST (25-105), PRIZM (30-200), EDGES (50-200),
REACH (50-170) and SARAS (43-88). Two pSemi PE4259 SPDT switches per channel choose between it and the
300-1500 MHz filter. The low band runs from 10 MHz, the PE4259's rated minimum, to 250 MHz.

Numbers come from [`filters_lb.py`](filters_lb.py) (both filters through both switches, Monte Carlo,
temperature, interaction), which writes `build/filter_lb_design.json` and `build/filter_hb_switched.json`,
and from [`bias_lb.py`](bias_lb.py) (output feed, DC blocks, budget.py's loopback and level checks across
10 MHz-1.5 GHz, levels at the jack), which writes `build/bias_lb.json`. Nothing here is measured yet.

```
balun pin 1 -> SW1 RFC     SW1 RF(hb) -> high-band ladder (filters.py's C1 ... C12) -> SW2 RF(hb)
                           SW1 RF(lb) -> low-band ladder (below)                    -> SW2 RF(lb)
SW2 RFC -> the 4 printed stubs (shared, unchanged) -> 470 ohm detector tap -> PE43711 -> 10 dB pad -> ESD -> SMA
```

## Summary

| | |
|---|---|
| Low band, through both switches and the stubs | -2.7 dB worst 10-250 MHz (-1.5 at 10 MHz, -2.7 at 250 MHz); mean 1.18 dB; return loss >= 11.3 dB |
| Its rejection | 86 dB at 1.7 MHz, 62 dB at 1.7-3 MHz; 43.3 dB at 290-300 MHz; >= 43.3 dB 290 MHz-3 GHz; >= 48.1 dB 3-8 GHz |
| Its Monte Carlo worst (400 boards) | pass -3.1 dB (at 250 MHz); >= 40 dB from 291 MHz to 3 GHz on every board, at 290 MHz on 90 % (worst 37.3 dB); 41.9 dB at 300-1500 MHz |
| High band through the switches | refitted: -3.2 dB worst 320-1450 MHz, mean 1.85 dB, L1 14.9 dB, 2.5-3.7 GHz 50.7 dB, 4.3-5.7 GHz 64.7 dB (filters.py: -1.8, L1 -16.2, -51.9, -49.1) |
| Each path's effect on the other | ripple 5e-04 dB in either pass band; the high path sets a -49 dB floor under the low band's stop band |
| Output feed | 100 nH + (330 nH // 680 ohm) + (10 uH // 680 ohm): >= 414 ohm 10 MHz-1.5 GHz at every corner, no dips; node within 0.22 dB of budget.py's |
| DC blocks | 10 nF C0G 0402 |
| Level at the jack, low band, 0 dB | -15.2 dBm typical, -17.7 dBm worst part (high band through the switches: -16.4 / -18.9) |
| PE4259 control | CTRL high: RFC-RF1; CTRL low: RFC-RF2 (VDD 1.8-3.3 V, 9 uA) |

![S21 of both paths through the switches](low_band_s21.png)

*Top: the whole chain, 0.5 MHz-8 GHz, with the low band selected (blue) and the high band selected
(orange), the high band as filters.py fitted it without switches (grey), and what the high-band path adds
to the low band (green, dotted). Dash-dotted lines are the low band's masks. Bottom: both pass bands.*

## 1. The PE4259

**Source.** pSemi publishes de-embedded S-parameters for the part (`PE4259_de_embed_S2P.zip` on its product page,
100 kHz-6 GHz). `filters_lb.py` uses them directly as the switch model, and fetches them into
`datasheets/pe4259_sparams/`, which git ignores. The zip has three 2-ports: RFC-RF1, RFC-RF2 and RF1-RF2. The one
entry it lacks, RFC to the off port, comes from the data sheet's figure 5. The pieced-together 3-port is slightly
active above 1 GHz, so it is scaled back to passive there. That costs 0.03-0.05 dB of insertion loss at 1-2 GHz and
at most 0.17 dB above, so the model is slightly pessimistic.

| | 10 MHz | 100 MHz | 250 MHz | 500 MHz | 1 GHz | 1.5 GHz | 2 GHz | 3 GHz | 6 GHz |
|---|---|---|---|---|---|---|---|---|---|
| insertion loss (S2P) | 0.28 | 0.28 | 0.28 | 0.30 | 0.32 | 0.38 | 0.49 | 1.05 | 10.2 |
| return loss, RFC (S2P, no tuning C) | 30 | 30 | 30 | 28 | 23 | 19 | 16 | 11 | 7 |
| isolation RFC to off port (DS fig. 5) | 72 | 57 | 46 | 37.5 | 30 (29 min) | 25.5 | 21 (19 min) | 14 | - |
| isolation RF1 to RF2 (S2P) | 90 | 71 | 59 | 48 | 36 | 29 | 24 | 16.5 | 6.4 |

All figures are dB. The data-sheet limits (25 C, VDD 3 V) are 0.45 dB maximum insertion loss at 1 GHz and 0.60 dB
at 2 GHz. Its return loss figures (21 dB minimum at 1 GHz) are measured with a 0.25 pF "tuning capacitor" at RFC,
which note 2 says the board must add to reach them. The de-embedded data do without it. Insertion loss moves
0.07 dB from -40 to 85 C (figure 4).

**The off port is a short, not an open.** RF1-RF2's S22, the off port, reads 0.79 at 180 degrees: about 6 ohm plus
1 nH to ground. The PE4259 has shunt FETs on its arms, so the unselected filter sits between two 6 ohm
terminations. This matters below (section 4). An earlier lumped model that left the off port open predicted a
-38 dB leak resonance at 1.28 GHz through the unterminated high-band ladder. The measured off port damps it.

**Control (data sheet table 5, single-pin mode).**
- Pin 6 is VDD: 1.8-3.3 V (3.0 typical), absolute maximum 4.0 V. IDD is 9 uA typical and 20 uA maximum.
- Pin 4 is CTRL: high (>= 0.7 VDD) connects **RFC to RF1**; low (<= 0.3 VDD) connects **RFC to RF2**.
- CTRL must stay within VDD + 0.3 V.
- Switching takes 1.5 us, at most 25 kHz.

In complementary mode, pin 6 instead takes CTRL-bar (table 6). The schematic as now drawn (gen/sch_signal.py) meets
all of this: VDD on +2V5_CML, BAND and BAND-bar from a 74LVC2G14 on +2V5_CML, and a 100 k pull-up holding the high
band until the firmware runs. The two arms are mirror images in the S-parameters (RFC-RF1 and RFC-RF2 agree within
0.01 dB), so which port carries which band is free for the layout to choose.

**Linearity at our levels.** The whole 1-bit spectrum reaches SW1: about -0.8 dBm (typical part: budget.py's
-0.3 dBm into the balun, less the balun's 0.5 dB). SW2 sees 1.5-3 dB less. The data sheet gives:
- P1dB 31.5 dBm minimum at 2.3-3.3 V, so we are 32 dB below it;
- input IP3 55 dBm (1 GHz, 3 V), which puts third-order products about 2 x (55 + 0.8) = 112 dB under the signal;
- no harmonic figures. A cubic nonlinearity puts the third harmonic about 9.5 dB under its two-tone product: about
  -121 dBc (an estimate).

Note 1 says linearity "begins to degrade below 10 MHz". The low-band pattern has 0.25 % of its power there.
Nothing the switches add comes near the pattern's own out-of-band spectrum.

**DC at the RF ports.** The data sheet says (pin table, note): "RF pins 1, 3, and 5 must be DC blocked with an
external series capacitor or held at 0 VDC". Every port qualifies as drawn, and **no series block needs adding**.

| Port | Its DC path | Verdict |
|---|---|---|
| SW1 RFC (balun pin 1) | The ETC1-1-13 is a transmission-line balun. In MACOM's functional schematic one conductor runs pin 1 to pin 5 and the other pin 2 to pin 3, so the grounded pins 2/4 hold **pin 3** (Q's side), not pin 1. Pin 1 connects through its conductor to pin 5 and Q-bar's series DC block. | Floating behind an external series capacitor: allowed. The schematic note "the balun's winding holds SW1's common port" should read "Q-bar's DC block isolates it". A 10 k bleed to ground here (0.02 dB) would hold it at 0 V if wanted. A meter across pins 1-2 of a loose part settles the winding question. |
| SW1 high-band port | the high-band ladder's series C1 | blocked |
| SW2 high-band port | L11, L9, L7 back to the series C5; every shunt part there is a capacitor | floating behind C5: blocked |
| SW1 low-band port | the low-band ladder's series C1 | blocked |
| SW2 low-band port | L12, L10, L8, L6 back to the series C5; the shunt resonators all end in capacitors | floating behind C5: blocked |
| SW2 RFC | the stubs are open, then 470 ohm to node T and 49.9 ohm to ground (520 ohm in all) | held at 0 V, as the PE43711's RF1 on the same node also needs |

## 2. The low-band filter

**Topology.** The high-pass is filters.py's: 5th order, series C and shunt L, its corner near 9 MHz. The low-pass is
a 7th-order elliptic in its **minimum-capacitor** form: series L, and shunt series-L-C resonators at the three
zeros. The minimum-inductor form that filters.py uses was fitted first. Its trap capacitors come out at 8-13 pF here,
and above 2 GHz they and the shunt capacitors' mounted inductance form a high-pass: 3-8 GHz came back at -5 dB. In
this form the series inductors are a few tenths of a pF above their self-resonance, and the resonators' capacitors
reach the line only through their inductors.

The fit:
- **Masks:** filters.py's least squares with the parts' parasitics, through both switches, the lines and the shared
  stubs (whose 3.7 pF the fit absorbs). The targets were 10-240 MHz >= -1.3 dB, 240-250 MHz >= -2.5 dB, return
  loss >= 12 dB, 0.5-1.7 MHz <= -45 dB, 1.7-3 MHz <= -35 dB, 290 MHz-3 GHz <= -47 dB and 3-8 GHz <= -30 dB.
- **Board corners:** the stop bands above 290 MHz were also fitted at two board corners (pads x1.3 with vias x1.5,
  and x0.7 with x0.7). A first fit without them had 2 GHz spikes in its Monte Carlo.
- **Snapping:** values were snapped to JLCPCB codes with >= 1000 in stock (`build/filter_lb_values.json`) and
  refined over neighbouring values.

**Parts and their models.**
- **High-pass shunt L:** LQW18CN (0603, thick wire, 0.52 ohm at 650 nH, +-5 %). The LQW18AN of the same value has
  5-7 ohm, a Q of about 4 at 10 MHz. Its +-5 % matters little: the corner sits a decade above the 1.7 MHz mask.
- **Low-pass inductors:** LQW18AN (0603, +-2 %, Cp 0.085 pF from Murata's minimum self-resonances, Q 34 minimum at
  150 MHz).
- **Capacitors:** C0G 0402, GJM below 10 pF and GRM from 10 pF. The high-pass needs 160-270 pF, beyond the GJM range.

| # | Element | Value | Tolerance | Part | LCSC | Stock | Size |
|---|---|---|---|---|---|---|---|
| 1 | C1, series | 220 pF | +-5 % | GRM1555C1H221JA01D | C71693 | 1,242,302 | 0402 |
| 2 | L2, shunt | 650 nH | +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 |
| 3 | C3, series | 160 pF | +-5 % | GRM1555C1H161JA01D | C3011653 | 2,852 | 0402 |
| 4 | L4, shunt | 650 nH | +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 |
| 5 | C5, series | 270 pF | +-1 % | GRM1555C1H271FA01D | C161545 | 5,355 | 0402 |
| 6 | L6, series | 23 nH | +-2 % | LQW18AN23NG8ZD | C2042891 | 3,860 | 0603 |
| 7 | L7, shunt resonator L, line side | 56 nH | +-2 % | LQW18AN56NG00D | C98079 | 16,669 | 0603 |
| 8 | C7, shunt resonator C, to ground | 5.1 pF | +-0.05 pF | GJM1555C1H5R1WB01D | C437506 | 17,010 | 0402 |
| 9 | L8, series | 47 nH | +-2 % | LQW18AN47NG00D | C98076 | 32,047 | 0603 |
| 10 | L9, shunt resonator, L | 24 nH | +-2 % | LQW18AN24NG8ZD | C2042491 | 8,000 | 0603 |
| 11 | C9, shunt resonator, C | 9.6 pF | +-0.1 pF | GJM1555C1H9R6BB01D | C2202329 | 8,532 | 0402 |
| 12 | L10, series | 58 nH | +-2 % | LQW18AN58NG80D | C2050377 | 2,784 | 0603 |
| 13 | L11, shunt resonator, L | 9.5 nH | +-2 % | LQW18AN9N5G80D | C7522230 | 3,027 | 0603 |
| 14 | C11, shunt resonator, C | 12 pF | +-2 % | GRM1555C1H120GA01D | C161527 | 8,883 | 0402 |
| 15 | L12, series | 47 nH | +-2 % | LQW18AN47NG00D | C98076 | 32,047 | 0603 |

**Performance**, through SW1, the ladder, SW2 and the stubs (dB):

| | nominal | Monte Carlo worst (400 boards) |
|---|---|---|
| 10-250 MHz, worst (at the 250 MHz edge) | -2.7 | -3.1 |
| 10-11 MHz (the high-pass edge) | -1.5 | -1.8 |
| 240-250 MHz | -2.7 | -3.1 |
| return loss, input (dB, 10-250 MHz) | 11.3 | 10.6 |
| return loss, output | 11.0 | 10.6 |
| at 1.7 MHz (top of AM broadcast; 30 asked) | -85.7 | -84.5 |
| 0.5-1.7 MHz, worst | -85.7 | -84.5 |
| 1.7-3 MHz | -62.4 | -61.0 |
| 3-5 MHz | -37.5 | -36.0 |
| 290-300 MHz (40 asked) | -43.3 | -37.3 |
| 300-1500 MHz (the high band) | -46.2 | -41.9 |
| 290 MHz-3 GHz | -43.3 | -37.3 |
| 3-8 GHz (no mask; stubs shared) | -48.1 | -34.6 |

The Monte Carlo varies every tolerance, the pads by +-30 %, the vias by x0.7-1.5, er from 4.2 to 4.7, and each switch by +-0.05 dB and +-1 deg on its on path and +-3 dB on its isolations. The high-band ladder varies with it.

**At the 290 MHz corner.** Every one of the 400 boards has >= 40 dB from 291 MHz to 3 GHz. At 290 MHz itself 90 %
do (median 43.1 dB, worst 37.3 dB): the asked 290 MHz sits on the elliptic's skirt, and the parts' +-1-2 % move
it by a few MHz. 10-240 MHz is -2.07 dB worst nominally and -2.22 dB worst over the Monte Carlo.

Mean in-band loss is **1.18 dB**, 0.56 of it the two switches. **Per degree C of every part:** 0.076 deg and 0.0017 dB across 10-250 MHz, plus 0.0011 dB for the two switches (the data sheet's -40 to 85 C spread). Over the zone's +-1.5 C that is under 0.1 deg and 0.004 dB.

## 3. The high band through the switches

With filters.py's values and the stubs moved behind SW2, the high band lost 3.4 dB of its pass band and 1.4 dB
of return loss. The causes are the two switches' 0.3-0.4 dB each, their reactance, and the stubs' 3.7 pF now
2.5 mm and a switch away from C12. `filters_lb.py` therefore refits filters.py's ladder with the same masks, bounds
and stock rules, with the switches, lines and moved stubs in the loop. It writes the result to
`build/filter_hb_switched.json` in filter_design.json's format, for comparison. Nine values move: L2 18 -> 16 nH, C3 7 -> 7.5 pF, L4 12 -> 11 nH, C5 13 -> 18 pF, L7 4 -> 3.7 nH, C7 1 -> 1.4 pF, C9 3.7 -> 3.6 pF, C10 3.7 -> 3.5 pF, L11 3.4 -> 2.8 nH.

| dB | filters.py (no switches) | its values, switched | refitted, switched | refitted, switched, MC worst | filters.py MC worst |
|---|---|---|---|---|---|
| 320-1450 MHz (>= -1 dB asked) | -1.8 | -5.1 | -3.2 | -3.7 | -2.4 |
| 1450-1500 MHz | -3.9 | -8.0 | -4.6 | -6.4 | -6.7 |
| GPS L1 +-12 MHz (15 asked) | -16.2 | -19.6 | -14.9 | -10.6 | -11.8 |
| 2.5-3.7 GHz (50 asked) | -51.9 | -54.5 | -50.7 | -46.6 | -48.3 |
| 4.3-5.7 GHz (50 asked) | -49.1 | -53.5 | -64.7 | -36.1 | -24.3 |
| 6.5-8 GHz | -41.3 | -51.4 | -54.2 | -19.0 | -31.7 |
| 50-200 MHz (20 asked) | -19.7 | -20.5 | -19.9 | -19.2 | -19.1 |
| return loss, 320-1480 MHz (10 asked) | 9.1 | 7.7 | 10.1 | 9.3 | 8.6 |

Mean in-band loss through the switches is 1.85 dB. Per degree C of every part: 0.108 deg and 0.0050 dB (filters.py: 0.114 and 0.0084).

Above 6 GHz the switch is held at its 6 GHz data, where it is already 10 dB down, so the 6.5-8 GHz figures are an
extrapolation. The Monte Carlo's worst at 6.5-8 GHz comes from the laminate's permittivity moving the stubs: with
er alone, the worst is -27.9 dB. filters.py had the same sensitivity, at -31.7 dB worst.

## 4. What each path does to the other

The circuit is evaluated twice: with the unselected ladder in place, and with it removed (its switch ports left
open). The difference is everything the other path does: the leak around it through both switches' isolation,
and its loading of the common nodes.

| | measured isolation | isolation 10 dB worse |
|---|---|---|
| low band selected: largest change in its 10-250 MHz pass band | 5.2e-04 dB, 1.7e-03 deg | 5.2e-03 dB, 1.7e-02 deg |
| high band selected: largest change in 320-1480 MHz | 2.8e-04 dB | 2.7e-03 dB |
| low band selected: the high-band path's contribution, worst in 300-1500 MHz | -49.1 dB | -29.4 dB |
| ... at 100 MHz | -123.6 dB | -103.6 dB |
| ... at 250 MHz | -86.3 dB | -66.3 dB |
| ... at 500 MHz | -69.9 dB | -50.0 dB |
| ... at 1000 MHz | -58.8 dB | -38.9 dB |
| ... at 1500 MHz | -51.4 dB | -31.8 dB |
| ... at 2500 MHz | -72.8 dB | -54.9 dB |
| high band selected: the low-band path's contribution, worst in 50-200 MHz (its stop band, 20 asked) | -100.9 dB | -80.9 dB |

The measured isolation leaves both pass bands untouched, with ripple in the 1e-3 dB range. The only visible effect
is a floor under the low band's stop band where the high-band ladder passes: SW1's isolation, the ladder and SW2's
isolation in series. Even 10 dB worse isolation leaves the low band's ripple at 0.006 dB. That pessimistic case
does pull the low-band stop-band floor at 1-1.5 GHz to about -30 dB.

The board, not the switch, is then the risk. The two ladders run side by side between the same two switches.
For the low band's 40 dB at 300-1500 MHz to hold, their coupling must stay below about -50 dB: keep them on
opposite sides of a via fence, and keep the high-band ladder's output away from SW2's low-band port.

## 5. The flip-flops' output feed and the DC blocks

**The feed.** Today each output's DC path is 100 nH, which is 6.3 ohm at 10 MHz. In the low band that pulls the
node 8.2 dB down at 10 MHz and 3.2 dB at 20 MHz, and leaves the worst loopback at 87 mVppd, under the GTP's
150 mVppd. `bias_lb.py` searched two- and three-stage strings of stocked chokes with Basic or Preferred damping
resistors. It scored each by its worst |Z| over every corner: each part at both ends of its tolerance, and each
self-capacitance at 0.5 and 1.4 times its data-sheet bound, with 0.15 pF of pads at each junction.

| Stage (output first) | Part | Why |
|---|---|---|
| 1 | LQW18ANR10G00D, 100 nH +-2 % (already fitted) | keeps 300 MHz-1.5 GHz as it was; SRF >= 1.8 GHz, 0.07-0.085 pF |
| 2 | LQW18ANR33G00D, 330 nH +-2 %, across 680 ohm | covers 80-400 MHz; the 680 ohm damps stage 1's resonance with stage 2's capacitance |
| 3 | LQH2MCN100K02L, 10 uH +-10 % (0806), across 680 ohm | 630 ohm at 10 MHz; SRF >= 48 MHz (<= 1.1 pF); the 680 ohm damps its capacitance's resonance with stages 1-2 |

The best two-stage string (100 nH + 10 uH across 220 ohm) reaches only 174 ohm worst-case. The best three-stage
string with an LQW18CNR47J in the middle (0.45 ohm instead of 5.5) reaches 325 ohm worst-case: use it if the
120 mV of DC drop below matters.

| | today (100 nH, 1 nF) | new feed, 10 nF C0G blocks |
|---|---|---|
| feed \|Z\|, 10 MHz-1.5 GHz (nominal) | 6 ohm at 10 MHz | 484 ohm minimum (at 10 MHz); 525-700 ohm from 20 MHz to 1 GHz; 3.5 k at 1.5 GHz |
| feed \|Z\|, worst corner | | **414 ohm**; no dips (two shallow local minima, 524 ohm at 209 MHz and 564 ohm at 801 MHz) |
| into the balun against budget.py's flat node | -8.2 to 0 dB | -0.22 to -0.01 dB |
| into the balun, min / typ part | -11.0 to -2.8 / -8.5 to -0.3 dBm | -3.0 to -2.8 / -0.5 to -0.3 dBm |
| loopback, worst part after 1.5 dB of line | **87 mVppd at 10 MHz (0.58 x 150)** | **185 mVppd at 204 MHz (1.23 x 150)** |
| DC | 0.68 ohm | 7.4 ohm: 118 mV at the 16 mA peak (59 mV average); the output then swings around VCC - 0.06 V, well above the VCC - 0.4 V low level that the data sheet's own 50 ohm load gives |

**The loopback check.** budget.py asks the worst part to reach 1.25 x the receiver's 150 mVppd. With an ideal feed
it gave 1.265 x, a margin of 0.1 dB. A real feed at 400-700 ohm takes 0.2 dB, so the strict check reads 1.23 x:
still 23 % over the receiver's minimum. Two ways to restore it:
- a **20 ohm loopback tap** (0402WGF200JTCE, C25089, 355,490 in stock) instead of 22 ohm, which gives 189 mVppd =
  1.26 x and costs 0.05 dB into the balun;
- accepting 1.23 x.

Long runs are not a problem for the loopback. The low-band pattern's longest run is 59 bits; the GTP receiver
takes 512 (DS187, RXRL). Train the eye search on the high-band pattern or a PRBS anyway, since the low-band
pattern's edges are sparse.

**The DC blocks.** These are the 1 nF C0G between each output and the balun, which the schematic labels "C 1nF C0G".
At 10 MHz 1 nF is 16 ohm in a 55 ohm loop. Use **10 nF C0G, 0402: GRM1555C1H103JE01D (C22400107, 36,500 in stock)**.
That is 1.6 ohm at 10 MHz: 0.004 dB and 1.7 degrees against a 47-100 nF block, and stable to 30 ppm/C. Its ESL is the
1 nF part's, so 300 MHz-3 GHz does not move.
- **C0G against X7R.** Stocked C0G stops at 10 nF in 0402/0603. 22 and 33 nF C0G exist only in 0805
  (GRM21B5C1H223JA01L, C2012C0G1H333J). X7R 100 nF (CL05B104KO5NNNC, C1525, Basic) would also work: its +-15 %
  over temperature and its loss at 2.5 V bias act on a 0.16 ohm reactance, and bias_lb.py shows the 10 nF C0G and
  80 nF X7R cases identical to 0.01 dB.
- **Why C0G.** It keeps a part that is temperature-stable and not piezoelectric (a drone vibrates) in series with
  the signal, at no cost.
- **The supply end.** The feed's cold end wants a local 100 nF X7R (C1525) to ground at the junction of the two
  legs' 10 uH. The legs' currents are complementary, so that node carries little AC.

## 6. The LTC5582 below 40 MHz

History: the LTC5582 was the pod's rev A detector. The pod's rev B and the ECP5 board fit the ADL5904, which is
specified at 10 MHz.

What the data sheet says:
- Its frequency range is "40 MHz to 10 GHz". Note 5 adds: "Operation over a wider frequency range is possible with
  reduced performance. Consult the factory."
- It specifies nothing below 450 MHz: the first column of its electrical table. The 100 MHz figures it gives are
  only transient times.
- Its input impedance table starts at 40 MHz (220 - j63 ohm single-ended), and its slope and intercept plots start
  near 0.45 GHz.
- **Accuracy at 10-40 MHz: unspecified.**

What the board controls:
- **Input coupling.** The inputs see 200 ohm to DEC each. The present 1 nF on IN+ and IN- is 16 ohm at 10 MHz: 0.03 dB
  and a 0.8 MHz corner. Use **10 nF C0G (C22400107)** on both, to put that below 0.1 MHz.
- **DEC.** DEC carries only 50 pF on the chip. With a single-ended drive, the input's common mode is decoupled only
  above roughly 16-32 MHz (100-200 ohm against 50 pF). Fit **10 nF C0G from DEC to ground**, which the data sheet allows ("floating
  or connected to ground via an AC-decoupling capacitor"), to take that below 1 MHz.
- **FLTR.** The present 100 nF to VCC stays (>= 8 nF required). With the internal 1.2 k it corners at 1.3 kHz, about
  84 dB under the 20 MHz ripple a 10 MHz carrier leaves, and 54 dB under the pattern's 625 kHz period.

**The plain answer.** With these values, nothing on the board limits the detector above about 1 MHz. Whether the
chip's own RMS cell keeps its 29.5 mV/dB slope and its intercept at 10-40 MHz is not published. It may read low or
noisy there, and no one can say by how much without a measurement. The detector is a drift monitor, calibrated in
each band against the lab run, so a fixed offset at 10-40 MHz would not matter, but its temperature coefficient
there is unknown too.

What to do:
- Measure it on the first board: CW at -24 dBm at 10, 20, 40 and 100 MHz, at two zone temperatures.
- If a specified part is wanted, the AD8362 (TruPwr RMS, 50 Hz-3.8 GHz, 1,130 at JLCPCB, 5 V supply) covers both
  bands; the LTC5587 (10 MHz-6 GHz) is not stocked.

## 7. Levels

This is budget.py's section 3. For the filter it uses each band's mean in-band loss through both switches and the
stubs (filters_lb.py), and the feed's mean effect from bias_lb.py. For the low band it uses a 6000-bit pattern
designed for 10-250 MHz by onebit_spectra.design(), with no GPS notches: 82.9 % of its power in 10-250 MHz (the high band's pattern has 69.5 % in 300-1500 MHz), 385 lines, 3.8 dB of ripple across them, longest run 59 bits.

| | filter + switches + stubs, mean | in band | jack, 0 dB (min / typ part) | jack, 31.75 dB | detector (min / typ) |
|---|---|---|---|---|---|
| high band, budget.py today (filter 1.2 dB estimate) | 1.20 dB | 69.5 % | -18.3 / -15.8 dBm | -50.0 / -47.5 dBm | -26.3 / -23.8 dBm |
| high band through the switches | 1.85 dB | 69.5 % | -18.9 / -16.4 dBm | -50.7 / -48.2 dBm | -26.9 / -24.4 dBm |
| **low band** | 1.18 dB | 82.9 % | -17.7 / -15.2 dBm | -49.4 / -46.9 dBm | -25.7 / -23.2 dBm |

Per line, typical part at 0 dB: low band -41.0 dBm (385 lines), high band -49.2 dBm (1921 lines).

**What changes in the pad and the attenuator: nothing.**
- The PE43711 is rated 9 kHz-6 GHz, with 1.3 dB typical loss and +-(0.15 + 1.5 % of setting) accuracy from 9 kHz to
  2.2 GHz. Its derating below 48 MHz (figure 5) concerns +20 dBm-class inputs, not -5 dBm.
- The 10 dB pad is resistive and flat. It matters more in the low band than in the high: below 30-50 MHz most
  antennas are badly matched (the BicoLOG 30100 starts at 30 MHz), and the pad keeps the low-pass's load within
  20 dB of 50 ohm whatever the antenna does.
- The same attenuator setting gives a line 8.2 dB stronger in the low band than in the high, because the
  same power is spread over 385 lines instead of 1921.

## 8. Parts, per channel

New or changed parts only. LCSC codes and stock are from JLCPCB on 2026-11-22. Two channels double every count.

| Role (each channel) | Value | Part | LCSC | Stock | Package | Qty |
|---|---|---|---|---|---|---|
| SW1, SW2: band switches | SPDT 10 MHz-3 GHz | pSemi PE4259-63 | C470892 | 13,336 | SC-70-6 | 2 |
| low-band ladder C1 (series) | 220 pF +-5 % | GRM1555C1H221JA01D | C71693 | 1,242,302 | 0402 | 1 |
| low-band ladder L2 (shunt) | 650 nH +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 | 1 |
| low-band ladder C3 (series) | 160 pF +-5 % | GRM1555C1H161JA01D | C3011653 | 2,852 | 0402 | 1 |
| low-band ladder L4 (shunt) | 650 nH +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 | 1 |
| low-band ladder C5 (series) | 270 pF +-1 % | GRM1555C1H271FA01D | C161545 | 5,355 | 0402 | 1 |
| low-band ladder L6 (series) | 23 nH +-2 % | LQW18AN23NG8ZD | C2042891 | 3,860 | 0603 | 1 |
| low-band ladder L7 (shunt resonator L, line side) | 56 nH +-2 % | LQW18AN56NG00D | C98079 | 16,669 | 0603 | 1 |
| low-band ladder C7 (shunt resonator C, to ground) | 5.1 pF +-0.05 pF | GJM1555C1H5R1WB01D | C437506 | 17,010 | 0402 | 1 |
| low-band ladder L8 (series) | 47 nH +-2 % | LQW18AN47NG00D | C98076 | 32,047 | 0603 | 1 |
| low-band ladder L9 (shunt resonator, L) | 24 nH +-2 % | LQW18AN24NG8ZD | C2042491 | 8,000 | 0603 | 1 |
| low-band ladder C9 (shunt resonator, C) | 9.6 pF +-0.1 pF | GJM1555C1H9R6BB01D | C2202329 | 8,532 | 0402 | 1 |
| low-band ladder L10 (series) | 58 nH +-2 % | LQW18AN58NG80D | C2050377 | 2,784 | 0603 | 1 |
| low-band ladder L11 (shunt resonator, L) | 9.5 nH +-2 % | LQW18AN9N5G80D | C7522230 | 3,027 | 0603 | 1 |
| low-band ladder C11 (shunt resonator, C) | 12 pF +-2 % | GRM1555C1H120GA01D | C161527 | 8,883 | 0402 | 1 |
| low-band ladder L12 (series) | 47 nH +-2 % | LQW18AN47NG00D | C98076 | 32,047 | 0603 | 1 |
| high-band ladder L2, refitted (if build/filter_hb_switched.json is adopted) | 16 nH (was 18 nH) | LQW15AN16NG00D | C113110 | 12,365 | 0402 | 1 |
| high-band ladder C3, refitted (if build/filter_hb_switched.json is adopted) | 7.5 pF (was 7 pF) | GJM1555C1H7R5BB01D | C497526 | 9,848 | 0402 | 1 |
| high-band ladder L4, refitted (if build/filter_hb_switched.json is adopted) | 11 nH (was 12 nH) | LQW15AN11NG00D | C113109 | 29,825 | 0402 | 1 |
| high-band ladder C5, refitted (if build/filter_hb_switched.json is adopted) | 18 pF (was 13 pF) | GJM1555C1H180FB01D | C237497 | 18,665 | 0402 | 1 |
| high-band ladder L7, refitted (if build/filter_hb_switched.json is adopted) | 3.7 nH (was 4 nH) | LQW15AN3N7G80D | C412277 | 21,215 | 0402 | 1 |
| high-band ladder C7, refitted (if build/filter_hb_switched.json is adopted) | 1.4 pF (was 1 pF) | GJM1555C1H1R4WB01D | C2181496 | 10,310 | 0402 | 1 |
| high-band ladder C9, refitted (if build/filter_hb_switched.json is adopted) | 3.6 pF (was 3.7 pF) | GJM1555C1H3R6WB01D | C161321 | 3,255 | 0402 | 1 |
| high-band ladder C10, refitted (if build/filter_hb_switched.json is adopted) | 3.5 pF (was 3.7 pF) | GJM1555C1H3R5WB01D | C2220904 | 2,021 | 0402 | 1 |
| high-band ladder L11, refitted (if build/filter_hb_switched.json is adopted) | 2.8 nH (was 3.4 nH) | LQW15AN2N8G80D | C412270 | 7,731 | 0402 | 1 |
| output feed, stage 1 (unchanged) | 100 nH +-2 % | LQW18ANR10G00D | C98088 | 35,379 | 0603 | 2 (Q, Q-bar) |
| output feed, stage 2 (new) | 330 nH +-2 % | LQW18ANR33G00D | C162651 | 19,132 | 0603 | 2 |
| stage 2 damper, across it (new) | 680 ohm 1 % | 0402WGF6800TCE (Preferred) | C25130 | 380,737 | 0402 | 2 |
| output feed, stage 3 (new) | 10 uH +-10 % | LQH2MCN100K02L | C91613 | 5,291 | 0806 | 2 |
| stage 3 damper, across it (new) | 680 ohm 1 % | 0402WGF6800TCE (Preferred) | C25130 | 380,737 | 0402 | 2 |
| feed's cold end to ground (new) | 100 nF X7R | CL05B104KO5NNNC (Basic) | C1525 | 33,252,989 | 0402 | 1 |
| DC blocks, Q and Q-bar to the balun (was 1 nF) | 10 nF C0G +-5 % | GRM1555C1H103JE01D | C22400107 | 36,500 | 0402 | 2 |
| LTC5582 (pod rev A) IN+ and IN- coupling (was 1 nF) | 10 nF C0G | GRM1555C1H103JE01D | C22400107 | 36,500 | 0402 | 2 |
| LTC5582 (pod rev A) DEC to ground (new) | 10 nF C0G | GRM1555C1H103JE01D | C22400107 | 36,500 | 0402 | 1 |
| LTC5582 (pod rev A) FLTR to VCC (unchanged) | 100 nF X7R (>= 8 nF) | CL05B104KO5NNNC (Basic) | C1525 | 33,252,989 | 0402 | 1 |
| optional: loopback taps (was 22 ohm) | 20 ohm 1 % | 0402WGF200JTCE | C25089 | 355,490 | 0402 | 2 |

The switches' VDD decoupling and the 74LVC2G14 are as already drawn in gen/sch_signal.py. Each low-band shunt resonator is its inductor and capacitor in series to ground, the inductor on the line side.

## 9. Open

- Measure the LTC5582 (pod rev A) at 10-40 MHz (section 6), and the switches' isolation with both ladders fitted.
- The layout's coupling between the two ladders (section 4). Above 6 GHz, the switch model is held at its 6 GHz
  data.
- The high band now meets its masks less well than filters.py's numbers did:
  - L1 is 14.9 dB nominal against the 15 asked;
  - the pass band's worst point is 1.5 dB lossier (mean 1.85 dB), mostly in the switches.

  A tuning capacitor at each RFC (the data sheet's 0.25 pF) was not tried.
- budget.py's loopback margin: take the 20 ohm tap, or accept 1.23 x.
