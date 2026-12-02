#!/usr/bin/env python3
"""ngspice_lib.py - run an ngspice deck through libngspice (no ngspice binary is installed on bell; KiCad 10's
AppDir carries the shared library and its code models).  Shared by both boards (sim/spice; simulation agent S5,
2026-12-01).

    import ngspice_lib as NG
    ng = NG.Ngspice()                       # NGSPICE_LIB / NGSPICE_CM override the library and its code-model folder
    ng.load(deck_text)                      # a netlist (title line first, .end last); PSpice compatibility is on
    ng.cmd("ac dec 100 10 100meg")
    f, v = ng.vec("frequency"), ng.vec("v(out)")       # numpy arrays (complex after an AC analysis)
    print(ng.log[-20:])                     # ngspice's own messages

One Ngspice() a process: libngspice keeps global state.  Vendor model files are never in the repository (datasheets/
is not committed): a deck .includes them from datasheets/spice/, and docs/TO_FETCH.md lists the ones not held.
"""
import ctypes as C
import os

import numpy as np

_KICAD = os.path.expanduser("~/.local/kicad10/AppDir/shared/lib")
LIB = os.environ.get("NGSPICE_LIB") or next((p for p in (os.path.join(_KICAD, "libngspice.so.0"), "libngspice.so.0",
                                                      "libngspice.so") if os.path.sep not in p or os.path.exists(p)))
CM = os.environ.get("NGSPICE_CM") or os.path.join(_KICAD, "ngspice")


class _Complex(C.Structure):
    _fields_ = [("re", C.c_double), ("im", C.c_double)]


class _VecInfo(C.Structure):
    _fields_ = [("v_name", C.c_char_p), ("v_type", C.c_int), ("v_flags", C.c_short), ("v_realdata", C.POINTER(C.c_double)),
                ("v_compdata", C.POINTER(_Complex)), ("v_length", C.c_int)]


class Ngspice:
    def __init__(self, compat="psa", codemodels=("analog", "spice2poly", "table", "xtradev")):
        self.log = []
        self.lib = C.CDLL(LIB)
        self._cb = [C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)(self._char),
                    C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)(lambda s, i, u: 0),
                    C.CFUNCTYPE(C.c_int, C.c_int, C.c_bool, C.c_bool, C.c_int, C.c_void_p)(self._exit),
                    C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_int, C.c_int, C.c_void_p)(lambda a, n, i, u: 0),
                    C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_int, C.c_void_p)(lambda a, i, u: 0),
                    C.CFUNCTYPE(C.c_int, C.c_bool, C.c_int, C.c_void_p)(lambda b, i, u: 0)]
        self.lib.ngSpice_Init(*self._cb, None)
        self.lib.ngGet_Vec_Info.restype = C.POINTER(_VecInfo)
        self.lib.ngSpice_Command.argtypes = [C.c_char_p]
        for m in codemodels:                       # PSpice's VSWITCH becomes an XSPICE aswitch: analog.cm
            p = os.path.join(CM, m + ".cm")
            if os.path.exists(p):
                self.cmd("codemodel " + p)
        if compat:
            self.cmd("set ngbehavior=" + compat)

    def _char(self, s, i, u):
        self.log.append(s.decode(errors="replace"))
        return 0

    def _exit(self, status, immediate, quit_, ident, u):
        self.log.append("ngspice asked to exit (status %d)" % status)
        return 0

    def cmd(self, c):
        return self.lib.ngSpice_Command(c.encode())

    def load(self, deck):
        lines = [l.encode() for l in deck.strip("\n").split("\n")]
        arr = (C.c_char_p * (len(lines) + 1))(*lines, None)
        n0 = len(self.log)
        r = self.lib.ngSpice_Circ(arr)
        err = [l for l in self.log[n0:] if "rror" in l and "no error" not in l.lower()]
        if r or err:
            raise RuntimeError("ngspice: the deck did not load:\n" + "\n".join(self.log[n0:][-25:]))

    def vec(self, name):
        p = self.lib.ngGet_Vec_Info(name.encode())
        if not p:
            raise KeyError("ngspice: no vector %s" % name)
        v = p.contents
        if v.v_compdata:
            return np.array([complex(v.v_compdata[k].re, v.v_compdata[k].im) for k in range(v.v_length)])
        return np.array([v.v_realdata[k] for k in range(v.v_length)])

    def vectors(self):
        """The names of the current plot's vectors."""
        self.lib.ngSpice_CurPlot.restype = C.c_char_p
        self.lib.ngSpice_AllVecs.restype = C.POINTER(C.c_char_p)
        self.lib.ngSpice_AllVecs.argtypes = [C.c_char_p]
        v, out, k = self.lib.ngSpice_AllVecs(self.lib.ngSpice_CurPlot()), [], 0
        while v and v[k]:
            out.append(v[k].decode())
            k += 1
        return out

    def errors(self, since=0):
        return [l for l in self.log[since:] if "rror" in l or "singular" in l.lower() or "abort" in l.lower()]
