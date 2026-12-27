# Petunjuk buat AI yang ngerender pakai repo ini

Isi repo: alat umum buat render Blender (Cycles atau EEVEE) di GPU + CPU Google Colab secara paralel dengan **mode Turbo aktif bawaan** (target: render animasi 3 menit di bawah 10 menit di L4). Bash dan Python biasa, jadi bisa dipakai lewat konektor Colab, notebook, atau terminal. Adegan, tokoh, dan aset film TIDAK disimpan di sini.

## Urutan kerja

1. **Beresin film di mesin lu dulu.** GPU makan compute units selama runtime nyala. Cek gerak dan komposisi pakai gambar kecil sebelum nyalain runtime. Kalau pakai skrip Python (`import bpy`), sebisa mungkin **bake animasi jadi `.blend` / `.abc`** atau update pose pakai `foreach_set` + NumPy tanpa `bpy.ops` di loop render biar CPU nggak jadi bottleneck.
2. **Ambil runtime L4.** Kalau ditolak, T4. Jangan pernah pakai, ganggu, atau hapus runtime yang bukan lu yang bikin.
3. **Siapin mesin** (sekitar 20 detik):
   ```bash
   cd /content && git clone https://github.com/Ridwan1711/render-colab && cd render-colab
   ./siap.sh                          # tambahin paket Python yang dibutuhin film: ./siap.sh scipy pillow
   ```
   Baris terakhirnya harus nyebut `Cycles pakai OPTIX di ...`. Kalau `CUMA DI CPU`, berhenti di sini.
4. **Pindahin film** ke `/content/film`, jangan ke Google Drive. File kunci dan token jangan ikut.
5. **Ukur dulu**, terus kasih tau pemilik film perkiraan waktunya sebelum render penuh:
   ```bash
   python3 ukur.py --proses 1,3,5 --total 1848 /content/film/film.blend
   python3 ukur.py --proses 1,4,8 --total 1848 /content/film/film.py ARGUMEN {out} ARGUMEN {i} {n}
   ```
6. **Lihat gambarnya ukuran penuh**, termasuk adegan paling gelap: `ukur.py --simpan /content/cek ...`
7. **Render** pakai jumlah proses yang disaranin `ukur.py` (mode Turbo aktif otomatis):
   ```bash
   nohup ./render.sh --proses 4 --total 1848 /content/film/film.blend --out /dev/shm/gambar > render.log 2>&1 &
   tail -n 2 render.log
   ```
   Opsi tambahan:
   - `--eevee`: pindah ke EEVEE Next di GPU L4 (super cepat buat animasi stylized, ~0,05–0,10 detik/frame).
   - `--proses-cpu N`: tambah worker CPU terpisah paralel bareng worker GPU.
   - `--gpu-only`: matikan hybrid CPU+GPU di Cycles (bagus kalau CPU sibuk ngitung skrip Python).
   - `--kualitas-penuh`: matikan semua optimasi Turbo (resolusi 100%, semua frame `--langkah 1`, bounces asli, PNG penuh).
8. **Satuin**: `./gabung.sh /dev/shm/gambar /content/film.mp4 24 suara.wav` (otomatis upscale 720p→1080p Lanczos, sinkron on-twos 12→24fps atau `INTERP=rife`, dan encode GPU NVENC).
9. **Download, buka filenya, baru matiin runtime** yang lu bikin.

## Dua macam film

| Film | Cara render |
|---|---|
| File `.blend` | `./render.sh film.blend [--out /dev/shm/gambar --awal 1 --akhir 240 --ukuran 1080x1920 --sampel 8]`. Default Turbo: `--langkah 2` (12 fps unik), JPEG 95, output ke `/dev/shm` kalau RAM cukup |
| Skrip Python (`import bpy`) | `./render.sh film.py ARGUMEN {i} {n}`. Skripnya nggak perlu diubah buat GPU/Turbo |

Skrip Python harus bisa dua hal: ngerender cuma jatahnya (`daftar_gambar[i::n]`) dan ngelewatin gambar yang filenya sudah ada. Simpan ke nama sementara dulu, terus `os.replace`, biar gambar setengah jadi nggak dikira beres. Contoh pendeknya di `contoh/bola.py`. Kalau skripnya baca argumen sesudah `--`, tulis `--` di argumennya.

## Yang diatur otomatis (mode Turbo bawaan)

- **Cycles GPU + CPU paralel (hybrid)** lewat OptiX (+ CPU), cadangannya CUDA (+ CPU). Thread CPU dibagi otomatis sesuai jumlah proses (`RC_PROSES`). Mau GPU saja: `RC_HYBRID=0` atau `--gpu-only`. Nggak ada GPU = berhenti dengan kode 3 (kecuali worker CPU `RC_PAKSA_CPU=1`).
- **Tuning Cycles Turbo (`RC_TURBO=1` bawaan):** `max_bounces=4` (diffuse 2, glossy 2, transmission 2, volume 0), caustics mati, `adaptive_sampling` nyala (`0.05`).
- **Auto-skala 2/3 (`RC_SKALA=auto`):** resolusi `>= 1280px` otomatis dirender di 2/3-nya (`1080x1920` → `720x1280`), lalu di-upscale balik ke `1080x1920` di `gabung.sh`.
- **Simpan super cepat:** `.blend` default ke **JPEG 95** di **RAM disk `/dev/shm`** (fallback ke disk lokal kalau `/dev/shm` < 2 GB); skrip `.py` yang pakai PNG otomatis diset **kompresi 0** (`RC_FORMAT=auto`) biar nggak makan waktu CPU.
- **On-twos 12 fps → 24 fps:** `.blend` default `--langkah 2`; `gabung.sh` otomatis deteksi langkah 2 dan sinkron ke 24 fps (`INTERP=ontwos` bawaan, atau `INTERP=rife` kalau `rife-ncnn-vulkan` terpasang).
- **Denoiser OpenImageDenoise di GPU** (otomatis di CPU buat worker CPU) + **Persistent data nyala**. **Jangan pindah ke OptiX denoiser**, di Colab error `Failed to create OptiX denoiser`.
- **Matikan Turbo kapan saja:** pakai `--kualitas-penuh` atau `RC_TURBO=0`.

Semua ini dipasang tiap render mulai, jadi menang walau filmnya nyetel `device = 'CPU'`.

## Angka patokan (L4, 12 core, 1080x1920, 8 sampel)

| Film | 1 proses | 3 proses | 8 proses |
|---|---|---|---|
| Skrip Python, tokoh dihitung tiap gambar | 2,0 detik | 0,79 | **0,49** |
| `.blend` ringan | 0,59 | **0,24** | nggak nambah cepat |

- Tiap proses makan sekitar 2 GB memori GPU. Di L4 (22 GB) 8 proses aman, 12 sudah mepet dan kadang gagal.
- Dengan mode Turbo bawaan (720p + bounces 4 + JPEG/PNG0 di `/dev/shm` + on-twos 12 fps), animasi 3 menit di L4 bisa tembus **di bawah 10 menit**.
- Mulai tiap proses butuh 5 sampai 20 detik buat nyusun adegan.

## Kalau ada masalah

| Yang kelihatan | Artinya |
|---|---|
| Kode 3, `GPU nggak ketemu` | Runtime-nya tanpa GPU, atau `siap.sh` belum dijalanin |
| `llvmpipe` di EEVEE | Driver grafis belum kedaftar. Jalanin `./siap.sh` |
| `out of memory` | Turunin `--proses`. Gambar yang kena nggak disimpan, jadi aman dilanjut |
| `GAGAL: ... proses berhenti` | Baca `log/proses.N`, benerin, jalanin perintah yang sama lagi |
| Kolom `gerak` di `ukur.py` paling besar | Skrip Python-nya yang lama, bukan GPU. Bake dulu jadi `.blend`/`.abc`, tambahin proses, atau coba `--gpu-only` |
| Kolom `kirim` paling besar | Terlalu banyak benda berubah tiap gambar, atau modifier berat |
| Runtime hilang | Colab matiin runtime yang nggak dipanggil sekitar 20 menit. Panggil paling lama tiap 10 menit, dan salin gambar keluar sambil jalan |

## Larangan

- Mode hybrid GPU+CPU (`RC_HYBRID=1`) aman buat satu film, tapi kalau nyampur worker CPU terpisah (`--proses-cpu`) sama worker GPU di satu film bersampel rendah, cek dulu hasilnya — beda tipis di bintik dan tepinya kadang bisa kelihatan kedip.
- Jangan nulis gambar langsung ke Google Drive. Tulis ke `/dev/shm` atau `/content`, salin MP4-nya aja sesudah jadi.
- Jangan bikin file bernama `gpu.py`. Blender punya modul sendiri dengan nama itu.
- Jangan render lebih dari 8 sampel cuma karena takut kasar. Lihat dulu gambarnya: denoiser biasanya cukup.
- Repo ini publik. Jangan masukin aset film, token, atau data orang ke sini.
