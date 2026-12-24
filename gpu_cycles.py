"""Nyalain GPU buat render Cycles, dan berhenti kalau GPU-nya nggak kepakai.

Tiga cara pakai:
  1. render.sh dan jalan.py manggil ini sendiri. Skrip film nggak perlu diubah.
  2. Dari skrip bpy sendiri:   import gpu_cycles; gpu_cycles.pasang()
  3. Dari Blender biasa:       blender -b film.blend -P gpu_cycles.py -o //fr/#### -a

Setelannya dipasang ulang tiap kali render mulai, jadi tetap menang walau filmnya
nyetel device = 'CPU' sendiri atau manggil read_factory_settings().

Yang diubah: device ke GPU (OptiX, cadangannya CUDA), denoiser jalan di GPU,
persistent data nyala. Yang TIDAK diubah: jumlah sampel, ukuran, warna, cahaya.

Environment:
  RC_SAMPEL=8        paksa jumlah sampel
  RC_DENOISER=gpu    gpu | cpu | mati | film (film = jangan disentuh)
  RC_PERSISTEN=1     1 | 0 | film
  RC_BOLEH_CPU=1     jangan berhenti walau nggak ada GPU (buat ngetes di laptop)
  RC_LOG=file        catat waktu tiap tahap, dibaca ukur.py dan render.sh
  RC_STOP=8          berhenti sesudah 8 gambar

Jangan ganti nama file ini jadi gpu.py: Blender punya modul sendiri yang namanya gpu.
"""
import json
import os
import sys
import threading
import time

import bpy
from bpy.app.handlers import persistent

KELUAR_TANPA_GPU = 3
KELUAR_ERROR_GPU = 4

_hitung = {'gambar': 0}
_info = {}
_catat = {'tahap': [('proses', time.time())]}


def _mati(kode, pesan):
    print(f'\nRC_ERROR {pesan}', file=sys.stderr, flush=True)
    sys.stdout.flush()
    os._exit(kode)


def keluar(kode=0):
    """Tutup proses tanpa beres-beres Blender. Di Blender 4.5, bpy kadang macet selamanya waktu ditutup biasa."""
    try:
        threading._shutdown()  # tunggu thread milik film, misalnya yang masih nyimpen gambar
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(kode)


def _atur(o, nama, nilai):
    """Ubah cuma kalau beda. Nulis ulang nilai yang sama bikin Blender nyiapin adegan dari awal."""
    if hasattr(o, nama) and getattr(o, nama) != nilai:
        setattr(o, nama, nilai)


def cari_gpu():
    """Nyalain GPU di preferences. Balikannya 'OPTIX', 'CUDA', atau None."""
    p = bpy.context.preferences.addons['cycles'].preferences
    for jenis in ('OPTIX', 'CUDA'):
        if p.compute_device_type == jenis and any(d.type == jenis and d.use for d in p.devices):
            return jenis
    for jenis in ('OPTIX', 'CUDA'):
        try:
            p.compute_device_type = jenis
        except TypeError:
            continue
        p.refresh_devices()
        if any(d.type == jenis for d in p.devices):
            for d in p.devices:
                d.use = d.type == jenis
            _info['gpu'] = next(d.name for d in p.devices if d.type == jenis)
            return jenis
    return None


def _eevee_di_gpu():
    import gpu
    try:
        gpu.init()
    except Exception:
        pass
    try:
        nama = gpu.platform.renderer_get()
    except Exception as e:
        nama = f'nggak kebaca ({e})'
    _info['gpu'] = nama
    return not any(x in nama.lower() for x in ('llvmpipe', 'softpipe', 'swrast', 'nggak kebaca'))


def pasang_ke(sc):
    """Setel satu scene. Dipanggil sendiri tiap render mulai."""
    if sc.render.engine != 'CYCLES':
        if 'mesin' not in _info:
            _info['mesin'] = sc.render.engine
            ok = _eevee_di_gpu()
            print(f"RC_GPU {sc.render.engine} | {_info['gpu']}", flush=True)
            if not ok and not os.environ.get('RC_BOLEH_CPU'):
                _mati(KELUAR_TANPA_GPU, f"{sc.render.engine} jalan di CPU ({_info['gpu']}). Jalanin ./siap.sh dulu.")
        return
    c = sc.cycles
    jenis = cari_gpu()
    if jenis is None:
        if not os.environ.get('RC_BOLEH_CPU'):
            _mati(KELUAR_TANPA_GPU, 'GPU nggak ketemu. Di Colab: Runtime > Change runtime type > pilih GPU. '
                                    'Buat ngetes tanpa GPU: RC_BOLEH_CPU=1')
        _atur(c, 'device', 'CPU')
    else:
        _atur(c, 'device', 'GPU')
    mau = os.environ.get('RC_DENOISER', 'gpu')
    if mau == 'mati':
        _atur(c, 'use_denoising', False)
    elif mau != 'film' and c.use_denoising:
        # OptiX denoiser gagal di Colab: "Failed to create OptiX denoiser". OpenImageDenoise jalan di GPU juga.
        _atur(c, 'denoiser', 'OPENIMAGEDENOISE')
        _atur(c, 'denoising_use_gpu', mau == 'gpu' and jenis is not None)
    mau = os.environ.get('RC_PERSISTEN', '1')
    if mau != 'film':
        _atur(sc.render, 'use_persistent_data', mau == '1')
    if os.environ.get('RC_SAMPEL'):
        _atur(c, 'samples', int(os.environ['RC_SAMPEL']))
    if 'mesin' not in _info:
        _info['mesin'] = 'CYCLES'
        print(f"RC_GPU CYCLES {jenis or 'CPU'} | {_info.get('gpu', '-')} | sampel {c.samples} | denoiser "
              f"{('GPU' if c.denoising_use_gpu else 'CPU') if c.use_denoising else 'mati'} | persistent data "
              f"{'nyala' if sc.render.use_persistent_data else 'mati'}", flush=True)


# ---------------------------------------------------------------- catatan waktu
def _cap(nama):
    _catat['tahap'].append((nama, time.time()))


def _akhir():
    return _catat['tahap'][-1][0] if _catat['tahap'] else None


@persistent
def _init(sc, *_):
    pasang_ke(sc if isinstance(sc, bpy.types.Scene) else bpy.context.scene)


@persistent
def _mulai(*_):
    if _akhir() != 'mulai':
        _cap('mulai')


@persistent
def _status(teks, *_):
    if not isinstance(teks, str):
        return
    kecil = teks.lower()
    if any(x in kecil for x in ('out of memory', 'cuda error', 'optix error', 'failed to create')):
        if not os.environ.get('RC_BOLEH_CPU'):
            _mati(KELUAR_ERROR_GPU, f'GPU error, gambar ini nggak disimpan: {teks.strip()[-200:]}')
    if ('Sample ' in teks or 'Rendering ' in teks) and _akhir() == 'mulai':
        _cap('sampel')
    elif 'Finished' in teks and _akhir() == 'sampel':
        _cap('selesai')


@persistent
def _beres(*_):
    """Dipanggil sesudah file ditulis, dan sekali lagi waktu render ditutup. Yang kedua dilewati."""
    if _akhir() in ('beres', 'proses', None):
        return
    _cap('beres')
    _hitung['gambar'] += 1
    f = os.environ.get('RC_LOG')
    if f:
        with open(f, 'a') as b:
            b.write(json.dumps(_catat['tahap']) + '\n')
    _catat['tahap'] = _catat['tahap'][-1:]
    n = os.environ.get('RC_STOP')
    if n and _hitung['gambar'] >= int(n):
        sys.stdout.flush()
        os._exit(0)


def pasang():
    """Pasang sekali di awal. Sesudah ini semua render otomatis pakai GPU."""
    h = bpy.app.handlers
    for daftar, f in ((h.render_init, _init), (h.render_pre, _mulai), (h.render_stats, _status),
                      (h.render_write, _beres), (h.render_complete, _beres)):
        if f not in daftar:
            daftar.append(f)


if __name__ == '__main__':
    pasang()
