"""Render satu file .blend jadi gambar satu-satu (mode Turbo aktif bawaan).

  python3 render_blend.py film.blend [pilihan]

  --out DIR            folder gambar (default: /dev/shm/gambar/NAMA kalau RAM cukup, kalau nggak gambar/NAMA)
  --awal N --akhir N   rentang frame (default: dari file .blend)
  --langkah N          tiap berapa frame (default: 2 saat Turbo / 12 fps on-twos, 1 saat --kualitas-penuh)
  --penuh              sama dengan --langkah 1 (render semua frame)
  --frame 1,50,120     frame tertentu saja
  --ukuran 1080x1920   ganti ukuran (otomatis diskala 2/3 saat Turbo kecuali --kualitas-penuh)
  --sampel 8           ganti jumlah sampel
  --scene NAMA         default: scene yang aktif di file
  --png                simpan PNG kompresi 0 (bukan JPEG 95)
  --exr                simpan EXR 16 bit
  --eevee              pindah render engine ke EEVEE Next di GPU
  --kualitas-penuh     matikan mode Turbo (resolusi 100%, semua frame, bounces asli, PNG)

Beberapa proses boleh jalan bareng ke folder yang sama: tiap frame diambil satu proses,
dan frame yang sudah jadi dilewati. Jadi render yang putus tinggal dijalanin lagi.
"""
import argparse
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import gpu_cycles  # noqa: E402


def hidup(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def ambil(kunci, nama):
    """True kalau frame ini jadi jatah proses ini. Kunci sisa proses yang sudah mati boleh diambil alih."""
    for _ in range(2):
        try:
            f = os.open(kunci, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                pid = int(open(kunci).read() or 0)
            except (OSError, ValueError):
                return False
            if not pid or hidup(pid):
                return False
            try:
                os.remove(kunci)
            except OSError:
                return False
            continue
        os.write(f, str(os.getpid()).encode())
        os.close(f)
        if os.path.exists(nama):  # keburu dijadiin proses lain
            os.remove(kunci)
            return False
        return True
    return False


def _folder_default(blend_path, turbo):
    nama_film = os.path.splitext(os.path.basename(blend_path))[0]
    if turbo and os.path.isdir('/dev/shm'):
        try:
            # Pakai RAM disk /dev/shm kalau sisa ruang >= 2 GB biar tulis frame secepat kilat
            if shutil.disk_usage('/dev/shm').free >= 2 * 1024**3:
                return f'/dev/shm/gambar/{nama_film}'
        except OSError:
            pass
    return os.path.abspath(os.path.join('gambar', nama_film))


def main():
    argv = sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('blend')
    p.add_argument('--out')
    p.add_argument('--awal', type=int)
    p.add_argument('--akhir', type=int)
    p.add_argument('--langkah', type=int)
    p.add_argument('--penuh', action='store_true')
    p.add_argument('--frame')
    p.add_argument('--ukuran')
    p.add_argument('--sampel', type=int)
    p.add_argument('--scene')
    p.add_argument('--png', action='store_true')
    p.add_argument('--exr', action='store_true')
    p.add_argument('--eevee', action='store_true')
    p.add_argument('--kualitas-penuh', action='store_true')
    a = p.parse_args(argv)

    if a.kualitas_penuh:
        os.environ['RC_TURBO'] = '0'
    if a.eevee:
        os.environ['RC_ENGINE'] = 'eevee'
    turbo = os.environ.get('RC_TURBO', '1') != '0'

    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend), load_ui=False)
    gpu_cycles.pasang()
    if a.scene:
        bpy.context.window.scene = bpy.data.scenes[a.scene]
    sc = bpy.context.scene
    r = sc.render
    if a.ukuran:
        r.resolution_x, r.resolution_y = (int(x) for x in a.ukuran.lower().split('x'))
        r.resolution_percentage = 100
    if a.sampel:
        os.environ['RC_SAMPEL'] = str(a.sampel)
    s = r.image_settings
    if hasattr(s, 'media_type'):
        s.media_type = 'IMAGE'
    if a.exr:
        s.file_format, s.color_depth, s.exr_codec, akhiran = 'OPEN_EXR', '16', 'DWAA', 'exr'
    elif a.png or r.film_transparent or not turbo:
        comp = 0 if turbo else 15
        s.file_format, s.color_depth, s.compression, akhiran = 'PNG', '8', comp, 'png'
    else:
        s.file_format, s.quality, akhiran = 'JPEG', 95, 'jpg'
    if not r.film_transparent and s.file_format != 'JPEG':
        s.color_mode = 'RGB'
    out = os.path.abspath(a.out) if a.out else _folder_default(a.blend, turbo)
    os.makedirs(out, exist_ok=True)
    langkah = a.langkah if a.langkah is not None else (1 if (a.penuh or not turbo) else 2)
    if a.frame:
        frame = [int(x) for x in a.frame.split(',')]
    else:
        frame = range(sc.frame_start if a.awal is None else a.awal,
                      (sc.frame_end if a.akhir is None else a.akhir) + 1, langkah)
    for f in frame:
        nama = f'{out}/{f:05d}.{akhiran}'
        kunci = f'{out}/.{f:05d}.kunci'
        if os.path.exists(nama) or not ambil(kunci, nama):
            continue
        t = time.time()
        sc.frame_set(f)
        r.filepath = f'{out}/.{f:05d}.{os.getpid()}.{akhiran}'
        try:
            bpy.ops.render.render(write_still=True)
            os.replace(r.filepath, nama)
        finally:
            if os.path.exists(kunci):
                os.remove(kunci)
        print(f'>> {f} {time.time() - t:.2f} detik', flush=True)


if __name__ == '__main__':
    main()
    gpu_cycles.keluar()
