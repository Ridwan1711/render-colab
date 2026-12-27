# render-colab

Alat buat ngerender film Blender di GPU + CPU Google Colab secara paralel, tanpa nunggu berjam-jam. Bisa dipakai buat film apa aja: file `.blend`, atau film yang dibikin lewat skrip Python (`import bpy`).

Diukur di Colab L4 pakai adegan malam dari satu film 3D, 1080x1920, 8 sampel:

| | Detik per gambar | 1.800 gambar |
|---|---|---|
| Skrip film apa adanya, GPU nganggur | 12 | 6 jam |
| Pakai repo ini, 1 proses | 2,0 | 1 jam |
| Pakai repo ini, 8 proses barengan | **0,5** | **15 sampai 20 menit** |

Gambarnya praktis sama. Film lain bisa beda, jadi `ukur.py` ngasih tau angkanya sebelum render penuh.

## Paling gampang: tinggal klik

1. Buka [colab.ipynb di Colab](https://colab.research.google.com/github/Ridwan1711/render-colab/blob/main/colab.ipynb).
2. Pilih **Runtime > Change runtime type > L4**. Kalau nggak kebagian, T4.
3. Jalanin kotaknya dari atas ke bawah.

## Lewat terminal

```bash
git clone https://github.com/Ridwan1711/render-colab && cd render-colab
./siap.sh
python3 ukur.py --total 240 film.blend
./render.sh --proses 3 --total 240 film.blend --out gambar/film
./gabung.sh gambar/film film.mp4 24 musik.wav
```

Secara default, Cycles jalan **hybrid GPU + CPU paralel** (`RC_HYBRID=1`) dan thread CPU otomatis dibagi rata ke tiap proses. Kalau mau tambahan worker CPU terpisah jalan paralel bareng GPU, atau mau GPU saja:

```bash
# Tambah 2 worker CPU paralel bareng 4 worker GPU
./render.sh --proses 4 --proses-cpu 2 --total 240 film.blend --out gambar/film

# Mode GPU-only (kalau CPU mau fokus ngitung skrip Python)
./render.sh --proses 6 --gpu-only --total 240 film.py ... {i} {n}
```

Render yang putus tinggal dijalanin lagi dengan perintah yang sama. Gambar yang sudah jadi dilewati.

## Lewat AI

Kirim ini ke Claude, Gemini, atau AI lain:

> Render film Blender gue di Google Colab pakai repo https://github.com/Ridwan1711/render-colab. Baca AGENTS.md di repo itu dulu, ukur pakai ukur.py, kasih tau gue perkiraan waktunya, baru render penuh.

## Isinya

| File | Gunanya |
|---|---|
| `siap.sh` | Siapin Colab yang masih kosong: Blender, driver grafis buat EEVEE, cek GPU |
| `gpu_cycles.py` | Nyalain GPU + CPU paralel (hybrid), denoiser di GPU, dan persistent data. Berhenti kalau GPU-nya nggak kepakai |
| `render.sh` | Render beberapa proses GPU & CPU barengan, bisa dilanjut kalau putus |
| `ukur.py` | Coba beberapa gambar, kasih tau bagian mana yang lama dan perkiraan waktu totalnya |
| `gabung.sh` | Cek gambar yang bolong, terus satuin jadi MP4 |
| `colab.ipynb` | Versi tinggal klik |
| `render_blend.py`, `jalan.py` | Dipanggil `render.sh`: satu buat file `.blend`, satu buat skrip Python |
| `contoh/bola.py` | Film kecil buat nyoba |
| `AGENTS.md`, `SKILL.md` | Petunjuk buat AI |

## Kenapa render di Colab bisa berjam-jam

1. **GPU-nya nganggur.** Milih runtime GPU nggak bikin Blender otomatis pakai GPU. Kalau skripnya masih `device = 'CPU'`, render jalan di CPU tanpa peringatan apa pun.
2. **Penghilang bintik (denoiser) jalan di CPU.** Harus dinyalain sendiri lewat `denoising_use_gpu`.
3. **Persistent data mati.** Semua benda dan tekstur dikirim ulang ke GPU tiap gambar.
4. **GPU nunggu gerak dihitung.** Film yang dibikin lewat Python ngitung pose tokohnya di satu core CPU. Makanya beberapa proses barengan nolong banget.

Pengaruh tiap setelan, 1 proses di L4:

| Setelan | Film A | Film B |
|---|---|---|
| Semua beres | 2,0 detik | 1,6 detik |
| 32 sampel, bukan 8 | 2,5 | 3,1 |
| Denoiser di CPU | 2,5 | 7,1 |
| Persistent data mati | 2,9 | 2,8 |

Di film A, dari 2,0 detik itu cuma 0,3 yang dikerjain GPU. Sisanya 1,3 ngitung gerak, 0,2 ngirim adegan, dan 0,2 nyimpen gambar.

## Catatan

- Default-nya Blender 5.3.1. File `.blend` dari versi lain: `BLENDER=4.5.18 ./siap.sh`. Versi yang ada: [bpy di PyPI](https://pypi.org/project/bpy/#history).
- Simulasi (kain, air, asap) harus di-bake dulu, karena gambarnya dikerjain nggak urut.
- Efek di compositor yang butuh gambar sebelumnya nggak didukung, alasannya sama.
- Mode hybrid GPU+CPU (`RC_HYBRID=1`) aman buat satu film. Kalau nyampur worker CPU terpisah (`--proses-cpu`) sama worker GPU di satu film bersampel rendah, cek dulu hasilnya karena bintik dan tepinya bisa sedikit beda.
- EEVEE juga sudah dicoba di L4 dan jalan di GPU-nya.
- Baru diuji di L4. T4 mestinya jalan juga, tapi lebih lama dan jumlah prosesnya lebih sedikit karena memorinya 16 GB.
- Compute units kepakai selama runtime nyala, bukan cuma waktu render. Matiin begitu videonya sudah aman.
