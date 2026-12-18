# Christmas Photobooth

Aplikasi web photobooth bertema **Natal (Merah & Putih + Ornamen Hijau Cemara)** dengan **mekanik original Instant Christmas Mirror Booth**, terhubung langsung dengan **API Pixora** (NesaMate Bootstrap, Pixora AI *image-to-image*, dan Google Drive Upload + QR Code).

---

## Mekanik & Alur Baru

1. **Langsung Muncul Kamera di Awal (*Instant Christmas Mirror Stage*)**
   - Tanpa halaman form/login pembuka: pengunjung langsung melihat wajah mereka secara live di layar kamera utama berbingkai Natal dengan **animasi salju jatuh**, **pohon Natal berkelap-kelip**, **lampu Natal**, dan **ornamen bergoyang**.
   - Pilih salah satu dari **6 Gaya Natal** (*Classic Noel*, *Snowy Magic*, *Cozy Santa*, *Candy Pop*, *Pine & Holly*, *Golden Eve*) dan pilih engine **Filter Cepat** atau **Pixora AI Natal**.
2. **Pemotretan Full-Screen (`100vw × 100vh`)**
   - Klik **MULAI FOTO** (atau tekan `Spacebar`) → kamera langsung masuk ke mode **Full-Screen** penuh layar dengan panduan 3 pose Natal (*Senyum Natal Terbaik*, *Gaya Ceria & Peace*, *Pose Bebas*), hitung mundur `3-2-1`, efek suara lonceng/shutter, kilatan flash, dan *live filmstrip tray* di bagian bawah.
3. **Interactive Live Strip Studio (*Mekanik Versi Sendiri*)**
   - Setelah 3 pose terambil, ketiga foto langsung tampil **live di dalam template Photostrip Natal**!
   - **Retake 1 Pose Saja**: Klik langsung salah satu dari 3 slot foto pada photostrip untuk foto ulang hanya pose tersebut dalam mode full-screen tanpa mengulang sesi dari awal.
   - Ganti **4 Template Frame Natal** (*Crimson Noel*, *Snowy White*, *Pine Garland*, *Candy Cane*), ganti gaya/engine, dan isi nama/email opsional.
4. **Halaman Hasil + Hero QR Code Google Drive**
   - Hasil langsung menampilkan **Photostrip Natal**, **GIF Animasi Salju**, **Story 1080×1920**, **ZIP**, serta **QR Code Google Drive** berukuran besar yang terunggah otomatis memakai API Google Drive Pixora.

---

## Integrasi API Pixora

Aplikasi ini membaca konfigurasi API terpusat yang sama seperti **Pixora** (`.env` dengan `NESAMATE_API_BASE` + `NESAMATE_POS_KEY`, `gdrive_config.json`, dan `token.json`):
- **Google Drive API & GAS Webhook**: Otomatis mengambil `GAS_WEBHOOK_URL` dari bootstrap Pixora atau menggunakan OAuth `token.json` + `folder_id` dari `gdrive_config.json`.
- **Pixora AI Image-to-Image**: Mendukung `BIFROST_API_URL` (Qwen 2.1 / Bonsai 4B) maupun `IMAGE_API_URL` (Google Colab) dengan fallback otomatis ke Filter Natal Instan jika server AI sedang offline.
- **Panel Admin (PIN default: `1225`)**: Klik ikon gerigi di pojok kanan atas untuk memeriksa status dan mengubah konfigurasi Google Drive atau URL AI secara langsung.

---

## Cara Menjalankan

```powershell
pip install -r requirements.txt
python photobooth.py
```

Buka `http://127.0.0.1:5000` di browser.
