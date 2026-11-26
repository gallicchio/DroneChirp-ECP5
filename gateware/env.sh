# Source this file (". ./env.sh") before any build or test.  Every path can be overridden from the environment.
#   LITEX_TREE  the LiteX, Migen and lite* sources (the ECP5-2ADC-2DAC tutorial's tree)
#   LITEX_VENV  a Python venv with LiteX's own dependencies (pyyaml, meson, ninja, ...); the tutorial's
#   RISCV_GCC   the bare-metal RISC-V compiler's bin/
#   OSS_CAD_SUITE  Yosys, nextpnr-ecp5, ecppack, iverilog, verilator, openFPGALoader
# Nothing is installed: LiteX comes from LITEX_TREE through PYTHONPATH, ahead of anything in the venv.
export LITEX_TREE="${LITEX_TREE:-$HOME/tmp/ecp5-2adc-2dac-tutorial/tools/litex}"
export LITEX_VENV="${LITEX_VENV:-$HOME/tmp/ecp5-2adc-2dac-tutorial/tools/venv}"
export RISCV_GCC="${RISCV_GCC:-$HOME/tmp/ecp5-2adc-2dac-tutorial/tools/xpack-riscv-none-elf-gcc-14.3.0-1/bin}"
export OSS_CAD_SUITE="${OSS_CAD_SUITE:-/home/jason/mudd/133electronics/icepi-zero-dac-adc/tools/oss-cad-suite}"
_pp=""
for p in litex migen liteeth litedram liteiclink litespi litei2c litescope \
         pythondata-cpu-vexriscv pythondata-software-picolibc pythondata-software-compiler_rt; do
    _pp="$_pp:$LITEX_TREE/$p"
done
export PYTHONPATH="${_pp#:}${PYTHONPATH:+:$PYTHONPATH}"     # not gateware/ itself: scripts add it
export PATH="$LITEX_VENV/bin:$RISCV_GCC:$OSS_CAD_SUITE/bin:$PATH"
export PYTHON="$LITEX_VENV/bin/python3"
unset _pp
