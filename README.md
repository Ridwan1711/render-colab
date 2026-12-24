# render-colab

Alat buat ngerender film Blender di GPU Google Colab, tanpa nunggu berjam-jam. Bisa dipakai buat film apa aja: file `.blend`, atau film yang dibikin lewat skrip Python (`import bpy`).

Colab yang masih kosong siap dipakai dalam sekitar 20 detik. Di film yang pernah diukur, satu gambar 1080x1920 di GPU L4 sekitar 1 detik. `ukur.py` ngasih tau angka buat film sendiri sebelum render penuh.

> **Status 25 Desember 2026:** versi pertama. Sudah diuji di Colab tanpa GPU dan di Blender 4.5 dan 5.3. Uji di GPU L4 menyusul.

## Paling gampang: tinggal klik

1. Buka [colab.ipynb di Colab](https://colab.research.google.com/github/Ridwan1711/render-colab/blob/main/colab.ipynb).
2. Pilih **Runtime > Change runtime type > L4**. Kalau nggak kebagian, T4.
3. Jalanin kotaknya dari atas ke bawah.

## Lewat terminal

```bash
git clone https://github.com/Ridwan1711/render-colab && cd render-colab
./siap.sh
python3 ukur.py --proses 1,3,5 --total 240 film.blend
./render.sh --proses 3 --total 240 film.blend --out gambar/film
./gabung.sh gambar/film film.mp4 24 musik.wav
```

Render yang putus tinggal dijalanin lagi dengan perintah yang sama. Gambar yang sudah jadi dilewati.

## Lewat AI

Kirim ini ke Claude, Gemini, atau AI lain:

> Render film Blender gue di Google Colab pakai repo https://github.com/Ridwan1711/render-colab. Baca AGENTS.md di repo itu dulu, ukur pakai ukur.py, kasih tau gue perkiraan waktunya, baru render penuh.

## Isinya

| File | Gunanya |
|---|---|
| `siap.sh` | Siapin Colab yang masih kosong: Blender, driver grafis buat EEVEE, cek GPU |
| `gpu_cycles.py` | Nyalain GPU, denoiser di GPU, dan persistent data. Berhenti kalau GPU-nya nggak kepakai |
| `render.sh` | Render beberapa proses barengan, bisa dilanjut kalau putus |
| `ukur.py` | Coba beberapa gambar, kasih tau bagian mana yang lama dan perkiraan waktu totalnya |
| `gabung.sh` | Cek gambar yang bolong, terus satuin jadi MP4 |
| `colab.ipynb` | Versi tinggal klik |
| `render_blend.py`, `jalan.py` | Dipanggil `render.sh`: satu buat file `.blend`, satu buat skrip Python |
| `contoh/bola.py` | Film kecil buat nyoba |
| `AGENTS.md`, `SKILL.md` | Petunjuk buat AI |

## Kenapa render di Colab bisa berjam-jam

GPU-nya nyala, tapi kerjaannya masih dipegang CPU. Ini diukur di L4 pakai satu film 3D 1080x1920:

| Setelan | Detik per gambar |
|---|---|
| Penghilang bintik (denoiser) jalan di CPU | 7,1 |
| 32 sampel, bukan 8 | 3,1 |
| Persistent data mati, semua benda dikirim ulang tiap gambar | 2,8 |
| Semua di atas dibenerin, 1 proses | 1,6 |
| Dibenerin, 3 proses barengan | **1,05** |

Buat film yang dibikin lewat Python, ada satu lagi: ngitung gerak tokohnya jalan di satu core CPU, dan GPU nunggu. Itu yang ditutup sama beberapa proses barengan. Kolom `gerak` di `ukur.py` nunjukin seberapa besar.

## Catatan

- Default-nya Blender 5.3.1. File `.blend` dari versi lain: `BLENDER=4.5.18 ./siap.sh`. Versi yang ada: [bpy di PyPI](https://pypi.org/project/bpy/#history).
- Simulasi (kain, air, asap) harus di-bake dulu, karena gambarnya dikerjain nggak urut.
- Efek di compositor yang butuh gambar sebelumnya nggak didukung, alasannya sama.
- Compute units kepakai selama runtime nyala, bukan cuma waktu render. Matiin begitu videonya sudah aman.

