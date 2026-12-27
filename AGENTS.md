# Petunjuk buat AI yang ngerender pakai repo ini

Isi repo: alat umum buat render Blender (Cycles atau EEVEE) di GPU + CPU Google Colab secara paralel. Bash dan Python biasa, jadi bisa dipakai lewat konektor Colab, notebook, atau terminal. Adegan, tokoh, dan aset film TIDAK disimpan di sini.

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
7. **Render** pakai jumlah proses yang disaranin `ukur.py`:
   ```bash
   nohup ./render.sh --proses 4 --total 1848 /content/film/film.blend --out /content/gambar > render.log 2>&1 &
   tail -n 2 render.log
   ```
   Bisa juga tambahin worker CPU paralel bareng worker GPU pakai `--proses-cpu N` (misal `./render.sh --proses 4 --proses-cpu 2 ...`), atau matiin hybrid CPU+GPU di Cycles pakai `--gpu-only`.
8. **Satuin**: `JUMLAH=1848 ./gabung.sh /content/gambar /content/film.mp4 24 suara.wav`
9. **Download, buka filenya, baru matiin runtime** yang lu bikin.

## Dua macam film

| Film | Cara render |
|---|---|
| File `.blend` | `./render.sh film.blend --out DIR [--awal 1 --akhir 240 --ukuran 1080x1920 --sampel 8]`. Pembagian gambar diatur sendiri |
| Skrip Python (`import bpy`) | `./render.sh film.py ARGUMEN {i} {n}`. Skripnya nggak perlu diubah buat GPU |

Skrip Python harus bisa dua hal: ngerender cuma jatahnya (`daftar_gambar[i::n]`) dan ngelewatin gambar yang filenya sudah ada. Simpan ke nama sementara dulu, terus `os.replace`, biar gambar setengah jadi nggak dikira beres. Contoh pendeknya di `contoh/bola.py`. Kalau skripnya baca argumen sesudah `--`, tulis `--` di argumennya.

## Yang diatur otomatis (gpu_cycles.py)

- **Cycles pakai GPU + CPU paralel (hybrid)** lewat OptiX (+ CPU), cadangannya CUDA (+ CPU). Thread CPU dibagi otomatis sesuai jumlah proses (`RC_PROSES`). Mau GPU saja tanpa CPU: set `RC_HYBRID=0` atau pakai `--gpu-only`. Nggak ada GPU = berhenti dengan kode 3 (kecuali worker khusus CPU dengan `RC_PAKSA_CPU=1`).
- **Worker CPU paralel tambahan**: `./render.sh --proses 4 --proses-cpu 2 ...` menjalankan proses GPU dan proses CPU barengan di folder output yang sama (pembagian `{i}` dan `{n}` otomatis ikut total proses).
- Denoiser OpenImageDenoise jalan di GPU (otomatis di CPU buat worker CPU). **Jangan pindah ke OptiX denoiser**, di Colab error `Failed to create OptiX denoiser`.
- Persistent data nyala, jadi benda dan tekstur yang nggak berubah nggak dikirim ulang.
- Sampel, ukuran, warna, dan cahaya nggak disentuh. Mau ganti sampel: `RC_SAMPEL=8`.

Semua ini dipasang tiap render mulai, jadi menang walau filmnya nyetel `device = 'CPU'`.

## Angka patokan (L4, 12 core, 1080x1920, 8 sampel)

| Film | 1 proses | 3 proses | 8 proses |
|---|---|---|---|
| Skrip Python, tokoh dihitung tiap gambar | 2,0 detik | 0,79 | **0,49** |
| `.blend` ringan | 0,59 | **0,24** | nggak nambah cepat |

- Tiap proses makan sekitar 2 GB memori GPU. Di L4 (22 GB) 8 proses aman, 12 sudah mepet dan kadang gagal.
- Film yang sama tanpa GPU di mesin itu juga: 12 detik per gambar.
- Mulai tiap proses butuh 5 sampai 20 detik buat nyusun adegan. Buat rentang pendek, waktu totalnya jadi lebih dari angka di atas.

## Kalau ada masalah

| Yang kelihatan | Artinya |
|---|---|
| Kode 3, `GPU nggak ketemu` | Runtime-nya tanpa GPU, atau `siap.sh` belum dijalanin |
| `llvmpipe` di EEVEE | Driver grafis belum kedaftar. Jalanin `./siap.sh` |
| `out of memory` | Turunin `--proses`. Gambar yang kena nggak disimpan, jadi aman dilanjut |
| `GAGAL: ... proses berhenti` | Baca `log/proses.N`, benerin, jalanin perintah yang sama lagi |
| Kolom `gerak` di `ukur.py` paling besar | Skrip Python-nya yang lama, bukan GPU. Tambahin proses, coba `--gpu-only` biar core CPU fokus ngitung gerak, atau simpan hitungan yang sama buat semua gambar |
| Kolom `kirim` paling besar | Terlalu banyak benda berubah tiap gambar, atau modifier berat |
| Runtime hilang | Colab matiin runtime yang nggak dipanggil sekitar 20 menit. Panggil paling lama tiap 10 menit, dan salin gambar keluar sambil jalan |

## Larangan

- Mode hybrid GPU+CPU (`RC_HYBRID=1`) aman buat satu film, tapi kalau nyampur worker CPU terpisah (`--proses-cpu`) sama worker GPU di satu film bersampel rendah, cek dulu hasilnya — beda tipis di bintik dan tepinya kadang bisa kelihatan kedip.
- Jangan nulis gambar langsung ke Google Drive. Salin videonya aja sesudah jadi.
- Jangan bikin file bernama `gpu.py`. Blender punya modul sendiri dengan nama itu.
- Jangan render lebih dari 8 sampel cuma karena takut kasar. Lihat dulu gambarnya: denoiser biasanya cukup.
- Repo ini publik. Jangan masukin aset film, token, atau data orang ke sini.
