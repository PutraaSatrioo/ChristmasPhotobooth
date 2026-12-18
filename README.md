# Christmas Photobooth

Aplikasi web photobooth bertema **Natal (Merah & Putih + Ornamen Hijau Cemara)** lengkap dengan **animasi salju jatuh**, **animasi pohon Natal berkelap-kelip**, **lampu Natal**, **8 gaya filter Natal instan**, **4 template photostrip Natal (3 foto)**, **GIF animasi salju**, **Story 1080×1920**, **upload otomatis ke Google Drive**, serta **QR Code** di akhir sesi agar tamu bisa langsung mengunduh seluruh hasil foto ke ponsel.

Arsitektur dan alur kerjanya dirancang menyerupai sistem **Pixora Photobooth** (Flask + Pillow + Google Drive Uploader + QR Code + Panel Admin), namun langsung siap jalan tanpa memerlukan server GPU tambahan.

---

## Fitur Utama

- **Tema Natal Merah & Putih + Ornamen Hijau**:
  - Animasi salju jatuh berlapis (*canvas snowfall*) yang bisa dinyalakan/dimatikan.
  - Animasi pohon Natal dengan lampu hias berkelap-kelip & bintang menyala di sudut latar.
  - Rangkaian lampu Natal (*fairy string lights*) & ornamen bola Natal bergoyang di bagian atas.
  - Efek suara hitung mundur, jepretan kamera, dan jingle Natal via Web Audio API.
- **Alur Kiosk & Mobile Lengkap**:
  1. **Layar Selamat Datang**: Preview kamera live, input nama tamu & email (opsional), dan keyboard layar sentuh (*virtual keyboard*).
  2. **Studio Foto**: Pilih 1 dari **8 Gaya Natal** (*Classic Noel*, *Snowy Glow*, *Cozy Warm*, *Candy Pop*, *Pine & Holly*, *Vintage Noel*, *Golden Eve*, *Natural Snow*) dengan preview langsung di kamera, ambil 5 foto otomatis (hitung mundur 3-2-1 + flash + full-screen desktop), atau unggah 5 foto dari perangkat.
  3. **Pemilihan 3 Foto & Template Frame Natal**: Pilih 3 foto terbaik sesuai urutan atas-ke-bawah dan pilih template photostrip Natal (*Crimson Noel*, *Snowy White*, *Pine Garland*, *Candy Cane*).
  4. **Halaman Hasil & QR Code**: Menampilkan **Photostrip Natal (JPG)**, **GIF Animasi Salju**, **Story 1080×1920**, **Paket ZIP**, serta **QR Code Google Drive** (dengan fallback QR Wi-Fi lokal jika Drive belum dihubungkan).
- **Integrasi Google Drive & Kirim Email**:
  - Mendukung **Google Apps Script Webhook (`GAS_WEBHOOK_URL`)** — cara termudah, siap pakai dari `docs/google_apps_script.gs`, dan kompatibel dengan Vercel.
  - Mendukung **Google Drive OAuth (`client_secret.json` + `token.json` / `GDRIVE_TOKEN_JSON`)** untuk upload langsung via Drive API v3.
  - Panel Admin (`ADMIN`, PIN default: `1225`) untuk mengatur `GAS_WEBHOOK_URL`, `GDRIVE_FOLDER_ID`, `FRAME_GDRIVE_FOLDER_ID`, dan SMTP secara langsung dari browser.

---

## Cara Menjalankan Secara Lokal

### 1. Install Dependensi
```bash
pip install -r requirements.txt
```

### 2. Jalankan Server
```bash
python photobooth.py
```
Buka browser dan kunjungi:
```text
http://127.0.0.1:5000
```

---

## Cara Menghubungkan Google Drive & QR Code

### Opsi A — Google Apps Script Webhook (Paling Mudah & Direkomendasikan)
1. Buat folder baru di Google Drive untuk menyimpan foto tamu, lalu salin **Folder ID** dari URL-nya (`https://drive.google.com/drive/folders/<FOLDER_ID>`).
2. Buka [script.google.com](https://script.google.com/) → **New project**.
3. Salin seluruh kode dari [`docs/google_apps_script.gs`](docs/google_apps_script.gs) dan ganti `DEFAULT_FOLDER_ID` dengan Folder ID kamu.
4. Klik **Deploy → New deployment → Web app**:
   - **Execute as**: `Me`
   - **Who has access**: `Anyone`
5. Salin **Web app URL** (`https://script.google.com/macros/s/.../exec`).
6. Klik tombol **ADMIN** di pojok kiri atas aplikasi (PIN default: `1225`), tempel URL ke kolom **Google Apps Script Webhook URL**, lalu klik **Simpan Pengaturan** (atau isi `GAS_WEBHOOK_URL` di file `.env`).

### Opsi B — Google Drive OAuth Desktop App
1. Buat OAuth Client ID tipe **Desktop app** di Google Cloud Console (aktifkan Google Drive API), lalu simpan sebagai `client_secret.json` di root project.
2. Isi `GDRIVE_FOLDER_ID` di `.env` atau `gdrive_config.json` (atau lewat Panel Admin).
3. Saat sesi pertama diunggah, browser akan meminta izin akun Google sekali dan menyimpan `token.json`.

---

## Menambah Template Frame Natal Sendiri

Letakkan file gambar PNG (dengan 3 kotak foto transparan, hijau, atau putih) ke folder `frame/Natal/` — aplikasi otomatis mendeteksi posisi 3 slot foto dan menampilkannya di pemilih frame! Kamu juga bisa meregenerasi 4 frame bawaan lewat:
```bash
python scripts/generate_assets.py
```

---

## Struktur Proyek

```text
ChristmasPhotobooth/
├── photobooth.py                # Server Flask, filter Natal, komposer frame/GIF/Story/ZIP
├── gdrive_uploader.py           # Uploader Google Drive (GAS Webhook & OAuth) + QR generator
├── requirements.txt             # Dependensi Python
├── vercel.json                  # Konfigurasi deploy Vercel
├── .env.example                 # Contoh konfigurasi environment
├── gdrive_config.example.json   # Contoh konfigurasi folder Google Drive
├── docs/
│   └── google_apps_script.gs    # Script Google Apps Script siap deploy
├── scripts/
│   └── generate_assets.py       # Generator 4 frame photostrip Natal & 8 thumbnail gaya
├── frame/Natal/                 # Template frame photostrip Natal (PNG 900x2400)
├── data/style-images/           # Thumbnail 8 gaya Natal
├── templates/
│   ├── photobooth.html          # Halaman utama kiosk & mobile
│   └── share.html               # Halaman unduh mobile untuk QR fallback lokal
└── static/
    ├── photobooth.css           # Tema merah-putih Natal + animasi lampu & pohon Natal
    └── photobooth.js            # Animasi salju, kamera, picker, & workflow QR Drive
```
