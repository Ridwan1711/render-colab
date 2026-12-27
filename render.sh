#!/bin/bash
# Render beberapa proses barengan (mode Turbo + GPU+CPU hybrid aktif bawaan).
# Gambar yang sudah jadi dilewati, jadi kalau putus tinggal dijalanin lagi.
#
#   ./render.sh [--proses 4] [--proses-cpu 0] [--gpu-only] [--eevee] [--kualitas-penuh] [--total 1848] film.blend [pilihan render_blend.py]
#   ./render.sh [--proses 4] [--proses-cpu 0] [--gpu-only] [--eevee] [--kualitas-penuh] [--total 1848] film.py argumen film ... {i} {n}
#
# {i} diganti nomor proses (0, 1, 2, ...), {n} diganti jumlah total proses (GPU + CPU).
# Skrip film-nya yang bagi gambar pakai dua angka itu, dan dia juga yang ngelewatin gambar yang sudah ada.
#
#   --proses N        berapa proses GPU barengan (default 4, otomatis hybrid GPU+CPU + Turbo)
#   --proses-cpu N    berapa proses worker CPU tambahan yang jalan paralel bareng GPU (default 0)
#   --gpu-only        matikan mode hybrid CPU+GPU di dalam Cycles (set RC_HYBRID=0)
#   --eevee           pindah render engine ke EEVEE Next di GPU (set RC_ENGINE=eevee)
#   --kualitas-penuh  matikan mode Turbo (set RC_TURBO=0: resolusi 100%, bounces asli, PNG penuh)
#   --total N         jumlah gambar semuanya, cuma buat nampilin sisa waktu
#   --coba N          tiap proses diulang paling banyak N kali kalau mati di tengah jalan (default 3)
#
# Tulis gambar ke RAM disk (/dev/shm/...) atau disk lokal Colab (/content/...), jangan langsung ke Google Drive.
SINI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROSES=4; PROSES_CPU=0; TOTAL=0; COBA=3; GPU_ONLY=0; EEVEE=0; PENUH=0
while [[ "$1" == --* ]]; do
  case "$1" in
    --proses) PROSES="$2"; shift 2;;
    --proses-cpu) PROSES_CPU="$2"; shift 2;;
    --gpu-only) GPU_ONLY=1; shift;;
    --eevee) EEVEE=1; shift;;
    --kualitas-penuh) PENUH=1; shift;;
    --total) TOTAL="$2"; shift 2;;
    --coba) COBA="$2"; shift 2;;
    --help) sed -n '2,19p' "$0"; exit 0;;
    *) echo "pilihan nggak dikenal: $1"; exit 2;;
  esac
done
TOTAL_PROSES=$((PROSES + PROSES_CPU))
if [ "$TOTAL_PROSES" -lt 1 ]; then
  echo "Total proses (--proses + --proses-cpu) minimal 1."; exit 2
fi
FILE="$1"; shift
[ -f "$FILE" ] || { echo "file nggak ketemu: '$FILE'"; sed -n '2,19p' "$0"; exit 2; }
PY="${RC_PYTHON:-$SINI/.venv/bin/python}"
[ -x "$PY" ] || { echo "Jalanin ./siap.sh dulu (nggak ketemu $PY)"; exit 2; }
LOG="${RC_LOGDIR:-$SINI/log}"
case "$FILE" in
  *.blend) JALAN=("$PY" "$SINI/render_blend.py" "$FILE");;
  *.py)    JALAN=("$PY" "$SINI/jalan.py" "$FILE")
           if [ "$TOTAL_PROSES" -gt 1 ] && [[ "$*" != *"{i}"* ]]; then
             echo "Argumen film-nya nggak punya {i} dan {n}, jadi semua proses bakal ngerender gambar yang sama."
             echo "Tambahin {i} {n} di tempat film-nya baca nomor bagian, atau pakai --proses 1 --proses-cpu 0."; exit 2; fi;;
  *) echo "Cuma bisa .blend atau .py"; exit 2;;
esac
mkdir -p "$LOG"; rm -f "$LOG"/proses.* "$LOG"/waktu.* "$LOG"/gagal.*
ANAK=()
stop() { for p in "${ANAK[@]}"; do kill $p 2>/dev/null; pkill -P $p 2>/dev/null; done; echo "dihentikan"; exit 130; }
trap stop INT TERM

satu() {   # satu proses, diulang kalau mati. 3 = nggak ada GPU: percuma diulang
  local i=$1 mode=$2 k rc arg=() env_extra=()
  for a in "${@:3}"; do a="${a//\{i\}/$i}"; arg+=("${a//\{n\}/$TOTAL_PROSES}"); done
  env_extra+=(RC_PROSES="$TOTAL_PROSES")
  [ "$EEVEE" = "1" ] && env_extra+=(RC_ENGINE=eevee)
  [ "$PENUH" = "1" ] && env_extra+=(RC_TURBO=0)
  if [ "$mode" = "cpu" ]; then
    env_extra+=(RC_PAKSA_CPU=1 RC_HYBRID=0)
  elif [ "$GPU_ONLY" = "1" ]; then
    env_extra+=(RC_HYBRID=0)
  fi
  for ((k = 1; k <= COBA; k++)); do
    env "${env_extra[@]}" RC_LOG="$LOG/waktu.$i" "${JALAN[@]}" "${arg[@]}" >> "$LOG/proses.$i" 2>&1; rc=$?
    [ $rc = 0 ] && return 0
    echo "proses $i ($mode) mati (kode $rc), percobaan $k dari $COBA" >> "$LOG/proses.$i"
    [ $rc = 3 ] && break
    sleep 2
  done
  echo $rc > "$LOG/gagal.$i"; return 1
}
hitung() { cat "$LOG"/waktu.* 2>/dev/null | wc -l; }

T0=$(date +%s)
for ((i = 0; i < PROSES; i++)); do satu $i gpu "$@" & ANAK+=($!); done
for ((i = 0; i < PROSES_CPU; i++)); do satu $((PROSES + i)) cpu "$@" & ANAK+=($!); done
TAG="Turbo"; [ "$PENUH" = "1" ] && TAG="Kualitas Penuh"; [ "$EEVEE" = "1" ] && TAG="$TAG + EEVEE"
if [ "$PROSES_CPU" -gt 0 ]; then
  echo "render mulai [$TAG]: $PROSES proses GPU + $PROSES_CPU proses CPU (total $TOTAL_PROSES), catatan di $LOG"
elif [ "$GPU_ONLY" = "1" ]; then
  echo "render mulai [$TAG]: $PROSES proses GPU-only, catatan di $LOG"
else
  echo "render mulai [$TAG]: $PROSES proses GPU+CPU hybrid, catatan di $LOG"
fi
L=0; ADA=1
while [ $ADA = 1 ]; do
  ADA=0; for p in "${ANAK[@]}"; do kill -0 $p 2>/dev/null && ADA=1; done
  L=$((L + 1)); [ $ADA = 1 ] && sleep 1
  if [ $((L % ${RC_KABAR:-30})) = 0 ]; then
    N=$(hitung); S=$(($(date +%s) - T0))
    awk -v n=$N -v s=$S -v t=$TOTAL 'BEGIN{ if (n == 0) { printf "%d detik: masih nyiapin adegan\n", s; exit }
      printf "%d gambar dalam %d detik (%.2f detik per gambar)", n, s, s/n; if (t > n) printf ", sisa sekitar %.0f menit", (t-n)*s/n/60; print "" }'
  fi
done
wait "${ANAK[@]}" 2>/dev/null
S=$(($(date +%s) - T0)); N=$(hitung)
grep -h -m1 "^RC_GPU" "$LOG"/proses.* 2>/dev/null | sort -u
if ls "$LOG"/gagal.* > /dev/null 2>&1; then
  echo "GAGAL: $(ls "$LOG"/gagal.* | wc -l) dari $TOTAL_PROSES proses berhenti sebelum beres ($N gambar jadi). Penyebabnya:"
  for f in "$LOG"/gagal.*; do tail -n 4 "$LOG/proses.${f##*.}"; done; exit 1
fi
echo "BERES: $N gambar dirender dalam $S detik"
