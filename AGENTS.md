# Petunjuk buat AI yang ngerender pakai repo ini

Isi repo: alat umum buat render Blender (Cycles atau EEVEE) di GPU Google Colab. Bash dan Python biasa, jadi bisa dipakai lewat konektor Colab, notebook, atau terminal. Adegan, tokoh, dan aset film TIDAK disimpan di sini.

## Urutan kerja

1. **Beresin film di mesin lu dulu.** GPU makan compute units selama runtime nyala. Cek gerak dan komposisi pakai gambar kecil sebelum nyalain runtime.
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
7. **Render** pakai jumlah proses yang paling cepat tadi:
   ```bash
   nohup ./render.sh --proses 4 --total 1848 /content/film/film.blend --out /content/gambar > render.log 2>&1 &
   tail -n 2 render.log
   ```
8. **Satuin**: `JUMLAH=1848 ./gabung.sh /content/gambar /content/film.mp4 24 suara.wav`
9. **Download, buka filenya, baru matiin runtime** yang lu bikin.

## Dua macam film

| Film | Cara render |
|---|---|
| File `.blend` | `./render.sh film.blend --out DIR [--awal 1 --akhir 240 --ukuran 1080x1920 --sampel 8]`. Pembagian gambar diatur sendiri |
| Skrip Python (`import bpy`) | `./render.sh film.py ARGUMEN {i} {n}`. Skripnya nggak perlu diubah buat GPU |

Skrip Python harus bisa dua hal: ngerender cuma jatahnya (`daftar_gambar[i::n]`) dan ngelewatin gambar yang filenya sudah ada. Simpan ke nama sementara dulu, terus `os.replace`, biar gambar setengah jadi nggak dikira beres. Contoh pendeknya di `contoh/bola.py`. Kalau skripnya baca argumen sesudah `--`, tulis `--` di argumennya.

## Yang diatur otomatis (gpu_cycles.py)

- Cycles pakai GPU lewat OptiX, cadangannya CUDA. Nggak ada GPU = berhenti dengan kode 3, bukan diam-diam pindah ke CPU.
- Denoiser OpenImageDenoise jalan di GPU. **Jangan pindah ke OptiX denoiser**, di Colab error `Failed to create OptiX denoiser`.
- Persistent data nyala, jadi benda dan tekstur yang nggak berubah nggak dikirim ulang.
- Sampel, ukuran, warna, dan cahaya nggak disentuh. Mau ganti sampel: `RC_SAMPEL=8`.

Semua ini dipasang tiap render mulai, jadi menang walau filmnya nyetel `device = 'CPU'`.

## Angka patokan

Diukur di L4, satu film 3D 1080x1920, 8 sampel, denoiser nyala: 1,6 detik per gambar dengan 1 proses, 1,05 dengan 3 proses. Denoiser di CPU: 7,1 detik. Persistent data mati: 2,8 detik. Film lain bisa beda jauh, jadi tetap ukur.

## Kalau ada masalah

| Yang kelihatan | Artinya |
|---|---|
| Kode 3, `GPU nggak ketemu` | Runtime-nya tanpa GPU, atau `siap.sh` belum dijalanin |
| `llvmpipe` di EEVEE | Driver grafis belum kedaftar. Jalanin `./siap.sh` |
| `out of memory` | Turunin `--proses` |
| `GAGAL: ... proses berhenti` | Baca `log/proses.N`, benerin, jalanin perintah yang sama lagi |
| Kolom `gerak` di `ukur.py` paling besar | Skrip Python-nya yang lama, bukan GPU. Tambahin proses, atau simpan hitungan yang sama buat semua gambar |
| Kolom `kirim` paling besar | Terlalu banyak benda berubah tiap gambar, atau modifier berat |
| Runtime hilang | Colab matiin runtime yang nggak dipanggil sekitar 20 menit. Panggil paling lama tiap 10 menit, dan salin gambar keluar sambil jalan |

## Larangan

- Jangan nulis gambar langsung ke Google Drive. Salin videonya aja sesudah jadi.
- Jangan bikin file bernama `gpu.py`. Blender punya modul sendiri dengan nama itu.
- Jangan render lebih dari 8 sampel cuma karena takut kasar. Lihat dulu gambarnya: denoiser biasanya cukup.
- Repo ini publik. Jangan masukin aset film, token, atau data orang ke sini.
