KASIRKU WEB VERSI 4 - TUNAI, QRIS, E-WALLET, TRANSFER BANK
=========================================================
- Tunai: diskon 0%, pajak 0%. Masukkan uang diterima.
- Non-tunai: diskon manual 0–100% (maksimal 2 angka desimal), nilai awal 0%;
  pajak tetap 10% otomatis dihitung setelah diskon. Tarif contoh tugas kuliah,
  bukan aturan perpajakan resmi.
- QRIS: pilih QRIS (Simulasi), centang konfirmasi, lalu proses.
- E-Wallet: pilih DANA, GoPay, OVO, ShopeePay, atau LinkAja, konfirmasi, proses.
- Transfer bank: pilih BCA, BRI, BNI, Mandiri, BTN, atau Bank lain,
  konfirmasi, proses. Tidak terhubung rekening asli.
- Struk memuat subtotal, diskon, pajak, metode bayar, total dan kembalian.
- Kas Masuk & Keluar: catat modal atau pemasukan lainnya dan pengeluaran.
  Penjualan tunai menambah kas tunai secara otomatis. Penjualan non-tunai
  simulasi tercatat terpisah. Total 0 tidak menimbulkan arus kas.
- Riwayat kas disimpan dalam SQLite per sesi browser; tidak sinkron
  antarperangkat. Jangan hapus cookie bila ingin mempertahankan akses.
- Semua pembayaran non-tunai adalah simulasi, tidak melibatkan uang asli.
  Versi tugas kuliah, bukan aplikasi produksi. Jangan masukkan data pribadi.

Pemasangan di PythonAnywhere:
1. Upload ZIP ke /home/kasirkuberkah melalui Files.
2. Buka Bash Console yang sudah ada, cek nama ZIP dengan ls ~/*.zip.
3. Jalankan:
   cd /home/kasirkuberkah/kasirku-berkah-main
   cp -a Kasirku_Web "Kasirku_Web_backup_$(date +%Y%m%d_%H%M%S)"
   cd Kasirku_Web
   unzip -o "/home/kasirkuberkah/KasirKu_Web_Versi4.zip"
4. Menu Web > Reload. Buka situs di tab incognito.
   Pastikan tulisan Versi 4 dan menu Kas Masuk & Keluar tampil.
   Tidak perlu mengubah WSGI atau memasang library tambahan.
SQLite dan instance dibuat otomatis; jangan hapus instance jika ingin riwayat
kas tetap ada, dan jangan unggah instance ke repositori publik.
