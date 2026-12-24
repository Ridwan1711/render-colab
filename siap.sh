#!/bin/bash
# Siapin mesin Colab yang masih kosong. Cukup sekali per runtime, aman kalau dijalanin lagi.
#
#   ./siap.sh                         Blender 5.3.1 (paket Python bpy) dan driver grafis buat EEVEE
#   ./siap.sh scipy pillow            sekalian pasang paket Python yang dibutuhin skrip film
#   BLENDER=4.5.18 ./siap.sh          versi lain. Pakai versi yang nyimpen file .blend-nya
#   DARI=/content/bpy.tgz ./siap.sh   pakai folder .venv yang sudah dibungkus, nggak download lagi
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
BLENDER="${BLENDER:-5.3.1}"
T0=$(date +%s)
akar() { if [ "$(id -u)" = 0 ]; then "$@"; elif command -v sudo > /dev/null; then sudo "$@"; else "$@"; fi; }

# 1. GPU
if command -v nvidia-smi > /dev/null && nvidia-smi -L > /dev/null 2>&1; then
  echo "GPU: $(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader), $(nproc) core CPU"
else
  echo "PERHATIAN: nggak ada GPU di mesin ini. Di Colab: Runtime > Change runtime type > pilih L4 atau T4."
fi

# 2. Driver grafis NVIDIA. Colab bawaannya cuma ndaftarin Mesa, jadi EEVEE diam-diam jalan di CPU (llvmpipe).
if [ -d /usr/lib64-nvidia ]; then
  akar mkdir -p /usr/share/glvnd/egl_vendor.d /usr/share/vulkan/icd.d
  echo '{"file_format_version":"1.0.0","ICD":{"library_path":"libEGL_nvidia.so.0"}}' | akar tee /usr/share/glvnd/egl_vendor.d/10_nvidia.json > /dev/null
  echo '{"file_format_version":"1.0.0","ICD":{"library_path":"libGLX_nvidia.so.0","api_version":"1.3.0"}}' | akar tee /usr/share/vulkan/icd.d/nvidia_icd.json > /dev/null
  echo /usr/lib64-nvidia | akar tee /etc/ld.so.conf.d/nvidia-colab.conf > /dev/null
  akar ldconfig 2> /dev/null || true
  echo "Driver EEVEE: kedaftar"
fi

# 3. Blender sebagai paket Python. uv jauh lebih cepat dari pip dan bawa versi Python yang pas.
case "$BLENDER" in 4.*|5.0.*) PYV=3.11;; *) PYV=3.13;; esac
if [ -n "$DARI" ] && [ ! -x .venv/bin/python ]; then tar xf "$DARI" -C .; fi
command -v uv > /dev/null || python3 -m pip install -q uv
[ -x .venv/bin/python ] || uv venv -q -p $PYV .venv
uv pip install -q -p .venv "bpy==$BLENDER" numpy "$@"

# 4. Library sistem yang belum ada
SO=$(find .venv/lib -name '__init__.so' -path '*bpy*' | head -1)
KURANG=$(ldd "$SO" 2> /dev/null | awk '/not found/{print $1}' | sort -u | tr '\n' ' ')
if [ -n "$KURANG" ]; then
  echo "Masang library yang kurang: $KURANG"
  akar apt-get update -qq > /dev/null 2>&1 || true
  akar apt-get install -y -qq libxi6 libxkbcommon0 libxxf86vm1 libxfixes3 libxrender1 libsm6 libgl1 libegl1 libgomp1 > /dev/null
fi
command -v ffmpeg > /dev/null || akar apt-get install -y -qq ffmpeg > /dev/null

# 5. Bukti kalau GPU-nya kebaca Blender
.venv/bin/python - << 'P'
import sys; sys.path.insert(0, '.')
import bpy, gpu_cycles as g
j = g.cari_gpu()
print(f"Blender {bpy.app.version_string}: Cycles {'pakai ' + j + ' di ' + g._info['gpu'] if j else 'CUMA DI CPU, GPU nggak kebaca'}")
P
echo "Siap dalam $(($(date +%s) - T0)) detik"
