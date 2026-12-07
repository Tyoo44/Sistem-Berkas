# Kompresor Studio

Aplikasi desktop berbasis **Python (`pywebview`)** dan web UI (**HTML, CSS, JavaScript**) untuk mengompresi dan memulihkan berkas (*lossless compression*) ke dalam format kontainer biner **`.dct`** dengan verifikasi integritas **CRC32**.

---

## Fitur Utama

* **3 Algoritma Kompresi Lossless**
  * **Huffman Coding:** Kompresi berbasis statistik frekuensi kemunculan byte menggunakan pohon biner (*prefix-free*).
  * **LZ77 (LZSS):** Kompresi berbasis kamus dinamis dengan *sliding window* 4 KB (`4096` byte) untuk menangkap pengulangan pola kata/byte.
  * **RLE (Run-Length Encoding):** Memadatkan deretan byte identik yang berurutan (maksimal 255 byte per blok).
* **Kontainer `.dct` & Cek CRC32:** Menyimpan metadata berkas asli beserta checksum CRC32 di dalam header `DCT1` sehingga hasil dekompresi (`restored_<nama_file>`) terjamin **100% identik** tanpa kerusakan data.
* **Analisis Frekuensi Byte:** Menampilkan tabel distribusi 120 simbol byte yang paling sering muncul lengkap dengan nilai desimal/hex, bobot persentase, dan kode biner Huffman-nya.

---

## Struktur Proyek

```text
SISTEM BERKAS/
├── kompresor_v1.py   # Backend Python: algoritma kompresi, parser .dct, CRC32, & API pywebview
├── index.html        # Struktur tampilan utama aplikasi
├── style.css         # Styling antarmuka (dark mode / cyberdeck HUD)
├── script.js         # Logika interaksi UI, kalkulasi metrik, & filter tabel byte
└── README.md         # Dokumentasi proyek
```

---

## Cara Menjalankan

1. **Instal library `pywebview`** (pastikan Python 3 sudah terinstal):
   ```bash
   pip install pywebview
   ```

2. **Jalankan aplikasi utama:**
   ```bash
   python kompresor_v1.py
   ```

3. **Alur Penggunaan:**
   * **Compress:** Klik **Browse File** $\rightarrow$ pilih algoritma (*Huffman*, *LZ77*, atau *RLE*) $\rightarrow$ klik **Compress ke .dct**.
   * **Decompress:** Pilih berkas `.dct` $\rightarrow$ klik **Decompress & Verifikasi CRC32** (algoritma otomatis terdeteksi dari header).

---

## Format Header `.dct`

Setiap berkas `.dct` diawali header biner (*big-endian*) sebelum masuk ke data hasil kompresi:

| Ukuran | Field | Keterangan |
| :--- | :--- | :--- |
| 4 byte | `MAGIC` | Penanda format valid (`DCT1`) |
| 1 byte | `algo_id` | Kode algoritma (`1` = RLE, `2` = Huffman, `3` = LZ77) |
| 2 byte | `name_len` | Panjang nama berkas asli |
| *N* byte | `orig_name` | Nama berkas asli (UTF-8) |
| 8 byte | `orig_size` | Ukuran berkas awal (byte) |
| 4 byte | `crc32` | Checksum CRC32 berkas sumber |
| Sisa byte | `payload` | Aliran byte terkompresi |

---
