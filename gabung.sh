#!/bin/bash
# Satuin gambar PNG/JPG jadi MP4 (otomatis upscale 720p->1080p, sinkron on-twos 12->24fps, & NVENC GPU).
# Urutannya ikut nama file.
#
#   ./gabung.sh FOLDER_GAMBAR film.mp4 [fps] [suara.wav]
#
#   UPSCALE=auto    auto (720x1280->1080x1920 & 1280x720->1920x1080) | 0 (matikan) | WxH (misal 1080x1920)
#   INTERP=ontwos   ontwos (12->24fps gaya stylized, instan) | rife (interpolasi GPU 2x kalau rife-ncnn-vulkan ada) | off
#   ENC=auto        auto (pakai h264_nvenc di GPU kalau ada, cadangan libx264) | nvenc | x264
#   CRF=18          kualitas (angka kecil = lebih bagus, file lebih gede)
#   JUMLAH=1848     berhenti kalau jumlah gambarnya nggak pas segini
set -e
[ $# -ge 2 ] || { sed -n '2,11p' "$0"; exit 2; }
DIR="$1"; OUT="$2"; FPS="${3:-24}"; SUARA="$4"
INTERP="${INTERP:-ontwos}"
UPSCALE="${UPSCALE:-auto}"
ENC="${ENC:-auto}"
TMP_RIFE=""
trap 'rm -f /tmp/gabung.$$ /tmp/gabung_meta.$$; [ -n "$TMP_RIFE" ] && rm -rf "$TMP_RIFE"' EXIT

# Cek langkah frame & buat daftar concat
python3 - "$DIR" "${JUMLAH:-0}" "$FPS" "$INTERP" > /tmp/gabung.$$ 2> /tmp/gabung_meta.$$ << 'P'
import os, re, sys
d, mau, fps, interp = os.path.abspath(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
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
langkah_terdeteksi = 1
for k, v in grup.items():
    langkah = min((b - a for a, b in zip(v, v[1:])), default=1)
    if langkah > langkah_terdeteksi:
        langkah_terdeteksi = langkah
    bolong = [n for n in range(v[0], v[-1], langkah) if n not in set(v)] if langkah else []
    if bolong: mati(f'Ada {len(bolong)} gambar bolong di "{k or "urutan"}", mulai dari nomor {bolong[0]}. Jalanin render.sh lagi.')
durasi_frame = (langkah_terdeteksi / fps) if (langkah_terdeteksi > 1 and interp != 'off') else (1.0 / fps)
print('ffconcat version 1.0')
for x in f: print("file '" + f'{d}/{x}'.replace("'", "'\\''") + f"'\nduration {durasi_frame:.8f}")
print(f'META:{langkah_terdeteksi}:{len(f)}:{d}/{f[0]}:{len(f) * durasi_frame:.1f}', file=sys.stderr)
P

META=$(grep '^META:' /tmp/gabung_meta.$$ || true)
if [ -z "$META" ]; then cat /tmp/gabung_meta.$$ >&2; exit 1; fi
IFS=: read -r _ LANGKAH N_GAMBAR PERTAMA DURASI <<< "$META"
echo "$N_GAMBAR gambar (langkah $LANGKAH), perkiraan durasi ${DURASI} detik @ ${FPS} fps" >&2

# Opsional: interpolasi GPU RIFE 2x kalau diminta dan binary tersedia
if [ "$INTERP" = "rife" ] && [ "$LANGKAH" -eq 2 ]; then
  if command -v rife-ncnn-vulkan > /dev/null 2>&1; then
    TMP_RIFE=$(mktemp -d /dev/shm/rife-XXXXXX 2>/dev/null || mktemp -d /tmp/rife-XXXXXX)
    echo "Menjalankan interpolasi RIFE GPU 2x..." >&2
    rife-ncnn-vulkan -i "$DIR" -o "$TMP_RIFE" -n $((N_GAMBAR * 2)) > /dev/null 2>&1
    python3 - "$TMP_RIFE" "$FPS" > /tmp/gabung.$$ << 'P2'
import os, sys
d, fps = os.path.abspath(sys.argv[1]), float(sys.argv[2])
f = sorted(x for x in os.listdir(d) if x.lower().endswith(('.png', '.jpg', '.jpeg')))
print('ffconcat version 1.0')
for x in f: print("file '" + f'{d}/{x}'.replace("'", "'\\''") + f"'\nduration {1.0 / fps:.8f}")
P2
  else
    echo "PERHATIAN: rife-ncnn-vulkan belum terpasang, otomatis fallback ke on-twos." >&2
  fi
fi

# Deteksi resolusi untuk auto-upscale 720p -> 1080p
DIM=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 "$PERTAMA" 2>/dev/null || true)
VF="scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
if [ "$UPSCALE" = "auto" ]; then
  if [ "$DIM" = "720x1280" ]; then
    VF="scale=1080:1920:flags=lanczos:out_color_matrix=bt709:out_range=tv,unsharp=3:3:0.35:3:3:0.0,format=yuv420p"
    echo "Auto-upscale: 720x1280 -> 1080x1920 (Lanczos)" >&2
  elif [ "$DIM" = "1280x720" ]; then
    VF="scale=1920:1080:flags=lanczos:out_color_matrix=bt709:out_range=tv,unsharp=3:3:0.35:3:3:0.0,format=yuv420p"
    echo "Auto-upscale: 1280x720 -> 1920x1080 (Lanczos)" >&2
  fi
elif [ "$UPSCALE" != "0" ] && [[ "$UPSCALE" == *x* ]]; then
  W="${UPSCALE%x*}"; H="${UPSCALE#*x}"
  VF="scale=${W}:${H}:flags=lanczos:out_color_matrix=bt709:out_range=tv,unsharp=3:3:0.35:3:3:0.0,format=yuv420p"
  echo "Upscale: ${DIM} -> ${W}x${H} (Lanczos)" >&2
fi

# Auto-pilih NVENC di GPU kalau tersedia
USE_NVENC=0
if [ "$ENC" = "nvenc" ]; then
  USE_NVENC=1
elif [ "$ENC" = "auto" ] && command -v nvidia-smi > /dev/null 2>&1 && ffmpeg -hide_banner -encoders 2>/dev/null | grep -q h264_nvenc; then
  USE_NVENC=1
fi
if [ "$USE_NVENC" = "1" ]; then
  V=(-c:v h264_nvenc -preset p6 -rc vbr -cq "${CRF:-19}" -b:v 0)
else
  V=(-c:v libx264 -preset medium -crf "${CRF:-18}")
fi

A=(); [ -n "$SUARA" ] && A=(-i "$SUARA" -map 0:v -map 1:a -c:a aac -b:a 256k -shortest)
ffmpeg -nostats -v error -y -f concat -safe 0 -i /tmp/gabung.$$ "${A[@]}" -r "$FPS" "${V[@]}" -profile:v high \
  -vf "$VF" -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart "$OUT"
ffprobe -v error -select_streams v -count_packets -show_entries stream=width,height,nb_read_packets:format=duration,size -of default=nw=1 "$OUT" | tr '\n' ' '; echo
