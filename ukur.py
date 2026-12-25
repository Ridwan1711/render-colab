"""Ukur dulu beberapa gambar sebelum render penuh, biar tau bakal selama apa.

  python3 ukur.py [--proses 1,3,6] [--gambar 6] [--total 1848] film.blend [pilihan render_blend.py]
  python3 ukur.py [--proses 1,3,6] [--gambar 6] [--total 1848] film.py argumen film ... {out} ... {i} {n}

  --proses 1,3,6   jumlah proses barengan yang mau dibandingin (default 1,3,6)
  --gambar 6       tiap proses ngukur berapa gambar. Gambar pertama nggak dihitung (default 6)
  --total 1848     jumlah gambar di film penuh, buat perkiraan waktunya
  --kali 1         satu gambar jadi butuh berapa kali render (misalnya 5 kalau motion blur-nya dibikin manual)
  --simpan DIR     simpan gambar hasil ukurnya di sini (default: dibuang)

{out} diganti folder sementara, jadi hasil ukur nggak kecampur sama gambar film.
{i} dan {n} sama kayak di render.sh. Buat .blend semuanya diatur sendiri.
"""
import argparse
import json
import os
import shutil
import statistics as st
import subprocess
import sys
import tempfile
import threading
import time

SINI = os.path.dirname(os.path.abspath(__file__))


def smi():
    try:
        o = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used,memory.total,name',
                            '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=10).stdout
        a, b, c, n = o.strip().splitlines()[0].split(', ')
        return int(a), int(b), int(c), n
    except Exception:
        return None


def baca(f):
    """Catatan waktu dari gpu_cycles.py. Baris terakhir yang belum lengkap dilewati."""
    try:
        return [json.loads(x) for x in open(f) if x.endswith('\n')]
    except OSError:
        return []


def jalan(a, n, dasar):
    """Satu kali ukur dengan n proses. Balikannya detik per gambar dan rinciannya."""
    out = os.path.join(dasar, f'p{n}')
    os.makedirs(out, exist_ok=True)
    py = os.environ.get('RC_PYTHON') or f'{SINI}/.venv/bin/python'
    if a.file.endswith('.blend'):
        dasar_cmd = [py, f'{SINI}/render_blend.py', a.file, '--out', out] + a.argumen
    else:
        dasar_cmd = [py, f'{SINI}/jalan.py', a.file] + a.argumen
    anak = []
    t0 = time.time()
    for i in range(n):
        cmd = [x.replace('{i}', str(i)).replace('{n}', str(n)).replace('{out}', out) for x in dasar_cmd]
        env = dict(os.environ, RC_LOG=f'{out}/waktu.{i}')
        anak.append(subprocess.Popen(cmd, env=env, stdout=open(f'{out}/log.{i}', 'w'), stderr=subprocess.STDOUT))
    pakai = []
    stop = threading.Event()

    def intip():
        while not stop.wait(1):
            x = smi()
            if x:
                pakai.append((time.time(),) + x)
    th = threading.Thread(target=intip, daemon=True)
    th.start()
    # Semua proses dibiarin jalan sampai yang paling lambat dapat cukup gambar, jadi yang keukur itu mesin yang lagi penuh.
    while True:
        time.sleep(.5)
        mati = [i for i, p in enumerate(anak) if p.poll() not in (None, 0)]
        habis = all(p.poll() == 0 for p in anak)
        catatan = [baca(f'{out}/waktu.{i}') for i in range(n)]
        ujung = [[b[-1][1] for b in c][a.kali - 1::a.kali] for c in catatan]
        if all(ujung):
            penuh = max(u[0] for u in ujung)
            if all(sum(t > penuh for t in u) >= a.gambar for u in ujung):
                break
        if mati or habis:
            break
    for p in anak:
        p.kill()
        p.wait()
    stop.set()
    th.join()
    if mati:
        isi = open(f'{out}/log.{mati[0]}').read()
        if n > 1 and 'out of memory' in isi:
            return None
        print(isi[-1500:])
        sys.exit(f'Proses {mati[0]} mati dengan kode {anak[mati[0]].returncode}.')
    laju = 0.
    rinci = dict(gerak=[], kirim=[], gambar=[], simpan=[])
    penuh = max((u[0] for u in ujung if u), default=0)
    for c, u in zip(catatan, ujung):
        dasar_t = max((t for t in u if t <= penuh), default=0)
        sesudah = [t for t in u if t > penuh]
        if not sesudah:
            sys.exit('Gambarnya kurang buat diukur. Kasih lebih banyak frame, atau turunin --gambar dan --proses.')
        laju += len(sesudah) / (sesudah[-1] - dasar_t)
        for b in c[a.kali:]:
            w = {}
            for (x, tx), (_, ty) in zip(b, b[1:]):
                w[x] = w.get(x, 0) + ty - tx
            for k, x in (('gerak', 'beres'), ('kirim', 'mulai'), ('gambar', 'sampel'), ('simpan', 'selesai')):
                rinci[k].append(w.get(x, 0) * a.kali)
    bangun = penuh - t0
    p = [x for x in pakai if x[0] >= penuh] or pakai
    info = next((x for x in open(f'{out}/log.0') if x.startswith('RC_GPU')), '').strip()
    return dict(n=n, detik=1 / laju, bangun=bangun, info=info,
                gpu=st.mean(x[1] for x in p) if p else None, vram=max(x[2] for x in p) / 1024 if p else None,
                vram_total=p[0][3] / 1024 if p else None, **{k: st.mean(v) for k, v in rinci.items()})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--proses', default='1,3,6')
    p.add_argument('--gambar', type=int, default=6)
    p.add_argument('--total', type=int)
    p.add_argument('--kali', type=int, default=1)
    p.add_argument('--simpan')
    p.add_argument('--json', help='tulis angkanya ke file ini juga')
    p.add_argument('file')
    p.add_argument('argumen', nargs=argparse.REMAINDER)
    a = p.parse_args()
    if a.file.endswith('.py') and '{out}' not in ' '.join(a.argumen):
        sys.exit('Taruh {out} di tempat film-nya baca folder hasil, biar gambar film yang asli nggak kesentuh.')
    dasar = a.simpan or tempfile.mkdtemp(prefix='ukur-')
    hasil = []
    print('                 waktu 1 proses buat 1 gambar (detik)')
    print('proses  per gambar | gerak   kirim   GPU    simpan | GPU dipakai  VRAM      mulai')
    for n in [int(x) for x in a.proses.split(',')]:
        h = jalan(a, n, dasar)
        if h is None:
            print(f'{n:4d}   memori GPU nggak cukup', flush=True)
            continue
        hasil.append(h)
        g = f"{h['gpu']:5.0f}%   {h['vram']:4.1f}/{h['vram_total']:.0f} GB" if h['gpu'] is not None else '    -            -  '
        print(f"{n:4d}   {h['detik']:7.2f} s  | {h['gerak']:5.2f}   {h['kirim']:5.2f}   {h['gambar']:5.2f}  {h['simpan']:5.2f}  | {g}  {h['bangun']:4.0f} s", flush=True)
    if not hasil:
        sys.exit('Memori GPU nggak cukup. Coba --proses yang lebih kecil.')
    # Yang disaranin: proses paling sedikit yang masih sekencang juara, dan memori GPU-nya masih longgar.
    lega = [h for h in hasil if h['vram'] is None or h['vram'] < .85 * h['vram_total']] or hasil
    juara = min(h['detik'] for h in lega)
    b = min((h for h in lega if h['detik'] <= 1.08 * juara), key=lambda h: h['n'])
    print(f"\n{b['info']}")
    print(f"Pakai --proses {b['n']}: {b['detik']:.2f} detik per gambar.")
    if a.total:
        m = (a.total * b['detik'] + b['bangun']) / 60
        print(f"Perkiraan {a.total} gambar: {m:.0f} menit.")
    if a.json:
        json.dump(hasil, open(a.json, 'w'), indent=1)
    if not a.simpan:
        shutil.rmtree(dasar)


if __name__ == '__main__':
    main()
