# ECP5 transceivers for the pod's job (2026-11-24, CLAUDE_CODE_CHAT.md Prompt 22)

Question: could a revised ECP5-2ADC-2DAC (~/pcbs/ECP5-2ADC-2DAC) with a SerDes-capable ECP5 replace the Brain-1 and its
SYZYGY connector? The pod needs two TX lanes and two RX lanes at 3.75 Gb/s, frequency-locked to a GPSDO-derived
reference.

Sources:
- Lattice FPGA-DS-02012 3.4, the ECP5 and ECP5-5G family data sheet;
- Lattice FPGA-TN-02206 1.8, the SerDes/PCS user guide. Local copies are in the IcepiZeroADCDAC worktree's
  datasheets/.
- JLCPCB's parts API (2026-11-24) and web search.

## The family

| family | SerDes | rate per channel | channels | core VCC | SerDes VCCA / VCCHTX |
|---|---|---|---|---|---|
| LFE5U | none | - | 0 | 1.1 V | - |
| LFE5UM | yes | 270 Mb/s-3.2 Gb/s (specified to 3.125) | -25: 2 (one dual); -45, -85: 4 | 1.1 V | 1.1 V |
| **LFE5UM5G** | yes | **up to 5 Gb/s** | -25: 2; -45, -85: 4 | **1.2 V** (1.14-1.26) | **1.2 V** (VCCA 1.164-1.236) |

- **The pod's 3.75 Gb/s needs the ECP5-5G.** Rates above 3.125 Gb/s are supported only on the -5G parts (TN-02206
  Table 6.1, note 1).
- The LFE5UM5G-25 has exactly the pod's lanes: one dual, two full-duplex channels.
- **Packages.** The 256 caBGA (the current board's) has no SerDes on any ECP5 (DS Table 1.1: 0/197).
  - SerDes parts come in the 285 csfBGA (10 mm, 0.5 mm pitch) and the 381 caBGA (17 mm, 0.8 mm pitch, the current
    board's pitch).
  - The -45 and -85 also come in the 554 and 756 caBGA.
  - The 5G parts exist only in speed grade -8.

## Running 3.75 Gb/s

- **Reference clock:** 50-320 MHz. 3.75 Gb/s is 187.5 MHz x 20 (10-bit mode) or 150 MHz x 25 (TN-02206 Table 8.1).
  It comes from the pod's clock section, as the Brain-1's GTP reference does now.
- **Mode:** "10-Bit SerDes", raw, no 8b10b: 270-5000 Mb/s, 27-320 MHz reference.
- **Fabric interface:** 20 bits with 2:1 gearing, so the fabric runs at 187.5 MHz.
  - At -8, a registered EBR runs to 272 MHz and a 32-bit counter to 317 MHz. Playing a pattern from block RAM fits.
  - The -25 has 1 Mbit of EBR. That holds 6000-bit patterns but not Prompt 12's 1.2-Mbit long patterns; those need
    the -45 (1.9 Mbit) or the -85 (3.7 Mbit).
- **TX jitter:** 0.35 UI total p-p at 3.125 Gb/s; "TBD" at 5 Gb/s (DS Table 3.25). It matters only up to the
  retiming flip-flops: the pod re-clocks every bit in an NB7V52M from the LMX2572, as it does the GTP's.
- **RX for the GNSS samplers:** the CDR locks to the sampler's random NRZ stream at the line rate, in the same raw
  mode. Its jitter tolerance is specified to 3.125 Gb/s (Table 3.28).
- **Power:** per channel at 3.2 Gb/s, VCCA 48 (max 57) mA and VCCHTX 10 (13) mA. Two channels at 3.75 Gb/s take about
  0.15-0.2 W on 1.2 V.
- **Sequencing:** VCCA must come up before VCCAUXA (2.5 V).

## What changes on the ECP5 board

1. **The FPGA's package goes from 256 to 381 caBGA.** It is a re-layout of the FPGA, not a part swap. The pitch
   stays 0.8 mm, so JLCPCB's rules and the 6-layer stack carry over.
2. **The core rail goes from 1.1 V to 1.2 V** for a -5G part, not only to a larger current.
3. **New SerDes rails:**
   - VCCA 1.2 V, +-3 %, low noise, on its own regulator or a filtered branch;
   - VCCHTX 1.2 V; VCCHRX (0.3-1.26 V; it can sit at the RX common mode with AC coupling);
   - VCCAUXA 2.5 V.
4. **The reference clock pair** from the pod's clock section, and **four AC-coupled 100 ohm pairs** to the pod's
   retiming flip-flops and GNSS samplers. That is either the pod's circuitry on the same board or a connector.

## Sourcing (2026-11-24)

- **JLCPCB:**
  - LFE5UM5G-25F-8BG381C (C1550858) is listed with 0 in stock. Every LFE5UM5G listing has 0.
  - LFE5UM-25F-7BG381C has 3 at $55, but it is the 3.2 Gb/s part.
- **Digi-Key** (220-2105-ND): about DKK 336 with VAT on its Danish page, roughly $40 before VAT; 40-week factory lead
  time.
- So a -5G part would be consigned, like rev B's consigned lines.

### Every LFE5UM5G variant (2026-11-24, Prompt 29)

**From search snapshots.** TrustedParts refused automated fetches, and Mouser and Arrow timed out. Check the leads in a
browser before relying on them.

| part | where | what the snapshot says |
|---|---|---|
| all LFE5UM5G | JLCPCB (its API, today) | 0 in stock, every variant |
| **LFE5UM5G-25F-8BG381C** | Mouser product page | **50 in stock, ship immediately; 20-week factory lead** (another Mouser listing: non-stocked, 40 weeks, $42.05) |
| | Digi-Key | 0; 40 weeks |
| **LFE5UM5G-45F-8BG554I** (23 mm, 554 balls, industrial) | TrustedParts | **about 26 at Mouser, 208 at Arrow** (both authorized); Digi-Key 0, 40 weeks |
| LFE5UM5G-45F-8BG381C | Findchips | "1487", distributor not named: unreliable |
| LFE5UM5G-85F-8BG381C | Mouser / Digi-Key | non-stocked, 40 / 43 weeks |
| LFE5UM5G-25F-8MG285C | Mouser | non-stocked, 40 weeks, $39.10 |
| LFE5UM5G-85F-8BG381I, -25F-8MG285C | brokers (Findchips RFQ, Ariat-Tech) | 1,327 and 1,460: brokers, counterfeit risk |
| **LFE5UM5G-85F-EVN** (the ECP5-5G Versa board) | Mouser / Digi-Key | **24 in stock (29 more due) / 15** |

**Checked by Jason in a browser, 2026-11-25.** Mouser's ECP5-5G list and a TrustedParts page are in the git-ignored
docs/datasheets/, as "... Mouser.html", "Mouser ECP5 Search results 2026-11-25.png",
"TrustedParts LFE5UM5G-25F-8BG381C 2026-11-25.webp" and "Mouser LFE5UM5G-85F-EVN 2026-11-25.webp". **These supersede
the snapshots above.**

| part | package | in stock | price at 1 | elsewhere |
|---|---|---|---|---|
| **LFE5UM5G-25F-8BG381C** | 381 caBGA, 0.8 mm | **Digi-Key 90** (TrustedParts, 5 hours old) | **Digi-Key $46.26** ($44.06 at 25) | Mouser non-stocked, 40 weeks, $54.70; Arrow 40 weeks, $44.06 at 90 |
| **LFE5UM5G-45F-8BG381C** | 381 caBGA, 0.8 mm | **Mouser 135** | **$92.50** ($82.28 at 25) | |
| LFE5UM5G-45F-8BG381I | 381 caBGA | Mouser 5 | $101.75 | |
| LFE5UM5G-45F-8BG554I | 554 caBGA, 23 mm | Mouser 26 | $119.20 | |
| LFE5UM5G-45F-8MG285C | 285 csfBGA, 0.5 mm | Mouser 5 | $86.15 | |
| LFE5UM5G-85F-8MG285C | 285 csfBGA, 0.5 mm | Mouser 74 | $137.85 | |
| LFE5UM5G-85F-8BG381I | 381 caBGA | 0; 630 on order (270 on 2027-03-31, 360 on 2027-06-23) | $162.95 | 44 weeks |
| the other 10 variants | | Mouser non-stocked, 40 weeks; several sell only in reels or trays of 40-168 | $45-194 | |
| **LFE5UM5G-85F-EVN** (Versa board) | | **Mouser 0**; 103 on order for 2027-01-01 | $158.75 | 31-week factory lead |

- **The ECP5-5G can be bought now, in the package planned for a revised ECP5-2ADC-2DAC.** Digi-Key has 90 of the
  25F-8BG381C, and Mouser 135 of the 45F-8BG381C.
- **Pin compatibility (I):** the -25 and -45 in the 381 caBGA share a footprint (the family's migration tables, DS
  Table 1.1). A board laid out for one takes the other: check the SerDes and bank pins in the pinout files before
  relying on it.
- **The Versa board is the gap:** none at Mouser until 2027.
- **Mouser's parametric column says "3.2 Gb/s"** for these parts. Lattice's data sheet gives 5 Gb/s for the -5G.

- The factory lead time is 40-43 weeks wherever one is given.
- **Superseded by the 2026-11-25 table:** the 25F-8BG381C is at Digi-Key and the 45F-8BG381C at Mouser. The 554-ball, 23 mm package would need its own fan-out and likely more layers.
- The Versa board is in stock either way: the place to prove the open toolchain at 3.75 Gb/s.

## Tools

- Project Trellis lists the DCU (transceivers) as supported, and LiteICLink has an ECP5 SerDes wrapper that sets the
  DCU's location and channel.
- **I found no report of the open flow at 3.75 or 5 Gb/s.** One user of a hand-built DCUA saw weaker TX drive than
  expected.
- A raw 20-bit link at 3.75 Gb/s should be proven on an ECP5-5G evaluation board, Lattice's Versa kit for example,
  before a board is laid out. Lattice Diamond is the vendor fallback.
