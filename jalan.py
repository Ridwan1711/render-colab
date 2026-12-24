"""Jalanin skrip film bpy apa adanya, tapi rendernya dipaksa pakai GPU.

  python3 jalan.py film.py argumen film ...

Sama persis kayak `python3 film.py argumen ...`, cuma gpu_cycles.py dipasang dulu.
"""
import os
import runpy
import sys

if len(sys.argv) < 2:
    sys.exit(__doc__)
sini = os.path.dirname(os.path.abspath(__file__))
film = os.path.abspath(sys.argv[1])
sys.path.insert(0, sini)
import gpu_cycles  # noqa: E402

gpu_cycles.pasang()
sys.path.remove(sini)
sys.path.insert(0, os.path.dirname(film))
sys.argv = [film] + sys.argv[2:]
kode = 0
try:
    runpy.run_path(film, run_name='__main__')
except SystemExit as e:
    kode = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    if isinstance(e.code, str):
        print(e.code, file=sys.stderr)
gpu_cycles.keluar(kode)
