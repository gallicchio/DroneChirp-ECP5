#!/usr/bin/env python3
"""power_budget.py - every rail of DroneChirp-ECP5: what it feeds, its current (typical and design maximum), the
regulator that makes it, the regulator's rating and the margin; then each source's input current and the board's
power from the drone and from USB.

    python3 sim/power_budget.py        -> build/power_budget.json and docs/POWER_BUDGET.md (its table, generated)

(The consistency audit, 2026-12-09; docs/review/DECISIONS.md "The audit's phase 2" in the pod repo: netlist rp17's
loads, written under the pod's guard: no value the rp17 netlist carries changes (no generator reads this file), and the
budget before this change is kept beside the new one in build/power_budget.json as "before_2026_12_09"
(build/audit/power_budget_before_2026-12-09.json).  What changed:
  - U101 (LTC6957-1) DNP in rp17 (docs/review/DECISIONS.md, Prompt 62: no squarer): its 15 mA and OUT1's legs gone
    from +3V3_RF, and OUT2's two 150 ohm legs (R1421 DNP; R1419 carries no DC with U101 out);
  - the first +3V3_RF row rebuilt from rp17's parts: it was the pod's rev A figure (build/power_paths.json: two LTC5582
    detectors at 84 mA, the squarer 15, a 30 mA buffer, the attenuators 2);
  - U501 (TLV9064, the heaters' op-amp) on +5V_HEAT, where rp17 has it; the BUK98150-55A gates draw no DC current;
  - the ADL5904s at the data sheet's supply current for their operating inputs (Rev. B: 3.5 mA quiescent with no
    signal, p.7; rising with input level, p.16 Figure 40, read on its +25 C (typical) and +105 C (maximum) curves):
    U203/U303 at about -18 dBm (the 220 ohm tap, as the pod's) 4.5 / 5.0 mA; U1404 (DET_REF: REF IN at its +16 dBm
    top through the 6 dB pad and 220 ohm, about -4.6 dBm) 6.0 / 6.5 mA; U1405 (DET_CLK: its level is not computed
    here, so the pod's bit-clock detector's top, -1.6 dBm) 6.5 / 7.0 mA.  Until then this budget took 22 / 26 mA each,
    uncited;
  - the LMK1D1204 at 312.5 MHz: the data sheet gives IDD only at 100 MHz (p.9: IDD100M 60 typ / 72 max mA, all outputs
    into 100 ohm) and a current that rises with frequency for its sibling (p.12, Figure 6-1, the LMK1D1208), so 72 mA
    + 20 % = 86.4 mA, a bound, not a data-sheet figure.)

Sources for each load are in its row.  "Typical" is the data sheet's typical or the pod's measured-by-design figure;
"maximum" is the data sheet's maximum where it gives one, else a stated design allowance.  The ECP5's core current
has no data-sheet figure for this design (Lattice's Power Calculator is a Diamond tool, not run here): 0.6 A typical
and 1.0 A maximum are an allowance for a LiteX SoC with Ethernet, SDRAM and a 250 MHz SerDes datapath on the 45F
(about 25k LUTs), to be measured at bring-up.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if os.path.basename(HERE) == "audit":                 # the proposed copy lives in build/audit/
    ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.environ.get("DRONECHIRP_PB_OUT", "build")


def _fw_define(name, default):
    """A #define from firmware/src/config.h (the heaters' cap is the firmware's: HEATER_MAX_MW_LIMIT)."""
    import re
    try:
        m = re.search(r"#define\s+%s\s+(\d+)" % name, open(os.path.join(ROOT, "firmware", "src", "config.h")).read())
        return int(m.group(1)) if m else default
    except OSError:
        return default


HEATER_CAP_W = _fw_define("HEATER_MAX_MW_LIMIT", 9000) / 1000.0
HEATER_MAX_MA = HEATER_CAP_W / 4.5 * 1000.0       # the cap's current at the lowest +5V_HEAT
# the drone and USB both attached (the bench): the firmware's live cap, (USB_I_LIMIT_MA - +5V's current) x USB_ATTACHED_V_MV
# (firmware/src/config.h; thermal agent 2, 2026-11-26), in place of the fixed 7 W it had
USB_I_LIMIT_A = _fw_define("USB_I_LIMIT_MA", 2700) / 1000.0
USB_ATTACHED_V = _fw_define("USB_ATTACHED_V_MV", 4600) / 1000.0


def usb_attached_cap_w(i5_a):
    return min(HEATER_CAP_W, max(0.0, (USB_I_LIMIT_A - i5_a) * USB_ATTACHED_V))
LDS = "datasheets/lattice/FPGA-DS-02012-3-4-ECP5-ECP5G-Family-Data-Sheet.txt"

# rail: (volts, source rail or None, kind 'ldo'/'buck'/'mux'/'bead', regulator, rating A, efficiency for bucks)
RAILS = {
    "+VIN": (12.0, None, "input", "drone battery, 7-26 V (2S-6S), after the LM74800 and its two AO4262E (16.5 A)", 5.0, None),
    "+5V_BUCK": (5.0, "+VIN", "buck", "LM76005 at 400 kHz (5 A)", 5.0, 0.90),
    "+5V": (5.0, "+5V_BUCK", "mux", "TPS2121 mux (4.5 A continuous; limit 4.6-5.8 A)", 4.5, None),
    "+5V_HEAT": (5.0, "+5V_HEAT_BUCK", "mux", "TPS2121, the heaters' own (4.5 A; limit 3.0-4.0 A)", 4.5, None),
    "+5V_HEAT_BUCK": (5.0, "+VIN", "buck", "LM76005, the heaters' own (5 A)", 5.0, 0.90),
    "+3V3": (3.3, "+5V", "buck", "LM61460 at 1 MHz (6 A)", 6.0, 0.90),
    "+1V2": (1.2, "+3V3", "buck", "TLV62569 (2 A)", 2.0, 0.85),
    "+1V2_VCCA": (1.2, "+3V3", "ldo", "TPS7A9401 (VCCA, VCCHTX and VCCHRX through beads)", 1.0, None),
    "+2V5": (2.5, "+3V3", "ldo", "TPS7A9401 (VCCAUX, VCCAUXA through beads)", 1.0, None),
    "+3V3_PLL": (3.3, "+5V", "ldo", "TPS7A9401 (the pod's)", 1.0, None),
    "+3V3_RF": (3.3, "+5V", "ldo", "TPS7A9401 (the pod's)", 1.0, None),
    "+3V3_DLY": (3.3, "+5V", "ldo", "TPS7A9401 (the delay chip's)", 1.0, None),
    "+2V5_CML": (2.5, "+3V3", "ldo", "TPS7A9401 (the pod's)", 1.0, None),
    "+2V5_SMP": (2.5, "+3V3", "ldo", "TPS7A9401 (the samplers' and the second fan-out's)", 1.0, None),
    "+2V8_GNSS": (2.8, "+3V3", "ldo", "LP5907-2.8 (the pod's)", 0.25, None),
    "+1V0_PHY": (1.0, "+3V3", "buck", "the RTL8211FI's own switcher", 0.6, 0.80),
}

# (rail, load, typical mA, maximum mA, source of the numbers)
LOADS = [
    # ---- the ECP5 ----
    ("+1V2", "ECP5 core (VCC)", 600, 1000, "allowance (see the docstring); static 116 mA typ, " + LDS + ":3071"),
    ("+1V2_VCCA", "ECP5 VCCA: 3 channels at 5 Gb/s, 1 in standby, 2 duals", 3 * 58 + 4 + 2 * 11, 3 * 67 + 9.5 + 2 * 11 + 40,
     LDS + ":3163 ICCA-OP 58/67 mA a channel at 5 Gb/s; :3159 standby 4/9.5; :3090 11 mA a dual; +40 mA: DCU1 runs one "
     "channel, and a lone channel draws more than half a dual (note 2)"),
    ("+1V2_VCCA", "ECP5 VCCHTX: 3 channels, 1 standby", 3 * 10, 3 * 13 + 0.9, LDS + ":3165 ICCHTX-OP 10/13 mA a channel"),
    ("+1V2_VCCA", "ECP5 VCCHRX: 3 channels", 3 * 0.4, 3 * 0.5, LDS + ":3164 ICCHRX-OP 0.4/0.5 mA a channel (AC-coupled)"),
    ("+2V5", "ECP5 VCCAUX", 40, 100, "static 17 mA, " + LDS + ":3078; PLLs and the LVDS comparator: allowance"),
    ("+2V5", "ECP5 VCCAUXA (2 DCUs)", 20, 50, "no data-sheet figure: allowance"),
    ("+3V3", "ECP5 VCCIO, 7 banks", 40, 100, "0.5 mA a bank static (:3084); the SDRAM's and RGMII's switching: allowance"),
    # ---- its neighbours ----
    ("+3V3", "SDRAM W9825G6KH-6I", 50, 100, "W9825G6KH data sheet IDD4 burst (about 100 mA max at -6)"),
    ("+3V3", "flash W25Q128JV", 5, 25, "W25Q128JV: 25 mA max reading"),
    ("+3V3", "25 MHz oscillator", 5, 10, "typical CMOS XO"),
    ("+3V3", "RTL8211FI: 3.3 V pins", 60, 80, "RTL8211F 1000BASE-T: about 0.5 W in all"),
    ("+1V0_PHY", "RTL8211FI: 1.0 V core (its switcher)", 230, 300, "RTL8211F 1000BASE-T"),
    ("+3V3", "FT2232H (VCCIO, VPHY, VPLL, VREGIN)", 70, 120, "DS_FT2232H Table 5.2/5.4: 60 mA PHY max, about 50 mA core"),
    ("+3V3", "INA3221 x4, INA226, LEDs", 10, 20, "0.35 mA each; LEDs about 1.3 mA each"),
    # ---- the pod (DroneChirp-TXR sim/budget.py section 7; rev B's samplers added) ----
    ("+3V3_PLL", "LMX2572 at 5 GHz", 190, 230, "the pod's 190 mA (sim/budget.py:195); +20 %"),
    # (netlist rp17, 2026-12-01) no squarer: U101 (LTC6957-1) DNP, REF IN reaches OSCin through R180 / R181
    ("+3V3_RF", "LMK1D1204 U104, the output detectors U203/U303 (ADL5904 x2), the attenuators U204/U304 (PE43711 x2); "
     "the squarer U101 DNP (rp17)", 60 + 2 * 4.5 + 2 * 0.15, 72 * 1.2 + 2 * 5.0 + 2 * 0.2,
     "lmk1d1204 (SNAS815C) p.9 IDD100M 60 / 72 mA, all outputs into 100 ohm at 100 MHz; the maximum here is a bound, "
     "72 mA + 20 % at 312.5 MHz (p.12 Figure 6-1: the LMK1D1208's current rises with frequency); the ADL5904 (Rev. B) "
     "at about -18 dBm, 4.5 / 5.0 mA each (p.7 quiescent 3.5 mA; p.16 Figure 40); pe43711.txt:106 IDD 150 / 200 uA"),
    ("+3V3_DLY", "MC100EP196B and its 150 ohm pull-downs", 140 + 26, 175 + 30, "mc100ep196b-d.txt Table 9: IEE 140/175 mA at 25/85 C; outputs about 13 mA a leg"),
    ("+2V5_CML", "ADCLK944 (first stage), flip-flops x2, VT dividers", 120 + 2 * 106 + 13, (120 + 2 * 106 + 13) * 1.2,
     "the pod's 120 + 106 a flip-flop + its dividers (sim/budget.py); +20 %"),
    ("+2V5_SMP", "ADCLK944 (second stage), samplers x3, VT dividers", 120 + 3 * 106 + 19, (120 + 3 * 106 + 19) * 1.2,
     "docs/TELEMETRY.md item 10: the GNSS samplers and the fifth, on the second fan-out; +20 %"),
    ("+3V3_RF", "ADL5904 x2 (REF U1404, CLK U1405)", 6.0 + 6.5, 6.5 + 7.0,
     "ADL5904 (Rev. B) p.16 Figure 40 at each input: U1404 about -4.6 dBm 6.0 / 6.5 mA, U1405 at the pod's bit-clock "
     "top (-1.6 dBm) 6.5 / 7.0 mA (item 4); rp17: the squarer's OUT2 and its 150 ohm pull-downs gone (U101, R1421 DNP)"),
    ("+3V3", "telemetry: ADC, Vtune follower, 7 x TMP1075, BME688, IMU, INA226, REF_MON bias", 5, 10,
     "ADS7128 0.43 mA, TLV9001 0.06, TMP1075 0.03 each, BME688 under 1 mA (gas heater off), LSM6DSO 0.55, INA226 0.33"),
    ("+3V3", "TRIG OUT into 50 ohm", 2, 40, "2.0 V into 50 ohm while high: 40 mA at most (both gates)"),
    ("+3V3", "microSD (writing) and its switch, the UART and I2C buffers", 60, 200, "an SD card writing at high speed: about 100 mA, 200 mA peaks (SD spec's class limits)"),
    ("+3V3", "eMMC (writing, HS52): not fitted, counted for one added by hand", 80, 220, "datasheets/txt/femdrw128g.txt Table 4: ICC 100 mA + ICCQ 120 mA at 200 MHz DDR (the maximum); less at HS52"),
    ("+2V8_GNSS", "eight BGA524N6", 30, 40, "the pod's (2.6-5 mA each)"),
    ("+3V3", "pMCU, sensors, HD3SS3212 x2 (the RX muxes), PE42540 x5, logic, the MAX6369", 25, 40,
     "the pod's 18 mA (sim/budget.py:203-204) and rev B's switches; the watchdog's 20 uA (rp13)"),
    # (netlist rp13, 2026-12-01; strategy review A4, A5) the P28 tap switches moved here from +3V3; the 16-bit converter
    ("+3V3_RF", "tap switches U712/U812 (HD3SS3212 x2), the two 16-bit converters U412, U413 (ADS112C04) and their thermistor chains",
     2 * 0.6 + 2 * (0.36 + 0.06 + 0.065 + 0.011), 2 * 0.8 + 2 * (0.51 + 0.06 + 0.1 + 0.011),
     "hd3ss3212.txt:331 ICC 0.6 mA typical, 0.8 maximum; ads112c04.txt:472-486 AVDD 0.36 mA with the PGA on (0.51 maximum), 0.06 mA more with an external reference, DVDD 0.065 mA (0.1 maximum); 11 uA a thermistor chain"),
    ("+5V_HEAT", "TLV9064 U501, the heaters' op-amp (the BUK98150-55A gates draw no DC current)", 4 * 0.538, 4 * 0.75,
     "tlv9064.txt:803 IQ 538 / 750 uA an amplifier at 5.5 V; U501's V+ is +5V_HEAT (rp17)"),
    ("+5V_HEAT", "heaters (the pMCU's cap)", 3500 / 5.0, HEATER_MAX_MA,
     "four groups at 0.50 A at most, 0.60 A with the opt-in 1.2 ohm strings (the %g W cap, firmware/src/config.h, at 4.5 V); about 3.5 W held at 0 C, covered" % HEATER_CAP_W),
]


def main():
    import collections
    cur = collections.defaultdict(lambda: [0.0, 0.0])
    rows = []
    for rail, name, typ, mx, src in LOADS:
        cur[rail][0] += typ / 1e3
        cur[rail][1] += mx / 1e3
        rows.append(dict(rail=rail, load=name, typ_ma=round(typ, 1), max_ma=round(mx, 1), source=src))
    # the regulators' input currents, from the leaves up
    order = ["+2V8_GNSS", "+2V5_CML", "+2V5_SMP", "+1V0_PHY", "+2V5", "+1V2_VCCA", "+1V2", "+3V3_DLY", "+3V3_RF",
             "+3V3_PLL", "+3V3", "+5V", "+5V_HEAT", "+5V_BUCK", "+5V_HEAT_BUCK"]
    regs = []
    for r in order:
        v, src, kind, part, rating, eff = RAILS[r]
        t, m = cur[r]
        vin = RAILS[src][0]
        if kind == "buck":
            ti, mi = t * v / (vin * eff), m * v / (vin * eff)
            p_loss = (m * v) * (1 / eff - 1)
        elif kind in ("ldo", "mux"):
            ti, mi = t, m
            p_loss = (vin - v) * m if kind == "ldo" else 0.056 * m * m     # TPS2121: 56 mohm on (its data sheet, 7.5)
        cur[src][0] += ti
        cur[src][1] += mi
        regs.append(dict(rail=r, volts=v, from_rail=src, part=part, typ_a=round(t, 3), max_a=round(m, 3), rating_a=rating,
                         margin=round(rating / m, 2) if m else None, input_typ_a=round(ti, 3), input_max_a=round(mi, 3),
                         loss_max_w=round(p_loss, 2)))
    vin_typ, vin_max = cur["+VIN"]
    board_w_typ = sum(v * cur[r][0] for r, (v, *_rest) in [(k, RAILS[k]) for k in ("+VIN",)])
    result = dict(script="sim/power_budget.py", loads=rows, regulators=regs,
                  input=dict(vin_typ_w=round(vin_typ * 12.0, 1), vin_max_w=round(vin_max * 12.0, 1),
                             at_6v_max_a=round(vin_max * 12.0 / 6.0, 2), at_12v_max_a=round(vin_max, 2),
                             at_25v_max_a=round(vin_max * 12.0 / 25.2, 2)),
                  usb=dict(no_heaters_max_a=round(cur["+5V"][1], 2), no_heaters_typ_a=round(cur["+5V"][0], 2),   # +5V: no heaters
                           attached_cap_typ_w=round(usb_attached_cap_w(cur["+5V"][0]), 2),
                           attached_cap_max_w=round(usb_attached_cap_w(cur["+5V"][1]), 2)))
    os.makedirs(os.path.join(ROOT, OUT), exist_ok=True)
    tag = "_proposed" if OUT != "build" else ""
    before = os.path.join(ROOT, "build", "audit", "power_budget_before_2026-12-09.json")
    if os.path.exists(before):           # the budget before the consistency audit, kept beside the new one
        b = json.load(open(before))
        result["before_2026_12_09"] = b.get("before_2026_12_09", b)
    json.dump(result, open(os.path.join(ROOT, OUT, "power_budget%s.json" % tag), "w"), indent=1)
    L = ["# DroneChirp-ECP5 power budget", "",
         "Generated by `sim/power_budget.py` (do not edit; change the script). Currents in amperes at each rail; "
         "\"margin\" is the regulator's rating over the design maximum.", "",
         "| Rail | From | Regulator | Typical A | Maximum A | Rating A | Margin | Its input, max A | Loss, max W |",
         "|---|---|---|---|---|---|---|---|---|"]
    for g in regs:
        L.append("| %s | %s | %s | %.3f | %.3f | %.2f | %s | %.3f | %.2f |" % (
            g["rail"], g["from_rail"], g["part"], g["typ_a"], g["max_a"], g["rating_a"],
            "%.1fx" % g["margin"] if g["margin"] else "-", g["input_max_a"], g["loss_max_w"]))
    i = result["input"]
    L += ["", "**From the drone:** %.1f W typical, %.1f W at every maximum (heaters at their %g W cap): %.2f A at "
          "6.0 V (2S sagging), %.2f A at 12 V, %.2f A at 25.2 V (6S full)." % (i["vin_typ_w"], i["vin_max_w"], HEATER_CAP_W,
                                                                              i["at_6v_max_a"], i["at_12v_max_a"], i["at_25v_max_a"]),
          "", "**From USB-C alone** (the bench): with the heaters off the board takes %.2f A typical, %.2f A at every "
          "maximum, from 5 V: a USB-C source of 3 A (a charger) runs it; a 0.5-0.9 A computer port does not.  The pMCU "
          "reads the source's limit on CC1/CC2 (docs/INTERFACES.md 3) and caps the heaters." % (
              result["usb"]["no_heaters_typ_a"], result["usb"]["no_heaters_max_a"]), "",
          "**The drone and USB-C both attached** (the bench's maximum): the heaters are held at (%.1f A less +5V's "
          "measured current) x %.1f V (USB_ATTACHED_V_MV, firmware/src/config.h), %.1f W at +5V's typical %.2f A and "
          "%.1f W at its maximum %.2f A, so if the drone's input drops the USB source takes at most %.1f A (the heaters "
          "are current sinks, set at +5V_HEAT's 5 V); the %g W cap applies on the drone alone." % (
              USB_I_LIMIT_A, USB_ATTACHED_V, result["usb"]["attached_cap_typ_w"], result["usb"]["no_heaters_typ_a"],
              result["usb"]["attached_cap_max_w"], result["usb"]["no_heaters_max_a"], USB_I_LIMIT_A, HEATER_CAP_W), "",
          "## Loads", "", "| Rail | Load | Typical mA | Maximum mA | Source |", "|---|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %s | %.1f | %.1f | %s |" % (r["rail"], r["load"], r["typ_ma"], r["max_ma"], r["source"]))
    md = os.path.join(ROOT, "docs", "POWER_BUDGET.md") if OUT == "build" else os.path.join(ROOT, OUT, "POWER_BUDGET_proposed.md")
    open(md, "w").write("\n".join(L) + "\n")
    for g in regs:
        print("%-10s %-5.2f V  typ %.3f A  max %.3f A  rating %.2f A  margin %s" % (g["rail"], g["volts"], g["typ_a"],
              g["max_a"], g["rating_a"], ("%.1fx" % g["margin"]) if g["margin"] else "-"))
    print("drone: %.1f W typ, %.1f W max; %.2f A at 6 V; USB without heaters %.2f A max" % (
        i["vin_typ_w"], i["vin_max_w"], i["at_6v_max_a"], result["usb"]["no_heaters_max_a"]))
    return result


if __name__ == "__main__":
    main()
