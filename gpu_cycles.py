"""Nyalain GPU + CPU paralel + mode Turbo buat render Cycles, dan berhenti kalau GPU nggak kepakai.

Tiga cara pakai:
  1. render.sh dan jalan.py manggil ini sendiri. Skrip film nggak perlu diubah.
  2. Dari skrip bpy sendiri:   import gpu_cycles; gpu_cycles.pasang()
  3. Dari Blender biasa:       blender -b film.blend -P gpu_cycles.py -o //fr/#### -a

Setelannya dipasang ulang tiap kali render mulai, jadi tetap menang walau filmnya
nyetel device = 'CPU' sendiri atau manggil read_factory_settings().

Default bawaan (mode Turbo aktif):
  - Cycles pakai GPU (OptiX, cadangannya CUDA) + CPU paralel (hybrid).
  - Denoiser OpenImageDenoise jalan di GPU, persistent data nyala.
  - Max bounces 4 (diffuse 2, glossy 2, transmission 2, volume 0), caustics mati,
    adaptive sampling 0.05.
  - Resolusi >= 1280px otomatis diskala 2/3 (1080x1920 -> 720x1280) buat di-upscale gabung.sh.
  - Kompresi PNG diset 0 (tanpa beban CPU) supaya simpan gambar ~10x lebih cepat.

Environment:
  RC_TURBO=1         1 = mode Turbo aktif (default), 0 = matikan semua optimasi Turbo
  RC_HYBRID=1        1 = GPU + CPU jalan paralel di Cycles (default), 0 = GPU saja
  RC_PAKSA_CPU=1     paksa proses ini jadi worker CPU paralel (tanpa error kode 3)
  RC_CPU_THREADS=N   batas thread CPU per proses (otomatis dibagi kalau RC_PROSES > 1)
  RC_PROSES=N        total proses barengan (diisi otomatis oleh render.sh)
  RC_ENGINE=         kosong (ikut film) | eevee (pindah ke EEVEE Next di GPU)
  RC_SKALA=auto      auto (2/3 kalau >= 1280px saat Turbo) | 100 | angka persen lain
  RC_ADAPTIVE=0.05   threshold adaptive sampling saat Turbo (0 = matikan)
  RC_BOUNCES=4       max_bounces saat Turbo
  RC_FORMAT=auto     auto (PNG kompresi 0 saat Turbo) | jpeg | png0 | film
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


def cari_gpu(hybrid=None):
    """Nyalain GPU (+ CPU kalau hybrid) di preferences. Balikannya 'OPTIX', 'CUDA', atau None."""
    if hybrid is None:
        hybrid = os.environ.get('RC_HYBRID', '1') != '0'
    p = bpy.context.preferences.addons['cycles'].preferences
    for jenis in ('OPTIX', 'CUDA'):
        if p.compute_device_type == jenis and any(d.type == jenis and d.use for d in p.devices):
            ada_cpu = any(d.type == 'CPU' for d in p.devices)
            cpu_nyala = any(d.type == 'CPU' and d.use for d in p.devices)
            if not ada_cpu or cpu_nyala == hybrid:
                _info.setdefault('gpu', next(d.name for d in p.devices if d.type == jenis))
                _info['hybrid'] = hybrid and cpu_nyala
                return jenis
    for jenis in ('OPTIX', 'CUDA'):
        try:
            p.compute_device_type = jenis
        except TypeError:
            continue
        p.refresh_devices()
        if any(d.type == jenis for d in p.devices):
            for d in p.devices:
                d.use = (d.type == jenis) or (hybrid and d.type == 'CPU')
            _info['gpu'] = next(d.name for d in p.devices if d.type == jenis)
            _info['hybrid'] = hybrid and any(d.type == 'CPU' and d.use for d in p.devices)
            return jenis
    _info['hybrid'] = False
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


def _atur_thread_cpu(sc):
    """Bagi thread CPU biar beberapa proses hybrid/CPU nggak rebutan core."""
    t_env = os.environ.get('RC_CPU_THREADS')
    try:
        n_proses = max(1, int(os.environ.get('RC_PROSES', '1') or 1))
    except ValueError:
        n_proses = 1
    total_core = os.cpu_count() or 1
    if t_env:
        threads = max(1, int(t_env))
        _atur(sc.render, 'threads_mode', 'FIXED')
        _atur(sc.render, 'threads', threads)
        return threads
    if n_proses > 1:
        threads = max(1, total_core // n_proses)
        _atur(sc.render, 'threads_mode', 'FIXED')
        _atur(sc.render, 'threads', threads)
        return threads
    return total_core


def _pasang_turbo(sc, turbo):
    """Pasang optimasi speed bawaan: resolusi 2/3 (>=1280px), PNG kompresi 0 / JPEG 95."""
    r = sc.render
    s = r.image_settings
    if not _info.get('skala_done'):
        skala_env = os.environ.get('RC_SKALA', 'auto' if turbo else '100').lower()
        rx, ry = r.resolution_x, r.resolution_y
        if skala_env == 'auto':
            if turbo and max(rx, ry) >= 1280 and r.resolution_percentage >= 100:
                nx = max(2, (round(rx * 2 / 3) // 2) * 2)
                ny = max(2, (round(ry * 2 / 3) // 2) * 2)
                _atur(r, 'resolution_x', nx)
                _atur(r, 'resolution_y', ny)
                _atur(r, 'resolution_percentage', 100)
                _info['resolusi'] = f'{nx}x{ny}'
            else:
                _info['resolusi'] = f'{rx}x{ry}'
        else:
            try:
                pct = max(10, min(200, int(skala_env)))
                if pct != 100:
                    nx = max(2, (round(rx * pct / 100) // 2) * 2)
                    ny = max(2, (round(ry * pct / 100) // 2) * 2)
                    _atur(r, 'resolution_x', nx)
                    _atur(r, 'resolution_y', ny)
                    _atur(r, 'resolution_percentage', 100)
                    _info['resolusi'] = f'{nx}x{ny}'
                else:
                    _info['resolusi'] = f'{rx}x{ry}'
            except ValueError:
                _info['resolusi'] = f'{rx}x{ry}'
        _info['skala_done'] = True

    fmt = os.environ.get('RC_FORMAT', 'auto' if turbo else 'film').lower()
    if fmt == 'jpeg' and not r.film_transparent:
        _atur(s, 'file_format', 'JPEG')
        _atur(s, 'quality', 95)
    elif fmt == 'png0':
        _atur(s, 'file_format', 'PNG')
        _atur(s, 'compression', 0)
    elif fmt == 'auto' and turbo and s.file_format == 'PNG':
        # Kompresi 0 menjaga ekstensi .png skrip film tetap cocok, tapi bebas beban kompresi CPU
        _atur(s, 'compression', 0)


def pasang_ke(sc):
    """Setel satu scene. Dipanggil sendiri tiap render mulai."""
    turbo = os.environ.get('RC_TURBO', '1') != '0'
    paksa_cpu = os.environ.get('RC_PAKSA_CPU') == '1'
    if os.environ.get('RC_ENGINE', '').lower() == 'eevee':
        for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
            try:
                _atur(sc.render, 'engine', eng)
                break
            except TypeError:
                continue
    _pasang_turbo(sc, turbo)
    if sc.render.engine != 'CYCLES':
        if 'mesin' not in _info:
            _info['mesin'] = sc.render.engine
            ok = _eevee_di_gpu()
            print(f"RC_GPU {sc.render.engine} | {_info['gpu']} | {_info.get('resolusi', '-')} | "
                  f"turbo {'nyala' if turbo else 'mati'}", flush=True)
            if not ok and not paksa_cpu and not os.environ.get('RC_BOLEH_CPU'):
                _mati(KELUAR_TANPA_GPU, f"{sc.render.engine} jalan di CPU ({_info['gpu']}). Jalanin ./siap.sh dulu.")
        return
    c = sc.cycles
    hybrid = (not paksa_cpu) and (os.environ.get('RC_HYBRID', '1') != '0')
    if paksa_cpu:
        jenis = None
        _info['hybrid'] = False
        _atur(c, 'device', 'CPU')
    else:
        jenis = cari_gpu(hybrid=hybrid)
        if jenis is None:
            if not os.environ.get('RC_BOLEH_CPU'):
                _mati(KELUAR_TANPA_GPU, 'GPU nggak ketemu. Di Colab: Runtime > Change runtime type > pilih GPU. '
                                        'Buat ngetes tanpa GPU: RC_BOLEH_CPU=1')
            _atur(c, 'device', 'CPU')
        else:
            _atur(c, 'device', 'GPU')
    threads = _atur_thread_cpu(sc) if (paksa_cpu or _info.get('hybrid')) else (os.cpu_count() or 1)
    if turbo:
        bounces = int(os.environ.get('RC_BOUNCES', '4'))
        _atur(c, 'max_bounces', bounces)
        _atur(c, 'diffuse_bounces', min(2, bounces))
        _atur(c, 'glossy_bounces', min(2, bounces))
        _atur(c, 'transmission_bounces', min(2, bounces))
        _atur(c, 'volume_bounces', 0)
        _atur(c, 'transparent_max_bounces', min(4, bounces))
        _atur(c, 'caustics_reflective', False)
        _atur(c, 'caustics_refractive', False)
        adapt = float(os.environ.get('RC_ADAPTIVE', '0.05'))
        if adapt > 0:
            _atur(c, 'use_adaptive_sampling', True)
            _atur(c, 'adaptive_threshold', adapt)
    mau = os.environ.get('RC_DENOISER', 'cpu' if paksa_cpu else 'gpu')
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
        if paksa_cpu:
            label_mode, label_hw = 'CPU (worker)', f'CPU ({threads} thread)'
        elif jenis and _info.get('hybrid'):
            label_mode, label_hw = f'{jenis}+CPU', f"{_info.get('gpu', '-')} + CPU ({threads} thread)"
        else:
            label_mode, label_hw = jenis or 'CPU', _info.get('gpu', '-')
        fmt_aktif = sc.render.image_settings.file_format
        print(f"RC_GPU CYCLES {label_mode} | {label_hw} | {_info.get('resolusi', '-')} | sampel {c.samples} | "
              f"denoiser {('GPU' if c.denoising_use_gpu else 'CPU') if c.use_denoising else 'mati'} | "
              f"persistent {'nyala' if sc.render.use_persistent_data else 'mati'} | "
              f"turbo {'nyala' if turbo else 'mati'} ({fmt_aktif})", flush=True)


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
        if not os.environ.get('RC_BOLEH_CPU') and os.environ.get('RC_PAKSA_CPU') != '1':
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
    """Pasang sekali di awal. Sesudah ini semua render otomatis pakai GPU+CPU hybrid & Turbo."""
    h = bpy.app.handlers
    for daftar, f in ((h.render_init, _init), (h.render_pre, _mulai), (h.render_stats, _status),
                      (h.render_write, _beres), (h.render_complete, _beres)):
        if f not in daftar:
            daftar.append(f)


if __name__ == '__main__':
    pasang()
