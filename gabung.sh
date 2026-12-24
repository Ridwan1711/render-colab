#!/bin/bash
# Satuin gambar PNG/JPG jadi MP4. Urutannya ikut nama file.
#
#   ./gabung.sh FOLDER_GAMBAR film.mp4 [fps] [suara.wav]
#
#   CRF=18        kualitas (angka kecil = lebih bagus, file lebih gede)
#   ENC=nvenc     encode di GPU: lebih cepat, tapi kualitas per MB sedikit di bawah x264
#   JUMLAH=1848   berhenti kalau jumlah gambarnya nggak pas segini
set -e
[ $# -ge 2 ] || { sed -n '2,8p' "$0"; exit 2; }
DIR="$1"; OUT="$2"; FPS="${3:-24}"; SUARA="$4"
python3 - "$DIR" "${JUMLAH:-0}" "$FPS" > /tmp/gabung.$$ << 'P'
import os, re, sys
d, mau, fps = os.path.abspath(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
def mati(x): print(x, file=sys.stderr); sys.exit(1)
f = sorted(x for x in os.listdir(d) if x.lower().endswith(('.png', '.jpg', '.jpeg')) and x[0] != '.' and '.t.' not in x)
if not f:
    mati(f'Nggak ada PNG atau JPG di {d}.' + (' Yang ada EXR: itu gambar mentah, proses warna dulu jadi PNG.' if any(x.endswith('.exr') for x in os.listdir(d)) else ''))
kosong = [x for x in f if os.path.getsize(f'{d}/{x}') < 100]
if kosong: mati(f'{len(kosong)} gambar kosong, hapus terus render ulang: {kosong[:5]}')
if mau and len(f) != mau: mati(f'Gambarnya {len(f)}, harusnya {mau}. Jalanin render.sh lagi buat ngisi yang kurang.')
grup = {}
for x in f:
    m = re.match(r'(.*?)(\d+)\.\w+$', x)
    if m: grup.setdefault(m[1], []).append(int(m[2]))
for k, v in grup.items():
    langkah = min((b - a for a, b in zip(v, v[1:])), default=1)
    bolong = [n for n in range(v[0], v[-1], langkah) if n not in set(v)] if langkah else []
    if bolong: mati(f'Ada {len(bolong)} gambar bolong di "{k or "urutan"}", mulai dari nomor {bolong[0]}. Jalanin render.sh lagi.')
print('ffconcat version 1.0')
for x in f: print("file '" + f'{d}/{x}'.replace("'", "'\\''") + f"'\nduration {1 / fps:.8f}")
print(f'{len(f)} gambar, {len(f) / fps:.1f} detik', file=sys.stderr)
P
trap 'rm -f /tmp/gabung.$$' EXIT
if [ "$ENC" = nvenc ]; then V=(-c:v h264_nvenc -preset p6 -rc vbr -cq "${CRF:-19}" -b:v 0); else V=(-c:v libx264 -preset medium -crf "${CRF:-18}"); fi
A=(); [ -n "$SUARA" ] && A=(-i "$SUARA" -map 0:v -map 1:a -c:a aac -b:a 256k -shortest)
ffmpeg -nostats -v error -y -f concat -safe 0 -i /tmp/gabung.$$ "${A[@]}" -r "$FPS" "${V[@]}" -profile:v high \
  -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart "$OUT"
ffprobe -v error -select_streams v -count_packets -show_entries stream=width,height,nb_read_packets:format=duration,size -of default=nw=1 "$OUT" | tr '\n' ' '; echo
