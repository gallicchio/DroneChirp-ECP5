"""Both channels of one ECP5-5G DCU in raw mode (no 8b/10b), for DroneChirp-ECP5.

Built from liteiclink's ECP5 wrapper (liteiclink/serdes/serdes_ecp5.py): its PLL solver (SerDesECP5PLL), its DCUA
parameter set (which whitequark documented for Yumewatari and liteiclink ran at 5 Gb/s on an LFE5UM5G-85F, commit
939f4ad), its SCI master (SerDesECP5SCI) and its 40/20-bit gearboxes.  It is not liteiclink's SerDesECP5 class
itself, for two reasons that liteiclink's own manual states ("Limitations"):

  * one DCUA cell holds BOTH channels of a DCU, and SerDesECP5 instantiates a whole DCUA per channel, so ch0 and
    ch1 of DCU0 cannot be two SerDesECP5 instances;
  * SerDesECP5 gives each channel its own TX and RX clocks (four globals a channel in the 40-bit mode).

Clocking here (TN-02206 sections 10.6-10.7, register CH_1F): channel 0's TX clock, line rate / 20 (250 MHz at
5 Gb/s), drives both channels' FPGA-bridge TX FIFOs (FF_TXI_CLK) AND both channels' RX bridge FIFO read ports
(FF_RXI_CLK).  With SEL_SD_RX_CLK = 1 the RX bridge FIFO's write side is the channel's recovered clock, so it is a
phase-shift FIFO between the CDR and the TX clock.  That is legitimate only because every receive stream on this
board is frequency-locked to the TX PLL: the GNSS samplers and the retiming flip-flops are clocked by the LMX2572's
5 GHz, which also makes the DCU reference clock.  Then the whole datapath is two clocks:

    dp_full  ch0 FF_TX_PCLK, line rate / 20 (250 MHz):   the gearboxes only (reset-less)
    dp       CLKDIVF /2 of dp_full (125 MHz):            40-bit words, everything else

rx_clock="recovered" is the fallback (each RX on its own FF_RX_PCLK, crossing into dp in the fabric) if the bench
shows the bridge FIFO cannot be read on the TX clock.

Bit order (TN-02206 7.5 and 14.2): the LSB of a 10-bit byte and of a 20-bit word is transmitted first and received
first; with 2:1 gearing bits 0-9 are the first byte.  The gearboxes put bits 0-19 of a 40-bit word on the line
first.  So bit 0 of a dp word is the first bit on the wire, and bit 0 of a received dp word the first received.
"""

from migen import *
from migen.genlib.cdc import MultiReg
from migen.genlib.resetsync import AsyncResetSynchronizer

from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStorage, CSRStatus, CSR, CSRField

from liteiclink.serdes.serdes_ecp5 import (SerDesECP5PLL, SerDesECP5TXGearbox, SerDesECP5RXGearbox)


# DCUA parameters ---------------------------------------------------------------------------------------------------
# (parameter, value, origin, TN-02206 1.8 register and meaning).  "CHX" is expanded to CH0 and CH1.  A parameter the
# open toolchain has no bits for is marked NOBITS: nextpnr-ecp5 (0.11.1-83) writes only the 258 DCU words of its
# database (Trellis tiledata DCU*/bits.db), and ignores the rest.  tools/dcu_report.py prints this table against
# the built bitstream's .config.

def dcu_parameter_table(pll_config):
    m, d = pll_config["m"], pll_config["d"]
    div = {32: "0b111", 16: "0b110", 8: "0b101", 4: "0b100", 2: "0b010", 1: "0b000"}[d]
    rate = "5.0" if pll_config["linerate"] > 3.125e9 else "3.125"
    return [
        # Dual: power, PLL, reference clock --------------------------------------------------------------------------
        ("D_MACROPDB",        "0b1",   "liteiclink", "DL_10[3] macropdb: 1 = macro powered up"),
        ("D_IB_PWDNB",        "0b1",   "liteiclink", "undocumented ('required for RX', Yumewatari)"),
        ("D_TXPLL_PWDNB",     "0b1",   "liteiclink", "DL_10[5] txpll_pwdnb: 1 = TX PLL powered up"),
        ("D_REFCK_MODE", {25: "0b100", 20: "0b000", 16: "0b010", 10: "0b001", 8: "0b011"}[m],
                                       "liteiclink", f"DL_0B[1:0] refck_mode: x{m} (00 x20, 01 x10, 10 x16, 11 x8)"),
        ("D_TX_VCO_CK_DIV",   div,     "liteiclink", f"DL_0D[2:0] tx_vco_ck_div: VCO / {d} (Table: 000 /1 ... 111 /32)"),
        ("D_BITCLK_LOCAL_EN", "0b1",   "liteiclink", "Figure 7.3 bitclk_local_en: this DCU's own TX PLL bit clock"),
        ("D_SYNC_LOCAL_EN",   "0b1",   "here",       "8.9 tx_sync_dual_c / DL_00[7]: D_FFC_SYNC_TOGGLE restarts both "
                                                     "serializers at bit 0 (lane-to-lane skew)"),
        ("D_TX_MAX_RATE",     rate,    "liteiclink", "NOBITS. Table 17.1 TX_MAX_RATE (Clarity: 0.27-3.125/5.0 Gb/s)"),
        ("D_PLL_LOL_SET",     "0b00",  "here",       "DL_0D[4:3] pll_lol_set: 00 = lock +-300 ppm x2, unlock +-600 x2 "
                                                     "(the default; refclk is GPSDO-locked)"),
        ("D_CDR_LOL_SET",     "0b00",  "here",       "DL_0C[1:0] cdr_lol_set: 00 = +-1000 / +-1500 ppm x2 (default)"),
        # Dual: undocumented analog settings, kept as liteiclink has them (its "10BSER sample code") ----------------
        ("D_CMUSETBIASI",     "0b00",  "liteiclink", "undocumented (TX PLL / CMU)"),
        ("D_CMUSETI4CPP",     "0d3",   "liteiclink", "undocumented"),
        ("D_CMUSETI4CPZ",     "0d3",   "liteiclink", "undocumented"),
        ("D_CMUSETI4VCO",     "0b00",  "liteiclink", "undocumented"),
        ("D_CMUSETICP4P",     "0b01",  "liteiclink", "undocumented"),
        ("D_CMUSETICP4Z",     "0b101", "liteiclink", "undocumented"),
        ("D_CMUSETINITVCT",   "0b00",  "liteiclink", "undocumented"),
        ("D_CMUSETISCL4VCO",  "0b000", "liteiclink", "undocumented"),
        ("D_CMUSETP1GM",      "0b000", "liteiclink", "undocumented"),
        ("D_CMUSETP2AGM",     "0b000", "liteiclink", "undocumented"),
        ("D_CMUSETZGM",       "0b000", "liteiclink", "undocumented"),
        ("D_SETIRPOLY_AUX",   "0b01",  "liteiclink", "undocumented"),
        ("D_SETICONST_AUX",   "0b01",  "liteiclink", "undocumented"),
        ("D_SETIRPOLY_CH",    "0b01",  "liteiclink", "undocumented"),
        ("D_SETICONST_CH",    "0b10",  "liteiclink", "undocumented"),
        ("D_SETPLLRC",        "0d1",   "liteiclink", "undocumented"),
        ("D_RG_EN",           "0b0",   "liteiclink", "DL_0D[5] rg_en (TN: rg_set/rg_en, no description)"),
        ("D_RG_SET",          "0b00",  "liteiclink", "DL_0D[7:6] rg_set (no description)"),
        ("D_REQ_ISET",        "0b011", "liteiclink", "undocumented"),
        ("D_PD_ISET",         "0b11",  "liteiclink", "undocumented"),
        # Dual: CTC FIFO marks (the CTC is bypassed; kept as liteiclink) ---------------------------------------------
        ("D_LOW_MARK",        "0d4",   "liteiclink", "DL_02[3:0] low_mark (CTC FIFO, bypassed here)"),
        ("D_HIGH_MARK",       "0d12",  "liteiclink", "DL_02[7:4] high_mark (CTC FIFO, bypassed here)"),
        # Channel: protocol -------------------------------------------------------------------------------------------
        ("CHX_PROTOCOL",      "10BSER", "liteiclink", "NOBITS. Table 17.1 protocol: 10-bit SerDes only"),
        ("CHX_UC_MODE",       "0b1",   "liteiclink", "CH_00[0] uc_mode: 1 = user configured mode"),
        ("CHX_ENC_BYPASS",    "0b1",   "liteiclink", "CH_03[3] enc_bypass: 1 = bypass 8b10b encoder"),
        ("CHX_DEC_BYPASS",    "0b1",   "liteiclink", "CH_04[3] dec_bypass: 1 = bypass 8b10b decoder"),
        ("CHX_WA_BYPASS",     "0b1",   "here",       "CH_04[2] wa_bypass: 1 = bypass word alignment. Raw data must "
                                                     "never be re-aligned on a chance comma; latency R4 = 0 (Table 11.1)"),
        ("CHX_ENABLE_CG_ALIGN", "0b0", "here",       "CH_01[7] enable_cg_align: 0 = no continuous comma alignment "
                                                     "(liteiclink sets 1 for 8b/10b)"),
        ("CHX_LSM_DISABLE",   "0b1",   "here",       "CH_04[7] lsm_disable: 1 = RX link state machine off"),
        ("CHX_CTC_BYPASS",    "0b1",   "liteiclink", "CH_04[4] ctc_bypass: 1 = bypass clock tolerance compensation"),
        ("CHX_MIN_IPG_CNT",   "0b11",  "liteiclink", "CH_05[7:6] min_ipg_cnt (CTC only)"),
        ("CHX_MATCH_2_ENABLE", "0b0",  "liteiclink", "CH_05[4] (CTC only)"),
        ("CHX_MATCH_4_ENABLE", "0b0",  "liteiclink", "CH_05[5] (CTC only)"),
        ("CHX_CC_MATCH_1",    "0x000", "liteiclink", "CH_06/0A (CTC only)"),
        ("CHX_CC_MATCH_2",    "0x000", "liteiclink", "CH_07/0A (CTC only)"),
        ("CHX_CC_MATCH_3",    "0x000", "liteiclink", "CH_08/0A (CTC only)"),
        ("CHX_CC_MATCH_4",    "0x000", "liteiclink", "CH_09/0A (CTC only)"),
        ("CHX_UDF_COMMA_MASK", "0x3ff", "liteiclink", "CH_0B/0E (word aligner, bypassed here)"),
        ("CHX_UDF_COMMA_A",   "0x283", "liteiclink", "CH_0C/0E (word aligner, bypassed here)"),
        ("CHX_UDF_COMMA_B",   "0x17C", "liteiclink", "CH_0D/0E (word aligner, bypassed here)"),
        # Channel: gearing and FPGA-bridge clocks -------------------------------------------------------------------
        ("CHX_TX_GEAR_MODE",  "0b1",   "liteiclink", "CH_02[2] tx_gear_mode: 1 = 2:1 gearing (20 bits at line/20)"),
        ("CHX_RX_GEAR_MODE",  "0b1",   "liteiclink", "CH_02[3] rx_gear_mode: 1 = 2:1 gearing"),
        ("CHX_FF_TX_H_CLK_EN", "0b1",  "liteiclink", "CH_1F[3] ff_tx_h_clk_en: half-rate TX clock out (FF_TX_PCLK)"),
        ("CHX_FF_TX_F_CLK_DIS", "0b1", "liteiclink", "CH_1F[4] ff_tx_f_clk_dis: full-rate TX clock off"),
        ("CHX_FF_RX_H_CLK_EN", "0b1",  "liteiclink", "CH_1F[1] ff_rx_h_clk_en"),
        ("CHX_FF_RX_F_CLK_DIS", "0b1", "liteiclink", "CH_1F[2] ff_rx_f_clk_dis"),
        ("CHX_SEL_SD_RX_CLK", "0b1",   "liteiclink", "CH_1F[0] sel_sd_rx_clk: 1 = bridge FIFO write clock = recovered "
                                                     "clock (its read clock is FF_RXI_CLK: here the TX clock)"),
        # Channel: receiver --------------------------------------------------------------------------------------------
        ("CHX_RPWDNB",        "0b1",   "liteiclink", "CH_16[0] rpwdnb: 1 = receiver powered up"),
        ("CHX_RTERM_RX",      "0d19",  "liteiclink", "CH_17[4:0] rterm_rx: 10011 = 50 ohm"),
        ("CHX_RXIN_CM",       "0b11",  "liteiclink", "CH_17[7:6] rxin_cm: 11 = CMFB (equalizer input common mode, AC "
                                                     "coupling)"),
        ("CHX_RXTERM_CM",     "0b11",  "liteiclink", "CH_16[7:6] rxterm_cm: 11 = RX input supply (termination CM)"),
        ("CHX_RCV_DCC_EN",    "0b0",   "here",       "CH_16[5] rcv_dcc_en: 0 = AC coupling (PLAN 3.1: 100 nF after "
                                                     "each RX mux)"),
        ("CHX_REQ_EN",        "0b0",   "liteiclink", "CH_19[0] req_en: 0 = equalizer off (short board traces)"),
        ("CHX_RX_RATE_SEL",   "0d10",  "liteiclink", "CH_19[4:1] rx_rate_sel: equalizer pole (unused with req_en 0)"),
        ("CHX_CDR_MAX_RATE",  rate,    "liteiclink", "NOBITS. Table 17.1 CDR_MAX_RATE"),
        ("CHX_RX_DCO_CK_DIV", div,     "liteiclink", f"CH_1A[2:0] rx_dco_ck_div: CDR VCO / {d}"),
        ("CHX_PDEN_SEL",      "0b1",   "liteiclink", "CH_1A[3] pden_sel: 1 = phase detector off while LOS"),
        ("CHX_AUTO_FACQ_EN",  "0b1",   "liteiclink", "undocumented (Clarity value)"),
        ("CHX_AUTO_CALIB_EN", "0b1",   "liteiclink", "undocumented (Clarity value)"),
        ("CHX_DCOATDCFG",     "0b00",  "liteiclink", "undocumented (CDR DCO)"),
        ("CHX_DCOATDDLY",     "0b00",  "liteiclink", "undocumented"),
        ("CHX_DCOBYPSATD",    "0b1",   "liteiclink", "undocumented"),
        ("CHX_DCOCALDIV",     "0b000", "liteiclink", "undocumented"),
        ("CHX_DCOCTLGI",      "0b011", "liteiclink", "undocumented"),
        ("CHX_DCODISBDAVOID", "0b0",   "liteiclink", "undocumented"),
        ("CHX_DCOFLTDAC",     "0b00",  "liteiclink", "undocumented"),
        ("CHX_DCOFTNRG",      "0b001", "liteiclink", "undocumented"),
        ("CHX_DCOIOSTUNE",    "0b010", "liteiclink", "undocumented"),
        ("CHX_DCOITUNE",      "0b00",  "liteiclink", "undocumented"),
        ("CHX_DCOITUNE4LSB",  "0b010", "liteiclink", "undocumented"),
        ("CHX_DCOIUPDNX2",    "0b1",   "liteiclink", "undocumented"),
        ("CHX_DCONUOFLSB",    "0b100", "liteiclink", "undocumented"),
        ("CHX_DCOSCALEI",     "0b01",  "liteiclink", "undocumented"),
        ("CHX_DCOSTARTVAL",   "0b010", "liteiclink", "undocumented"),
        ("CHX_DCOSTEP",       "0b11",  "liteiclink", "undocumented"),
        ("CHX_RLOS_SEL",      "0b1",   "liteiclink", "CH_1B[7] rlos_sel: 1 (TN: 'if the channel is used, set to 1')"),
        ("CHX_RX_LOS_EN",     "0b1",   "liteiclink", "CH_1B[6] rx_los_en: 1 = LOS detector on"),
        ("CHX_RX_LOS_LVL",    "0b100", "liteiclink", "CH_1B[2:0] rx_los_lvl (Table 17.2 RXLOSTHRESHOLD default 4)"),
        ("CHX_RX_LOS_CEQ",    "0b11",  "liteiclink", "CH_1B[4:3] rx_los_ceq"),
        # Channel: transmitter --------------------------------------------------------------------------------------
        ("CHX_TPWDNB",        "0b1",   "liteiclink", "CH_10[0] tpwdnb: 1 = transmitter powered up"),
        ("CHX_TXAMPLITUDE",   "0d1000", "liteiclink", "NOBITS. Table 17.2 TXAMPLITUDE; the slices below set it"),
        ("CHX_RTERM_TX",      "0d19",  "liteiclink", "CH_11[4:0] rterm_tx: 10011 = 50 ohm"),
        ("CHX_TDRV_SLICE0_CUR", "0b011", "liteiclink", "CH_14[2:0]: slice 0, 400 uA"),
        ("CHX_TDRV_SLICE0_SEL", "0b01", "liteiclink", "CH_12[1:0]: slice 0 main data"),
        ("CHX_TDRV_SLICE1_CUR", "0b000", "liteiclink", "CH_14[5:3]: slice 1, 100 uA"),
        ("CHX_TDRV_SLICE1_SEL", "0b00", "liteiclink", "CH_12[3:2]: slice 1 powered down"),
        ("CHX_TDRV_SLICE2_CUR", "0b11", "liteiclink", "CH_14[7:6]: slice 2, 3200 uA"),
        ("CHX_TDRV_SLICE2_SEL", "0b01", "liteiclink", "CH_12[5:4]: slice 2 main data"),
        ("CHX_TDRV_SLICE3_CUR", "0b10", "liteiclink", "CH_13[5:4]: slice 3, 2400 uA"),
        ("CHX_TDRV_SLICE3_SEL", "0b01", "liteiclink", "CH_12[7:6]: slice 3 main data"),
        ("CHX_TDRV_SLICE4_CUR", "0b00", "liteiclink", "CH_13[7:6]: slice 4, 800 uA"),
        ("CHX_TDRV_SLICE4_SEL", "0b00", "liteiclink", "CH_13[1:0]: slice 4 powered down"),
        ("CHX_TDRV_SLICE5_CUR", "0b00", "liteiclink", "CH_15[7:6]: slice 5, 800 uA"),
        ("CHX_TDRV_SLICE5_SEL", "0b00", "liteiclink", "CH_13[3:2]: slice 5 powered down"),
    ]


# SCI master for the whole DCU ------------------------------------------------------------------------------------

class DCUSCI(LiteXModule):
    """Software access to the DCU's registers (TN-02206 Appendix A) through the SCI port: `sel` 0 = channel 0,
    1 = channel 1, 2 = dual registers; write `adr`/`dat_w`, then `ctrl` (1 = read, 2 = write); poll `done`.
    The access cycle is liteiclink's SerDesECP5SCI's (a one-cycle write strobe, a two-cycle read)."""
    def __init__(self):
        self.sel   = CSRStorage(2, description="0: channel 0, 1: channel 1, 2: dual (DL_*) registers.")
        self.adr   = CSRStorage(6, description="Register address (TN-02206 Appendix A).")
        self.dat_w = CSRStorage(8)
        self.ctrl  = CSR(2)
        self.status = CSRStatus(fields=[CSRField("done", size=1), CSRField("dat_r", size=8, offset=8)])

        self.params = {}
        sci_rd, sci_wrn = Signal(), Signal(reset=1)
        rdata = Signal(8)
        dat_r = Signal(8)
        ch0, ch1, aux = Signal(), Signal(), Signal()
        self.comb += [
            ch0.eq(self.sel.storage == 0), ch1.eq(self.sel.storage == 1), aux.eq(self.sel.storage == 2),
            self.status.fields.dat_r.eq(dat_r),
        ]
        self.fsm = fsm = FSM(reset_state="IDLE")
        fsm.act("IDLE",
            self.status.fields.done.eq(~self.ctrl.re),
            If(self.ctrl.re & self.ctrl.r[1], NextState("WRITE")
            ).Elif(self.ctrl.re & self.ctrl.r[0], NextState("READ1"))
        )
        fsm.act("WRITE", sci_wrn.eq(0), NextState("IDLE"))             # one-cycle active-low write strobe
        fsm.act("READ1", sci_rd.eq(1), NextState("READ2"))
        fsm.act("READ2", sci_rd.eq(1), NextValue(dat_r, rdata), NextState("IDLE"))
        self.params.update(
            **{f"i_D_SCIWDATA{n}": self.dat_w.storage[n] for n in range(8)},
            **{f"i_D_SCIADDR{n}":  self.adr.storage[n] for n in range(6)},
            **{f"o_D_SCIRDATA{n}": rdata[n] for n in range(8)},
            i_D_SCIENAUX=aux, i_D_SCISELAUX=aux,
            i_CH0_SCIEN=ch0, i_CH0_SCISEL=ch0, i_CH1_SCIEN=ch1, i_CH1_SCISEL=ch1,
            i_D_SCIRD=sci_rd, i_D_SCIWSTN=sci_wrn,
        )


# Reset sequencing ------------------------------------------------------------------------------------------------

class DCUInit(LiteXModule):
    """TN-02206 15.3: TX PLL lock first, then the SerDes resets, then the PCS resets; the receivers after the
    transmitter, each on its own.  The waits follow Lattice's extended reset logic (FPGA-PB-02001: Tplol = Tcdr =
    2^20 reference-clock cycles), here counted in sys cycles: `t_lock` (2^20 at 62.5 MHz = 16.8 ms) of an
    uninterrupted lock before each release.  Loss of lock is detected within 500 us (TN-02206 Table 8.3).

    Signals in: tx_lol, rx_lol[2], rx_los[2] (DCU outputs, resynchronised here).  Out: the DCU resets, tx_ready,
    rx_ready[2].  `restart` (a pulse) starts again from the TX PLL; `rx_restart[i]` re-acquires one receiver.

    The memories read on the DCU's clock (cores/memgate.py) are shut around every restart: `mem_open` falls, `t_shut`
    sys cycles later come the resets; it rises when the clock has run undisturbed for `t_short` after the last release
    (the serializers' sync toggle), and tx_ready follows `t_shut` later.  `mem_kill` clears the enables without a clock
    while the DCU is in reset.  `mem_shut` (in) keeps them shut: software, or the SoC's own reset on its way.
    A TX PLL that loses lock by itself is seen up to 500 us late: `mem_suspect` then says that the memories were being
    read on a bad clock and should be checked; `mem_clear` clears it."""
    def __init__(self, t_short=1024, t_lock=2**20, use_los=False, t_shut=64):
        self.restart    = Signal()
        self.rx_restart = [Signal(), Signal()]
        self.rx_enable  = [Signal(reset=1), Signal(reset=1)]
        self.tx_lol_i   = Signal()
        self.rx_lol_i   = [Signal(), Signal()]
        self.rx_los_i   = [Signal(), Signal()]

        self.tx_pll_rst = Signal(reset=1)
        self.tx_pcs_rst = Signal(reset=1)
        self.rx_cdr_rst = [Signal(reset=1), Signal(reset=1)]
        self.rx_pcs_rst = [Signal(reset=1), Signal(reset=1)]
        self.tx_ready   = Signal()
        self.rx_ready   = [Signal(), Signal()]
        self.sync_toggle = Signal()
        self.tx_lol, self.rx_lol, self.rx_los = Signal(), [Signal(), Signal()], [Signal(), Signal()]
        self.tx_resets  = Signal(16)
        self.rx_resets  = [Signal(16), Signal(16)]
        self.mem_shut   = Signal()
        self.mem_open   = Signal()
        self.mem_kill   = Signal(reset=1)
        self.mem_suspect, self.mem_clear = Signal(), Signal()
        mem_ok = Signal()
        self.sync += [self.mem_open.eq(mem_ok & ~self.mem_shut),
                      If(self.mem_open & self.tx_lol, self.mem_suspect.eq(1)).Elif(self.mem_clear, self.mem_suspect.eq(0))]

        self.specials += MultiReg(self.tx_lol_i, self.tx_lol)
        for i in range(2):
            self.specials += MultiReg(self.rx_lol_i[i], self.rx_lol[i])
            self.specials += MultiReg(self.rx_los_i[i], self.rx_los[i])

        timer = Signal(max=max(t_short, t_lock) + 1)
        self.fsm = fsm = FSM(reset_state="RESET-ALL")
        fsm.act("RESET-ALL",
            NextValue(self.tx_pll_rst, 1), NextValue(self.tx_pcs_rst, 1), NextValue(self.tx_ready, 0),
            NextValue(mem_ok, 0), NextValue(self.mem_kill, 1),
            NextValue(timer, timer + 1),
            If(timer == t_short, NextValue(timer, 0), NextState("WAIT-TX-PLL"))
        )
        fsm.act("WAIT-TX-PLL",
            NextValue(self.tx_pll_rst, 0),
            If(self.tx_lol, NextValue(timer, 0)).Else(NextValue(timer, timer + 1)),
            If(timer == t_lock, NextValue(timer, 0), NextState("RELEASE-TX-PCS"))
        )
        fsm.act("RELEASE-TX-PCS",
            NextValue(self.tx_pcs_rst, 0), NextValue(self.mem_kill, 0),
            NextValue(timer, timer + 1),
            If(timer == t_short, NextValue(timer, 0),
               NextValue(self.sync_toggle, ~self.sync_toggle),    # both serializers restart at bit 0 (TN 8.9)
               NextState("SYNC"))
        )
        fsm.act("SYNC",
            NextValue(timer, timer + 1),
            If(timer == t_short, NextValue(timer, 0), NextState("OPEN-MEMORIES")),
            If(self.tx_lol, NextValue(timer, 0), NextState("RESET-ALL"))
        )
        fsm.act("OPEN-MEMORIES",
            NextValue(mem_ok, 1),
            NextValue(timer, timer + 1),
            If(timer == t_shut, NextValue(timer, 0), NextValue(self.tx_ready, 1),
               NextValue(self.tx_resets, self.tx_resets + 1), NextState("READY"))
        )
        fsm.act("READY",
            If(self.tx_lol | self.restart, NextValue(timer, 0), NextState("SHUT-MEMORIES"))
        )
        fsm.act("SHUT-MEMORIES",                                   # the clock still runs: the enables fall in step
            NextValue(mem_ok, 0),
            NextValue(timer, timer + 1),
            If(timer == t_shut, NextValue(timer, 0), NextState("RESET-ALL"))
        )

        # One receiver state machine per channel, started once TX is ready.
        for i in range(2):
            rt = Signal(max=max(t_short, t_lock) + 1)
            los = self.rx_los[i] if use_los else 0
            rfsm = FSM(reset_state="HOLD")
            setattr(self.submodules, f"rx{i}_fsm", rfsm)
            rfsm.act("HOLD",
                NextValue(self.rx_cdr_rst[i], 1), NextValue(self.rx_pcs_rst[i], 1), NextValue(self.rx_ready[i], 0),
                NextValue(rt, rt + 1),
                If((rt >= t_short) & self.tx_ready & self.rx_enable[i] & ~los, NextValue(rt, 0),
                   NextState("WAIT-CDR"))
            )
            rfsm.act("WAIT-CDR",
                NextValue(self.rx_cdr_rst[i], 0),
                If(self.rx_lol[i] | los, NextValue(rt, 0)).Else(NextValue(rt, rt + 1)),
                If(rt == t_lock, NextValue(rt, 0), NextState("RELEASE-PCS")),
                If(~self.tx_ready | ~self.rx_enable[i] | self.rx_restart[i], NextValue(rt, 0), NextState("HOLD"))
            )
            rfsm.act("RELEASE-PCS",
                NextValue(self.rx_pcs_rst[i], 0),
                NextValue(rt, rt + 1),
                If(rt == t_short, NextValue(rt, 0), NextValue(self.rx_ready[i], 1),
                   NextValue(self.rx_resets[i], self.rx_resets[i] + 1), NextState("READY"))
            )
            rfsm.act("READY",
                If(self.rx_lol[i] | los | ~self.tx_ready | ~self.rx_enable[i] | self.rx_restart[i],
                   NextValue(rt, 0), NextState("HOLD"))
            )


# The two-channel raw DCU -----------------------------------------------------------------------------------------

class DCURawDual(LiteXModule):
    """DCU `dual` with both channels in raw mode.  Data in the "dp" domain (line rate / 40):
        tx_data[i] (40 bits, bit 0 first on the wire), rx_data[i] (40 bits, bit 0 first received).
    Controls and status in sys: see add_csr()."""
    def __init__(self, platform, refclk, refclk_freq, linerate, tx_pads, rx_pads, dual=0, rx_clock="tx",
                 t_lock=2**20, extra_params=None, channels=(0, 1), clock_master=True):
        """channels: the channels in use (the others powered down, their pads unconnected).  clock_master: this
        DCU's ch0 TX clock makes dp_full and dp; otherwise it borrows them (DCU1: its PLL runs from the same
        LMX2572 through the LMK1D1204's OUT3, so its FIFOs see frequency-locked clocks, as DCU0's RX does)."""
        assert rx_clock in ("tx", "recovered")
        assert clock_master or rx_clock == "tx"
        self.channels = channels
        self.pll = SerDesECP5PLL(refclk, refclk_freq, linerate)
        self.linerate = linerate
        self.word_freq = linerate / 40
        self.dual = dual
        self.rx_clock = rx_clock

        self.tx_data = [Signal(40), Signal(40)]
        self.rx_data = [Signal(40), Signal(40)]
        self.tx_idle = [Signal(), Signal()]        # sys: electrical idle (FFC_EI_EN)
        self.rx_fifo_error = [Signal(), Signal()]
        self.tx_fifo_error = [Signal(), Signal()]

        # Clocks ------------------------------------------------------------------------------------------------
        self.txoutclk = Signal()
        self.init = init = DCUInit(t_lock=t_lock)
        if clock_master:
            self.cd_dp_full = ClockDomain(reset_less=True)
            self.cd_dp = ClockDomain()
            self.comb += self.cd_dp_full.clk.eq(self.txoutclk)
            self.specials += Instance("CLKDIVF", name="dp_clkdivf", p_DIV="2.0",
                i_CLKI=self.txoutclk, i_RST=0, i_ALIGNWD=0, o_CDIVX=self.cd_dp.clk)
            platform.add_period_constraint(self.txoutclk, 1e9 / (linerate / 20))
            self.specials += AsyncResetSynchronizer(self.cd_dp, ~init.tx_ready)

        tx_lol = Signal()
        rx_lol, rx_los = [Signal(), Signal()], [Signal(), Signal()]
        self.comb += init.tx_lol_i.eq(tx_lol)
        for i in range(2):
            self.comb += [init.rx_lol_i[i].eq(rx_lol[i]), init.rx_los_i[i].eq(rx_los[i])]

        # The DCUA instance ------------------------------------------------------------------------------------
        self.table = dcu_parameter_table(self.pll.config)
        params = {}
        for name, value, _, _ in self.table:
            for ch in ([0, 1] if "CHX" in name else [None]):
                params["p_" + (name.replace("CHX", f"CH{ch}") if ch is not None else name)] = value
        if extra_params:
            params.update(extra_params)

        sync_toggle_dp = Signal()
        self.specials += MultiReg(init.sync_toggle, sync_toggle_dp, "dp")
        params.update(
            i_D_FFC_MACROPDB   = 1,
            i_D_FFC_MACRO_RST  = ResetSignal("sys"),
            i_D_FFC_DUAL_RST   = ResetSignal("sys"),
            i_D_REFCLKI        = refclk,
            o_D_FFS_PLOL       = tx_lol,
            i_D_FFC_TRST       = init.tx_pll_rst,
            i_D_FFC_SYNC_TOGGLE = sync_toggle_dp,
        )
        rx_bus = [Signal(24), Signal(24)]
        tx_bus = [Signal(24), Signal(24)]
        self.rxoutclk = [Signal(), Signal()]
        for ch in range(2):
            if ch not in channels:
                params.update({f"i_CH{ch}_FFC_RXPWDNB": 0, f"i_CH{ch}_FFC_TXPWDNB": 0})
                continue
            ei = Signal()
            self.specials += MultiReg(self.tx_idle[ch], ei, "dp")
            params.update({
                f"i_CH{ch}_HDINP": rx_pads[ch].p, f"i_CH{ch}_HDINN": rx_pads[ch].n,
                f"o_CH{ch}_HDOUTP": tx_pads[ch].p, f"o_CH{ch}_HDOUTN": tx_pads[ch].n,
                f"i_CH{ch}_FFC_RXPWDNB": 1, f"i_CH{ch}_FFC_TXPWDNB": 1,
                f"i_CH{ch}_FFC_RRST": init.rx_cdr_rst[ch],
                f"i_CH{ch}_FFC_LANE_RX_RST": init.rx_pcs_rst[ch],
                f"i_CH{ch}_FFC_LANE_TX_RST": init.tx_pcs_rst,
                f"i_CH{ch}_RX_REFCLK": refclk,
                f"i_CH{ch}_FF_TXI_CLK": ClockSignal("dp_full"),
                f"i_CH{ch}_FF_RXI_CLK": ClockSignal("dp_full") if rx_clock == "tx" else self.rxoutclk[ch],
                f"o_CH{ch}_FF_RX_PCLK": self.rxoutclk[ch],
                f"o_CH{ch}_FFS_RLOS": rx_los[ch],
                f"o_CH{ch}_FFS_RLOL": rx_lol[ch],
                f"o_CH{ch}_FFS_RXFBFIFO_ERROR": self.rx_fifo_error[ch],
                f"o_CH{ch}_FFS_TXFBFIFO_ERROR": self.tx_fifo_error[ch],
                f"i_CH{ch}_FFC_SIGNAL_DETECT": 0,
                f"i_CH{ch}_FFC_ENABLE_CGALIGN": 0,
                f"i_CH{ch}_FFC_EI_EN": ei,
                f"i_CH{ch}_FFC_SB_PFIFO_LP": 0,
                f"i_CH{ch}_FFC_PFIFO_CLR": 0,
                f"i_CH{ch}_FFC_FB_LOOPBACK": 0,
                **{f"o_CH{ch}_FF_RX_D_{n}": rx_bus[ch][n] for n in range(24)},
                **{f"i_CH{ch}_FF_TX_D_{n}": tx_bus[ch][n] for n in range(24)},
            })
        if clock_master:
            params["o_CH0_FF_TX_PCLK"] = self.txoutclk

        self.sci = DCUSCI()
        params.update(self.sci.params)
        self.params = params

        # Datapath: liteiclink's gearboxes between dp (40 bits) and dp_full (20 bits) ------------------------------
        for ch in channels:
            tx_d = Signal(40)
            self.sync.dp += tx_d.eq(self.tx_data[ch])               # registered before the 250 MHz domain
            txg = SerDesECP5TXGearbox(cd_full="dp_full", cd_half="dp")
            setattr(self.submodules, f"tx_gearbox{ch}", txg)
            self.comb += [
                txg.sink.eq(tx_d),
                tx_bus[ch][0:10].eq(txg.source[0:10]),             # first byte (TN-02206 Table 7.3, 10BSER)
                tx_bus[ch][12:22].eq(txg.source[10:20]),           # second byte
            ]
            if rx_clock == "tx":
                rxg = SerDesECP5RXGearbox(cd_full="dp_full", cd_half="dp")
                setattr(self.submodules, f"rx_gearbox{ch}", rxg)
                self.comb += rxg.sink.eq(Cat(rx_bus[ch][0:10], rx_bus[ch][12:22]))
                self.sync.dp += self.rx_data[ch].eq(rxg.source)
            else:
                # Fallback: the recovered clock in the fabric, then an elastic crossing into dp (not built by
                # default; it adds two global clocks).
                from migen.genlib.fifo import AsyncFIFO
                cd = ClockDomain(f"rx{ch}_full", reset_less=True)
                setattr(self, f"cd_rx{ch}_full", cd)
                self.comb += cd.clk.eq(self.rxoutclk[ch])
                platform.add_period_constraint(self.rxoutclk[ch], 1e9 / (linerate / 20))
                rx20 = Signal(20)
                half = Signal()
                hold = Signal(20)
                fifo = ClockDomainsRenamer({"write": f"rx{ch}_full", "read": "dp"})(AsyncFIFO(40, 8))
                setattr(self.submodules, f"rx_fifo{ch}", fifo)
                sync = getattr(self.sync, f"rx{ch}_full")
                sync += [rx20.eq(Cat(rx_bus[ch][0:10], rx_bus[ch][12:22])), half.eq(~half),
                         If(~half, hold.eq(rx20))]
                self.comb += [fifo.we.eq(half), fifo.din.eq(Cat(hold, rx20)), fifo.re.eq(fifo.readable)]
                self.sync.dp += If(fifo.readable, self.rx_data[ch].eq(fifo.dout))

    def add_csr(self, tx_idle_reset=0):
        """CSRs (sys): status, restarts, electrical idle, and the per-lane FIFO error flags (sticky)."""
        init = self.init
        en = sum(1 << c for c in self.channels)
        self._control = CSRStorage(fields=[
            CSRField("restart", size=1, pulse=True, description="Restart the whole DCU from the TX PLL."),
            CSRField("rx_restart", size=2, offset=1, pulse=True, description="Re-acquire receiver 0 / 1."),
            CSRField("rx_enable", size=2, offset=4, reset=en, description="Receivers enabled."),
            CSRField("tx_idle", size=2, offset=8, reset=tx_idle_reset, description="TX electrical idle, lane 0 / 1."),
            CSRField("clear", size=1, offset=12, pulse=True, description="Clear the sticky error flags."),
            CSRField("mem_shut", size=1, offset=16, description="Keep the memories read on this DCU's clock shut (the "
                     "pattern source then sends zeros): set it before anything that may disturb that clock without a "
                     "restart, such as a new setting of the LMX2572 or of the TX PLL over the SCI."),
        ])
        self._status = CSRStatus(fields=[
            CSRField("tx_ready", size=1), CSRField("rx_ready", size=2, offset=1),
            CSRField("tx_lol", size=1, offset=4), CSRField("rx_lol", size=2, offset=5),
            CSRField("rx_los", size=2, offset=7),
            CSRField("rx_fifo_err", size=2, offset=9, description="Sticky: RX bridge FIFO error seen."),
            CSRField("tx_fifo_err", size=2, offset=11, description="Sticky: TX bridge FIFO error seen."),
            CSRField("mem_open", size=1, offset=13, description="The memories on this DCU's clock may be read."),
            CSRField("mem_suspect", size=1, offset=14, description="Sticky: the TX PLL lost lock while they were being "
                     "read: write the patterns again and check the NCO tables."),
            CSRField("tx_fsm", size=3, offset=16, description="0 reset, 1 wait TX PLL, 2 release TX PCS, 3 sync, "
                     "4 ready, 5 opening the memories, 6 shutting them."),
            CSRField("linerate_mbps", size=13, offset=19),
        ])
        self._resets = CSRStatus(32, description="[15:0] TX initialisations, [23:16] RX0, [31:24] RX1 (mod 256).")
        self.comb += [
            init.restart.eq(self._control.fields.restart),
            init.rx_restart[0].eq(self._control.fields.rx_restart[0]),
            init.rx_restart[1].eq(self._control.fields.rx_restart[1]),
            init.rx_enable[0].eq(self._control.fields.rx_enable[0]),
            init.rx_enable[1].eq(self._control.fields.rx_enable[1]),
            self.tx_idle[0].eq(self._control.fields.tx_idle[0]),
            self.tx_idle[1].eq(self._control.fields.tx_idle[1]),
            If(self._control.fields.mem_shut, init.mem_shut.eq(1)),          # soc.py asks through the same signal
            init.mem_clear.eq(self._control.fields.clear),
            self._resets.status.eq(Cat(init.tx_resets, init.rx_resets[0][:8], init.rx_resets[1][:8])),
        ]
        sticky_rx, sticky_tx = Signal(2), Signal(2)
        errs_rx, errs_tx = Signal(2), Signal(2)
        self.specials += MultiReg(Cat(*self.rx_fifo_error), errs_rx)
        self.specials += MultiReg(Cat(*self.tx_fifo_error), errs_tx)
        self.sync += [
            If(self._control.fields.clear, sticky_rx.eq(0), sticky_tx.eq(0)
            ).Else(sticky_rx.eq(sticky_rx | (errs_rx & Cat(*init.rx_ready))),
                   sticky_tx.eq(sticky_tx | (errs_tx & Replicate(init.tx_ready, 2))))
        ]
        self.comb += [
            self._status.fields.tx_ready.eq(init.tx_ready),
            self._status.fields.rx_ready.eq(Cat(*init.rx_ready)),
            self._status.fields.tx_lol.eq(init.tx_lol),
            self._status.fields.rx_lol.eq(Cat(*init.rx_lol)),
            self._status.fields.rx_los.eq(Cat(*init.rx_los)),
            self._status.fields.rx_fifo_err.eq(sticky_rx),
            self._status.fields.tx_fifo_err.eq(sticky_tx),
            self._status.fields.mem_open.eq(init.mem_open),
            self._status.fields.mem_suspect.eq(init.mem_suspect),
            self._status.fields.tx_fsm.eq(
                Mux(init.fsm.ongoing("READY"), 4, Mux(init.fsm.ongoing("SYNC"), 3,
                Mux(init.fsm.ongoing("RELEASE-TX-PCS"), 2, Mux(init.fsm.ongoing("WAIT-TX-PLL"), 1,
                Mux(init.fsm.ongoing("OPEN-MEMORIES"), 5, Mux(init.fsm.ongoing("SHUT-MEMORIES"), 6, 0))))))),
            self._status.fields.linerate_mbps.eq(int(self.linerate / 1e6) & 0x1fff),
        ]

    def do_finalize(self):
        self.specials.dcu = Instance("DCUA", **self.params)
        self.dcu.attr.add(("LOC", f"DCU{self.dual}"))
