# render-colab

Alat buat ngerender film Blender di GPU + CPU Google Colab secara paralel dengan **mode Turbo aktif bawaan** (target: animasi 3 menit beres di bawah 10 menit di L4). Bisa dipakai buat film apa aja: file `.blend`, atau film yang dibikin lewat skrip Python (`import bpy`).

Diukur di Colab L4 pakai adegan malam dari satu film 3D, 1080x1920, 8 sampel:

| | Detik per gambar | 1.800 gambar |
|---|---|---|
| Skrip film apa adanya, GPU nganggur | 12 | 6 jam |
| Pakai repo ini, 1 proses | 2,0 | 1 jam |
| Pakai repo ini, 8 proses barengan | **0,5** | **15 sampai 20 menit** |

Dengan **mode Turbo bawaan** (Cycles hybrid GPU+CPU, max bounces 4 + adaptive sampling, render 720p lalu auto-upscale 1080p, simpan JPEG 95 / PNG0 ke RAM disk `/dev/shm`, plus `--langkah 2` on-twos 12→24fps atau RIFE), render animasi 3 menit di L4 bisa tembus **di bawah 10 menit**.

## Paling gampang: tinggal klik

1. Buka [colab.ipynb di Colab](https://colab.research.google.com/github/Ridwan1711/render-colab/blob/main/colab.ipynb).
2. Pilih **Runtime > Change runtime type > L4**. Kalau nggak kebagian, T4.
3. Jalanin kotaknya dari atas ke bawah.

## Lewat terminal

```bash
git clone https://github.com/Ridwan1711/render-colab && cd render-colab
./siap.sh
python3 ukur.py --total 240 film.blend
./render.sh --proses 3 --total 240 film.blend
./gabung.sh /dev/shm/gambar/film film.mp4 24 musik.wav
```

Opsi cepat lain yang sering dipakai:

```bash
# Pindah ke EEVEE Next di GPU L4 (super ngebut buat gaya kartun/stylized)
./render.sh --proses 4 --eevee --total 4320 film.blend

# Tambah 2 worker CPU paralel bareng 4 worker GPU
./render.sh --proses 4 --proses-cpu 2 --total 240 film.blend --out /dev/shm/gambar

# Mode GPU-only (kalau CPU mau fokus ngitung skrip Python)
./render.sh --proses 6 --gpu-only --total 240 film.py ... {i} {n}

# Matikan Turbo (resolusi 100%, semua frame, bounces asli, PNG penuh)
./render.sh --proses 4 --kualitas-penuh --total 240 film.blend --out /content/gambar

# Gabung pakai interpolasi AI RIFE 2x (kalau rife-ncnn-vulkan terpasang)
INTERP=rife ./gabung.sh /dev/shm/gambar/film film.mp4 24 musik.wav
```

Render yang putus tinggal dijalanin lagi dengan perintah yang sama. Gambar yang sudah jadi dilewati.

## Lewat AI

Kirim ini ke Claude, Gemini, atau AI lain:

> Render film Blender gue di Google Colab pakai repo https://github.com/Ridwan1711/render-colab. Baca AGENTS.md di repo itu dulu, ukur pakai ukur.py, kasih tau gue perkiraan waktunya, baru render penuh.

## Isinya

| File | Gunanya |
|---|---|
| `siap.sh` | Siapin Colab yang masih kosong: Blender, driver grafis buat EEVEE, cek GPU |
| `gpu_cycles.py` | Nyalain GPU + CPU paralel (hybrid) + mode Turbo (bounces 4, adaptive 0.05, auto-skala 2/3, PNG0), denoiser GPU, persistent data |
| `render.sh` | Render beberapa proses GPU & CPU barengan (`--eevee`, `--gpu-only`, `--proses-cpu`, `--kualitas-penuh`) |
| `ukur.py` | Coba beberapa gambar, kasih tau bagian mana yang lama dan perkiraan waktu totalnya |
| `gabung.sh` | Cek gambar bolong, auto-upscale 720p→1080p (Lanczos), auto-sinkron on-twos/RIFE, encode NVENC GPU |
| `colab.ipynb` | Versi tinggal klik |
| `render_blend.py`, `jalan.py` | Dipanggil `render.sh`: `.blend` default ke `/dev/shm` + JPEG 95 + `--langkah 2` |
| `contoh/bola.py` | Film kecil buat nyoba |
| `AGENTS.md`, `SKILL.md` | Petunjuk buat AI |

## Kenapa mode Turbo bisa jauh lebih cepat

1. **RAM disk (`/dev/shm`) + JPEG 95 / PNG kompresi 0:** Kompresi PNG bawaan makan ~0,20 detik CPU per frame. Tanpa kompresi / pakai JPEG 95 di RAM disk, waktu simpan turun ke **~0,01 detik**.
2. **Skala 2/3 (720×1280) + auto-upscale 1080×1920:** Menghitung cuma 44% piksel di Cycles, lalu `gabung.sh` upscale balik pakai Lanczos + sharpen halus.
3. **On-twos (`--langkah 2`) / RIFE GPU:** Render setengah jumlah frame (12 fps unik), lalu di-mux jadi 24 fps mulus/stylized.
4. **Cycles Turbo + Hybrid GPU+CPU:** `max_bounces=4`, caustics mati, `adaptive_sampling=0.05`, persistent data nyala, dan denoiser OpenImageDenoise di GPU.
5. **Tips skrip Python:** Kalau kolom `gerak` di `ukur.py` paling besar, bake animasi dulu jadi `.blend`/`.abc` atau update pose pakai `foreach_set` + NumPy (hindari `bpy.ops` di loop render).

## Catatan

- Default-nya Blender 5.3.1. File `.blend` dari versi lain: `BLENDER=4.5.18 ./siap.sh`. Versi yang ada: [bpy di PyPI](https://pypi.org/project/bpy/#history).
- Simulasi (kain, air, asap) harus di-bake dulu, karena gambarnya dikerjain nggak urut.
- Efek di compositor yang butuh gambar sebelumnya nggak didukung, alasannya sama.
- Mode hybrid GPU+CPU (`RC_HYBRID=1`) aman buat satu film. Kalau nyampur worker CPU terpisah (`--proses-cpu`) sama worker GPU di satu film bersampel rendah, cek dulu hasilnya karena bintik dan tepinya bisa sedikit beda.
- EEVEE Next sudah didukung di L4 lewat `--eevee` (`RC_ENGINE=eevee`).
- Baru diuji di L4. T4 mestinya jalan juga, tapi lebih lama dan jumlah prosesnya lebih sedikit karena memorinya 16 GB.
- Compute units kepakai selama runtime nyala, bukan cuma waktu render. Matiin begitu videonya sudah aman.
