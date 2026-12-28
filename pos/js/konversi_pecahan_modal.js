/* ⚡ KONVERSI HARGA PECAHAN — panel di form ➕ TAMBAH / EDIT PRODUK
   Isi modal dari nota supplier yang memakai satuan besar (lusin, pak, rim, dll).
   Modal & harga jual per pcs (dalam ribuan) terisi otomatis ke form. */
(function() {
  "use strict";

  const SATUAN_BESAR_PRESET = [
    { nama: "LUSIN", isi: 12 },
    { nama: "KODI", isi: 24 },
    { nama: "GROSS", isi: 144 },
    { nama: "RIM", isi: 500 },
    { nama: "PAK", isi: 0 },
    { nama: "BOX", isi: 0 },
    { nama: "KARTON", isi: 0 },
    { nama: "SET", isi: 0 },
    { nama: "RENTENG", isi: 0 },
    { nama: "LAINNYA", isi: 0 }
  ];

  const el = (id) => document.getElementById(id);
  const toNum = (v) => {
    const raw = String(v == null ? "" : v).trim().replace(/\s/g, "");
    const n = Number(raw.includes(",") ? raw.replace(/\./g, "").replace(",", ".") : raw);
    return Number.isFinite(n) ? n : 0;
  };
  const rupiah = (n) => "Rp " + Math.round(Number(n) || 0).toLocaleString("id-ID");

  function satuanKecilDariForm() {
    const s = el("k-satuan");
    return (s && s.value ? s.value : "pcs").trim().toUpperCase() || "PCS";
  }

  function hitungKonversi() {
    const idx = el("kp-satuan-besar") ? el("kp-satuan-besar").selectedIndex : -1;
    const preset = idx >= 0 ? SATUAN_BESAR_PRESET[idx] : null;
    const namaBesar = preset ? preset.nama : "";
    const isi = toNum(el("kp-isi") && el("kp-isi").value);
    const hargaBeli = toNum(el("kp-harga-beli") && el("kp-harga-beli").value);
    const hargaJual = toNum(el("kp-harga-jual") && el("kp-harga-jual").value);
    const qtyBesar = toNum(el("kp-qty-besar") && el("kp-qty-besar").value);
    return { namaBesar, isi, hargaBeli, hargaJual, qtyBesar, preset };
  }

  function tampilPesan(html, warna) {
    const box = el("kp-hasil");
    if (!box) return;
    box.innerHTML = html;
    box.style.display = html ? "block" : "none";
    box.style.background = warna === "merah" ? "#fef2f2" : warna === "hijau" ? "#f0fdf4" : "#fffbeb";
    box.style.borderColor = warna === "merah" ? "#fca5a5" : warna === "hijau" ? "#86efac" : "#fcd34d";
  }

  function previewKonversi() {
    const k = hitungKonversi();
    if (!k.hargaBeli && !k.hargaJual) {
      tampilPesan("", "");
      return;
    }
    if (!k.namaBesar) {
      tampilPesan("⚠️ Pilih satuan besar dulu.", "merah");
      return;
    }
    if (!k.isi || k.isi <= 0) {
      tampilPesan("⚠️ Isi «ISI PER " + k.namaBesar + "» dengan jumlah " + satuanKecilDariForm() + " per " + k.namaBesar + ".", "merah");
      return;
    }
    if (!k.hargaBeli && !k.hargaJual) {
      tampilPesan("⚠️ Isi minimal salah satu: harga beli atau harga jual per " + k.namaBesar + ".", "merah");
      return;
    }
    const bagian = [];
    if (k.hargaBeli > 0) {
      const modalPcs = k.hargaBeli / k.isi;
      bagian.push("MODAL/" + satuanKecilDariForm() + " <b>" + rupiah(modalPcs) + "</b> → kolom MODAL terisi <b>" + (modalPcs / 1e3).toFixed(4).replace(/\.?0+$/, "") + " ribu</b>");
    }
    if (k.hargaJual > 0) {
      const jualPcs = k.hargaJual / k.isi;
      bagian.push("JUAL/" + satuanKecilDariForm() + " <b>" + rupiah(jualPcs) + "</b> → kolom HARGA JUAL terisi <b>" + (jualPcs / 1e3).toFixed(4).replace(/\.?0+$/, "") + " ribu</b>");
    }
    if (k.qtyBesar > 0) {
      bagian.push("STOK bertambah <b>" + Math.round(k.qtyBesar * k.isi) + " " + satuanKecilDariForm() + "</b> (" + k.qtyBesar + " " + k.namaBesar + ")");
    }
    tampilPesan("✅ 1 " + k.namaBesar + " = " + k.isi + " " + satuanKecilDariForm() + "<br>" + bagian.join("<br>"), "kuning");
  }

  window.konversiPecahanModal = function() {
    const k = hitungKonversi();
    if (!k.namaBesar) {
      tampilPesan("⚠️ Pilih satuan besar dulu (LUSIN, PAK, RIM, dll).", "merah");
      return;
    }
    if (!k.isi || k.isi <= 0) {
      tampilPesan("⚠️ Isi «ISI PER " + k.namaBesar + "» harus lebih dari 0.", "merah");
      return;
    }
    if (!k.hargaBeli && !k.hargaJual && !k.qtyBesar) {
      tampilPesan("⚠️ Isi harga nota dan/atau jumlah " + k.namaBesar + " yang dibeli.", "merah");
      return;
    }
    const isiModal = el("k-modal");
    const isiJual = el("k-harga");
    const isiStok = el("k-stok");
    const terisi = [];
    if (k.hargaBeli > 0 && isiModal) {
      isiModal.value = String(Math.round((k.hargaBeli / k.isi) * 1000) / 1e6);
      terisi.push("MODAL");
    }
    if (k.hargaJual > 0 && isiJual) {
      isiJual.value = String(Math.round((k.hargaJual / k.isi) * 1000) / 1e6);
      terisi.push("HARGA JUAL");
    }
    if (k.qtyBesar > 0 && isiStok) {
      const tambahan = k.qtyBesar * k.isi;
      const sekarang = Number(isiStok.value) || 0;
      isiStok.value = String(Math.round((sekarang + tambahan) * 1000) / 1000);
      terisi.push("STOK (+" + Math.round(tambahan) + " " + satuanKecilDariForm() + ")");
    }
    tampilPesan("✅ KONVERSI BERHASIL! Sudah diisi otomatis: <b>" + (terisi.join(", ") || "-") + "</b>.<br>Cek kolom harga di atas, lalu klik TAMBAH / UPDATE seperti biasa." + (terisi.length ? "" : "<br>⚠️ Tidak ada kolom yang diisi — periksa isianmu."), terisi.length ? "hijau" : "merah");
    if (typeof tambahLog === "function") {
      tambahLog("katalog", "KONVERSI PECAHAN", "⚡ 1 " + k.namaBesar + " = " + k.isi + " " + satuanKecilDariForm() + " → " + terisi.join(", "), "katalog");
    }
  };

  window.resetKonversiPecahan = function() {
    ["kp-harga-beli", "kp-harga-jual", "kp-qty-besar"].forEach((id) => {
      const i = el(id);
      if (i) i.value = "";
    });
    tampilPesan("", "");
  };

  function isiOtomatisIsiPreset() {
    const sel = el("kp-satuan-besar");
    const isiInput = el("kp-isi");
    if (!sel || !isiInput) return;
    const preset = SATUAN_BESAR_PRESET[sel.selectedIndex];
    if (preset && preset.isi > 0) isiInput.value = String(preset.isi);
  }

  function pasangEvent() {
    const sel = el("kp-satuan-besar");
    if (!sel) return;
    if (!sel.options.length) {
      sel.innerHTML = SATUAN_BESAR_PRESET.map((s) => '<option value="' + s.nama + '">' + s.nama + (s.isi ? " (" + s.isi + ")" : "") + "</option>").join("");
    }
    sel.addEventListener("change", () => {
      isiOtomatisIsiPreset();
      previewKonversi();
    });
    ["kp-isi", "kp-harga-beli", "kp-harga-jual", "kp-qty-besar"].forEach((id) => {
      const i = el(id);
      if (i) {
        i.addEventListener("input", previewKonversi);
        i.addEventListener("change", previewKonversi);
      }
    });
    const satuanKecil = el("k-satuan");
    if (satuanKecil) satuanKecil.addEventListener("input", previewKonversi);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", pasangEvent);
  } else {
    pasangEvent();
  }
})();
