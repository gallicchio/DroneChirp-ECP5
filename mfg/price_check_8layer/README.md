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

## JLCPCB's quote, read by the owner on 2026-12-01

The form was set as the table above. The smallest via was 0.15mm/(0.25/0.3mm), which auto-selects the 4-wire Kelvin
test. Screenshot: `docs/images/jlc/jlc_8layer_price_quote_2026-12-01.png`; the stack-up dialogs are beside it.

| Item | Cost |
|---|---|
| Engineering fee | $99.00 |
| Via covering (Epoxy Filled & Capped) | $0.00 |
| Stack-up fee (JLC08161H-7628) | $50.40 |
| Surface finish (ENIG 1 U") | $18.80 |
| Material type (FR4 TG170) | $4.09 |
| Board | $15.60 |
| Impedance control (+-10 %) | $33.08 |
| Min via hole size/diameter (0.15 / 0.25-0.3 mm) | $37.76 |
| 4-wire Kelvin test (forced by the 0.15 mm holes) | $17.79 |
| Confirm Production file | $1.05 |
| **Total, 5 bare boards, 7-8 days** | **$277.57** (desktop from $272.57) |
| Shipping, UPS Express Saver DDP, 0.51 kg | $30.40 |

**Saving:** holes of 0.2 mm or more would drop the $37.76 and the $17.79 (about $55 an order). That's ECP5 layout agent
12's open question: whether the BGA field can use 0.40/0.20 mm vias. Assembly is extra.

**Still to read (for ECP5 layout agent 12):** the same form with Min via hole size/diameter set to
**0.2mm/(0.3/0.35mm)**. Record its fee, and whether the 4-wire Kelvin test is still forced. The layout trials show the
BGA escape works with 0.35/0.20 mm vias (22 of 143 escape nets left in pieces, against 20 at 0.15 mm), so the board can
drop the 0.15 mm holes if that option is cheaper.
