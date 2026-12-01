# Video Klipper V1

Versi pertama: upload video -> pilih start/end -> FFmpeg membuat MP4 H.264/AAC -> validasi -> preview -> download.

## Kebutuhan

- Windows
- Python 3.11+
- FFmpeg + ffprobe di PATH

Cek:
```bat
python --version
ffmpeg -version
ffprobe -version
```

## Menjalankan

Klik:
```text
start.bat
```

Kemudian buka:
```text
http://127.0.0.1:8787
```

## GitHub Pages

Folder `frontend` dapat dipasang sebagai halaman GitHub Pages untuk tampilan, tetapi pemrosesan video V1 berjalan di backend lokal. Untuk penggunaan pribadi paling stabil, gunakan halaman lokal `http://127.0.0.1:8787` yang sudah menyajikan frontend dan backend sekaligus.

Jika nanti ingin tampilan Pages tetap dipakai, frontend dapat diarahkan ke backend lokal/secure gateway. Jangan memasukkan video besar ke repository GitHub.

## Output

Clip dihasilkan sebagai:
- MP4
- H.264
- AAC
- yuv420p
- faststart

Audio sumber dipetakan bila tersedia. Output divalidasi ulang dengan ffprobe sebelum dianggap selesai.
