# 8-layer Gerbers for a JLCPCB price check only

**Don't order from this.** It's DroneChirp-ECP5's most complete 8-layer routing so far
(build/campaign/la10_k2/s2, from 2026-11-27, with 31-34 nets still in pieces), exported on 2026-12-01 so the owner can
read JLCPCB's 8-layer price and stack-up dialog. Price depends on the size, the layer count, the smallest hole and
track, and the options, all of which match the board being routed now. The copper does not.

**Upload** `DroneChirp-ECP5_8layer_price_check.zip`, then set the form as follows.

| Field | Value |
|---|---|
| Layers | 8 |
| Size | 80 x 235.5 mm (the zip's outline) |
| Thickness | 1.6 mm |
| Impedance control | yes |
| Stack-up | JLC08161H-7628. If the dialog doesn't offer it, note what it offers |
| Material | FR4 TG170 |
| Copper | 1 oz outer, 0.5 oz inner |
| Surface finish | ENIG |
| Via covering | Epoxy Filled & Capped (via in pad, under the BGA) |
| Min via hole / diameter | 0.15 / 0.30 mm (the BGA field) |
| Min track / space | as the zip (0.10-0.12 mm) |
| Quantity | 5 PCBs; PCBA 2, both sides |

**Please record:**
- the price for 5 boards, bare and with the via-in-pad option;
- the extra cost of the 0.15 mm holes;
- the currency;
- a screenshot of the stack-up dialog with its dielectric thicknesses.

That screenshot closes the open item B10: the JLC08161H-7628 values were never read from JLCPCB itself.
