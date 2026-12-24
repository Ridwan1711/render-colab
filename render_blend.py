"""Render satu file .blend jadi gambar satu-satu. Biasanya dipanggil lewat render.sh.

  python3 render_blend.py film.blend [pilihan]

  --out DIR            folder gambar (default: gambar/NAMA_FILE)
  --awal N --akhir N   rentang frame (default: dari file .blend)
  --langkah N          tiap berapa frame (default 1)
  --frame 1,50,120     frame tertentu saja
  --ukuran 1080x1920   ganti ukuran
  --sampel 8           ganti jumlah sampel
  --scene NAMA         default: scene yang aktif di file
  --exr                simpan EXR 16 bit, bukan PNG

Beberapa proses boleh jalan bareng ke folder yang sama: tiap frame diambil satu proses,
dan frame yang sudah jadi dilewati. Jadi render yang putus tinggal dijalanin lagi.
"""
import argparse
import os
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


def main():
    argv = sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('blend')
    p.add_argument('--out')
    p.add_argument('--awal', type=int)
    p.add_argument('--akhir', type=int)
    p.add_argument('--langkah', type=int, default=1)
    p.add_argument('--frame')
    p.add_argument('--ukuran')
    p.add_argument('--sampel', type=int)
    p.add_argument('--scene')
    p.add_argument('--exr', action='store_true')
    a = p.parse_args(argv)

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
    else:
        s.file_format, s.color_depth, s.compression, akhiran = 'PNG', '8', 15, 'png'
    if not r.film_transparent:
        s.color_mode = 'RGB'
    out = os.path.abspath(a.out or os.path.join('gambar', os.path.splitext(os.path.basename(a.blend))[0]))
    os.makedirs(out, exist_ok=True)
    if a.frame:
        frame = [int(x) for x in a.frame.split(',')]
    else:
        frame = range(sc.frame_start if a.awal is None else a.awal,
                      (sc.frame_end if a.akhir is None else a.akhir) + 1, a.langkah)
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
