#!/bin/bash
# Render beberapa proses barengan. Gambar yang sudah jadi dilewati, jadi kalau putus tinggal dijalanin lagi.
#
#   ./render.sh [--proses 4] [--total 1848] film.blend [pilihan render_blend.py]
#   ./render.sh [--proses 4] [--total 1848] film.py argumen film ... {i} {n}
#
# {i} diganti nomor proses (0, 1, 2, ...), {n} diganti jumlah proses. Skrip film-nya yang bagi gambar
# pakai dua angka itu, dan dia juga yang ngelewatin gambar yang sudah ada.
#
#   --proses N   berapa proses barengan. Ukur dulu pakai ukur.py (default 4)
#   --total N    jumlah gambar semuanya, cuma buat nampilin sisa waktu
#   --coba N     tiap proses diulang paling banyak N kali kalau mati di tengah jalan (default 3)
#
# Tulis gambar ke disk Colab (/content/...), jangan langsung ke Google Drive.
SINI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROSES=4; TOTAL=0; COBA=3
while [[ "$1" == --* ]]; do
  case "$1" in
    --proses) PROSES="$2"; shift 2;;
    --total) TOTAL="$2"; shift 2;;
    --coba) COBA="$2"; shift 2;;
    --help) sed -n '2,17p' "$0"; exit 0;;
    *) echo "pilihan nggak dikenal: $1"; exit 2;;
  esac
done
FILE="$1"; shift
[ -f "$FILE" ] || { echo "file nggak ketemu: '$FILE'"; sed -n '2,17p' "$0"; exit 2; }
PY="${RC_PYTHON:-$SINI/.venv/bin/python}"
[ -x "$PY" ] || { echo "Jalanin ./siap.sh dulu (nggak ketemu $PY)"; exit 2; }
LOG="${RC_LOGDIR:-$SINI/log}"; 
case "$FILE" in
  *.blend) JALAN=("$PY" "$SINI/render_blend.py" "$FILE");;
  *.py)    JALAN=("$PY" "$SINI/jalan.py" "$FILE")
           if [ "$PROSES" -gt 1 ] && [[ "$*" != *"{i}"* ]]; then
             echo "Argumen film-nya nggak punya {i} dan {n}, jadi semua proses bakal ngerender gambar yang sama."
             echo "Tambahin {i} {n} di tempat film-nya baca nomor bagian, atau pakai --proses 1."; exit 2; fi;;
  *) echo "Cuma bisa .blend atau .py"; exit 2;;
esac
mkdir -p "$LOG"; rm -f "$LOG"/proses.* "$LOG"/waktu.* "$LOG"/gagal.*
ANAK=()
stop() { for p in "${ANAK[@]}"; do kill $p 2>/dev/null; pkill -P $p 2>/dev/null; done; echo "dihentikan"; exit 130; }
trap stop INT TERM

satu() {   # satu proses, diulang kalau mati. 3 = nggak ada GPU: percuma diulang
  local i=$1 k rc arg=()
  for a in "${@:2}"; do a="${a//\{i\}/$i}"; arg+=("${a//\{n\}/$PROSES}"); done
  for ((k = 1; k <= COBA; k++)); do
    RC_LOG="$LOG/waktu.$i" "${JALAN[@]}" "${arg[@]}" >> "$LOG/proses.$i" 2>&1; rc=$?
    [ $rc = 0 ] && return 0
    echo "proses $i mati (kode $rc), percobaan $k dari $COBA" >> "$LOG/proses.$i"
    [ $rc = 3 ] && break
    sleep 2
  done
  echo $rc > "$LOG/gagal.$i"; return 1
}
hitung() { cat "$LOG"/waktu.* 2>/dev/null | wc -l; }

T0=$(date +%s)
for ((i = 0; i < PROSES; i++)); do satu $i "$@" & ANAK+=($!); done
echo "render mulai: $PROSES proses, catatan di $LOG"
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
grep -h -m1 "^RC_GPU" "$LOG"/proses.0 2>/dev/null
if ls "$LOG"/gagal.* > /dev/null 2>&1; then
  echo "GAGAL: $(ls "$LOG"/gagal.* | wc -l) dari $PROSES proses berhenti sebelum beres ($N gambar jadi). Penyebabnya:"
  for f in "$LOG"/gagal.*; do tail -n 4 "$LOG/proses.${f##*.}"; done; exit 1
fi
echo "BERES: $N gambar dirender dalam $S detik"
