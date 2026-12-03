"""Small static-analysis helpers for the decrypted Boku 3 EBOOT (PPC64 big-endian, 32-bit pointers).

usage: python ppc.py [--elf work/EBOOT.elf] <command> ...
  dis <start> <end>           disassemble a virtual-address range
  ctx <addr> [before] [after] disassemble around an address (instruction counts, default 12/12)
  callers <addr> ...          direct `bl` call sites of each function
  refs <value> ...            file places (as virtual addresses) holding a 32-bit big-endian value (OPDs, tables)
  toc <r2off> <slot> ...      resolve a module TOC base (*(r2+r2off), e.g. -0x7df0) and the pointers in its slots
  xref <base> <disp>          loads of TOC slot base+disp (e.g. 67f2c8 -7f44) and how the pointer is used next
                              (walks back to the r30 load but stops at a blr, so loads after a mid-function
                              return are missed)
Addresses are hex. Needs capstone and pyelftools (pip install capstone pyelftools).
Notes: functions keep their module TOC base in r30, loaded with `lwz r30, -0x7df0(r2)`; r2 = 0x6be8a8.
"""
import argparse, re, struct, sys
from capstone import Cs, CS_ARCH_PPC, CS_MODE_64, CS_MODE_BIG_ENDIAN
from elftools.elf.elffile import ELFFile

R2 = 0x6be8a8
BLR = 0x4e800020


class Elf:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
            f.seek(0)
            self.segs = [(s.header.p_vaddr, s.header.p_offset, s.header.p_filesz, s.header.p_flags)
                         for s in ELFFile(f).iter_segments()
                         if s.header.p_type == 'PT_LOAD' and s.header.p_filesz]
        va, off, sz, _ = next(s for s in self.segs if s[3] & 1)  # executable segment
        self.text = (va, off, sz)
        self.words = struct.unpack_from(">%dI" % (sz // 4), self.data, off)
        self.md = Cs(CS_ARCH_PPC, CS_MODE_64 | CS_MODE_BIG_ENDIAN)

    def v2o(self, v):
        for va, off, sz, _ in self.segs:
            if va <= v < va + sz: return off + v - va

    def o2v(self, o):
        for va, off, sz, _ in self.segs:
            if off <= o < off + sz: return va + o - off

    def u32(self, v):
        o = self.v2o(v)
        return None if o is None else struct.unpack_from(">I", self.data, o)[0]

    def dis(self, a, b):
        o = self.v2o(a)
        return [f"{i.address:8x}: {i.mnemonic:8s} {i.op_str}" for i in self.md.disasm(self.data[o:o + b - a], a)]

    def callers(self, t):
        va = self.text[0]
        out = []
        for i, w in enumerate(self.words):
            if w >> 26 == 18 and (w & 3) == 1:
                li = w & 0x03fffffc
                if li & 0x02000000: li -= 0x04000000
                if va + 4 * i + li == t: out.append(va + 4 * i)
        return out

    def refs(self, value):
        return [self.o2v(m.start()) for m in re.finditer(re.escape(value.to_bytes(4, "big")), self.data) if m.start() % 4 == 0]

    def xref(self, base, disp):
        """Loads `lwz rT, disp(rA)` where rA was last loaded from an r2 slot holding `base`."""
        good = {d for d in range(-0x8000, 0x8000, 4) if self.u32(R2 + d) == base}
        W, va = self.words, self.text[0]
        for i, w in enumerate(W):
            if w >> 26 != 32 or (w & 0xffff) != (disp & 0xffff): continue
            ra, rt = (w >> 16) & 31, (w >> 21) & 31
            for j in range(i - 1, max(0, i - 400), -1):
                x = W[j]
                if x >> 26 == 32 and (x >> 21) & 31 == ra and (x >> 16) & 31 == 2:
                    d = x & 0xffff
                    if (d - 0x10000 if d & 0x8000 else d) in good:
                        a = va + 4 * i
                        nxt = [l for l in self.dis(a + 4, a + 36) if f"(r{rt})" in l]
                        yield a, rt, nxt[:3]
                    break
                if x == BLR: break


def selfcheck():
    md = Cs(CS_ARCH_PPC, CS_MODE_64 | CS_MODE_BIG_ENDIAN)
    i = next(md.disasm(bytes.fromhex("38e00001"), 0))
    assert (i.mnemonic, i.op_str) == ("li", "r7, 1"), (i.mnemonic, i.op_str)


def h(s): return int(s, 16)


if __name__ == "__main__":
    selfcheck()
    argv = sys.argv[1:]  # parsed by hand: negative hex like -7f44 must stay positional
    import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import paths
    elf = str(paths.WORK / "EBOOT.elf")
    if argv[:1] == ["--elf"]: elf, argv = argv[1], argv[2:]
    if not argv: sys.exit(__doc__)
    a = argparse.Namespace(cmd=argv[0], args=argv[1:])
    e = Elf(elf)
    if a.cmd == "dis":
        print("\n".join(e.dis(h(a.args[0]), h(a.args[1]))))
    elif a.cmd == "ctx":
        v = h(a.args[0]); bf = int(a.args[1]) if len(a.args) > 1 else 12; af = int(a.args[2]) if len(a.args) > 2 else 12
        print("\n".join(e.dis(v - 4 * bf, v + 4 * af)))
    elif a.cmd == "callers":
        for t in a.args: print(t, [hex(x) for x in e.callers(h(t))])
    elif a.cmd == "refs":
        for t in a.args: print(t, [hex(x) for x in e.refs(h(t))])
    elif a.cmd == "toc":
        base = e.u32(R2 + h(a.args[0])); print("base", hex(base))
        for s in a.args[1:]:
            ptr = e.u32(base + h(s)); print(s, "->", hex(ptr) if ptr is not None else None)
    elif a.cmd == "xref":
        for addr, rt, nxt in e.xref(h(a.args[0]), h(a.args[1])): print(hex(addr), f"r{rt}", nxt)
    else:
        sys.exit(__doc__)
