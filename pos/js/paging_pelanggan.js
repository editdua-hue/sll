(function () {
  "use strict";
  var PAGE_SIZE = 10;

  function pageBounds(total, page) {
    var pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    page = Math.min(pages, Math.max(1, Number(page) || 1));
    return { page: page, pages: pages, start: (page - 1) * PAGE_SIZE, end: Math.min(total, page * PAGE_SIZE) };
  }
  window.posPageBounds = pageBounds;

  function installPaging(id, selector, label) {
    var container = document.getElementById(id);
    if (!container) return;
    var page = 1, signature = "", controls = document.createElement("nav"), rowDisplays = new WeakMap();
    controls.className = "pos-list-paging";
    controls.setAttribute("aria-label", "Halaman " + label);
    var prev = document.createElement("button"), next = document.createElement("button"), status = document.createElement("span");
    prev.type = next.type = "button";
    prev.className = next.className = "btn-sm";
    prev.textContent = "‹";
    next.textContent = "›";
    prev.setAttribute("aria-label", "Halaman sebelumnya " + label);
    next.setAttribute("aria-label", "Halaman berikutnya " + label);
    prev.title = "Halaman sebelumnya";
    next.title = "Halaman berikutnya";
    status.setAttribute("aria-live", "polite");
    controls.append(prev, status, next);
    var chartArea = id === "pen-chart-legend" ? document.getElementById("pen-chart-area") : null;
    if (chartArea) chartArea.appendChild(controls);
    else container.after(controls);
    function update() {
      var rows = Array.from(container.querySelectorAll(selector));
      var newSignature = rows.map(function (row) {
        var input = row.querySelector(".rab-target");
        return input ? input.dataset.id : row.textContent;
      }).join("|");
      if (signature !== newSignature) { page = 1; signature = newSignature; }
      var bounds = pageBounds(rows.length, page);
      page = bounds.page;
      rows.forEach(function (row, index) {
        // Keep all RAB inputs in the document: totals and saved plans include every page.
        if (!rowDisplays.has(row)) rowDisplays.set(row, row.style.display);
        row.style.display = index >= bounds.start && index < bounds.end ? rowDisplays.get(row) : "none";
      });
      controls.hidden = rows.length === 0;
      prev.disabled = page === 1;
      next.disabled = page === bounds.pages;
      status.textContent = (rows.length ? bounds.start + 1 : 0) + "–" + bounds.end + " dari " + rows.length + " · Halaman " + page + "/" + bounds.pages;
    }
    prev.addEventListener("click", function () { page--; update(); });
    next.addEventListener("click", function () { page++; update(); });
    new MutationObserver(update).observe(container, { childList: true, subtree: true });
    update();
  }

  function installCustomerDetails() {
    var nameField = document.getElementById("keranjang-nama-pelanggan");
    if (!nameField || typeof window._setPelangganKeranjangUI !== "function") return;
    var panel = document.createElement("div");
    panel.className = "cart-customer-details";
    panel.hidden = true;
    panel.innerHTML = '<label for="keranjang-alamat-pelanggan">ALAMAT<input id="keranjang-alamat-pelanggan" type="text" autocomplete="street-address"></label><label for="keranjang-hp-pelanggan">NOMOR HP<input id="keranjang-hp-pelanggan" type="tel" inputmode="tel" autocomplete="tel"></label><span id="keranjang-kontak-status" class="cart-customer-info" role="status"></span>';
    document.getElementById("keranjang-pelanggan-info").after(panel);
    var address = panel.querySelector("#keranjang-alamat-pelanggan"), phone = panel.querySelector("#keranjang-hp-pelanggan"), status = panel.querySelector("#keranjang-kontak-status");
    var activeName = "", queue = Promise.resolve();
    var restored = {};
    try { restored = JSON.parse(localStorage.getItem(K_DFT) || "{}"); } catch (error) { restored = {}; }
    function normalize(value) { return String(value || "").trim().replace(/\s+/g, " ").toUpperCase(); }
    var originalUI = window._setPelangganKeranjangUI;
    window._setPelangganKeranjangUI = function (customer, rawValue) {
      originalUI.apply(this, arguments);
      var name = normalize(customer ? customer.nama : rawValue);
      panel.hidden = !name;
      if (name !== activeName || !name) {
        activeName = name;
        address.value = customer ? customer.alamat || "" : normalize(restored.customer) === name ? restored.customerAddress || "" : "";
        phone.value = customer ? customer.telepon || "" : normalize(restored.customer) === name ? restored.customerPhone || "" : "";
        status.textContent = "";
      }
      var headerAddress = document.getElementById("alamat-pelanggan");
      if (headerAddress) headerAddress.value = address.value;
    };
    var originalDraft = window.simpanDraft;
    window.simpanDraft = function () {
      var result = originalDraft.apply(this, arguments);
      try {
        var draft = JSON.parse(localStorage.getItem(K_DFT) || "{}");
        if (!Array.isArray(draft)) {
          draft.customerAddress = address.value;
          draft.customerPhone = phone.value;
          localStorage.setItem(K_DFT, JSON.stringify(draft));
        }
      } catch (error) { /* Existing draft saving handles storage errors. */ }
      return result;
    };
    function saveDetails() {
      var name = normalize(nameField.value);
      if (!name) return queue;
      var contact = { nama: name, alamat: address.value.trim(), telepon: phone.value.trim() };
      status.textContent = "Menyimpan ke CRM…";
      queue = queue.catch(function () {}).then(async function () {
        var customer = _pelangganDariNilai(contact.nama);
        var duplicateNames = PELANGGAN_LIST.filter(function (item) { return normalize(item.nama) === contact.nama; });
        if (!customer && duplicateNames.length) throw new Error("Nama CRM ganda; pilih kode pelanggan yang benar.");
        var isNew = !customer;
        var saved = Object.assign({}, customer || { id: Date.now() + Math.random(), plg_kode: _nextCustomerCode(), keterangan: "Otomatis dibuat dari keranjang transaksi" }, contact);
        // Persist first, then update the shared CRM list; failed writes must not create phantom customers.
        await dbPutOne("pelanggan", saved);
        if (isNew) PELANGGAN_LIST.push(saved);
        else Object.assign(customer, saved);
        if (typeof invalidateCRMCache === "function") invalidateCRMCache();
        renderPilihanPelangganCRM();
        if (normalize(nameField.value) === contact.nama) {
          window._setPelangganKeranjangUI(saved, contact.nama);
          status.textContent = "Tersimpan di CRM";
        }
        return saved;
      }).catch(function (error) {
        if (normalize(nameField.value) === contact.nama) status.textContent = "Belum tersimpan: " + (error.message || "coba kembali");
        throw error;
      });
      return queue;
    }
    [address, phone].forEach(function (input) {
      input.addEventListener("input", function () {
        var headerAddress = document.getElementById("alamat-pelanggan");
        if (headerAddress) headerAddress.value = address.value;
        status.textContent = "";
        window.simpanDraft();
      });
      input.addEventListener("change", function () { saveDetails().catch(function () {}); });
    });
    var originalPrepare = window._siapkanPelangganTransaksi;
    window._siapkanPelangganTransaksi = async function (preferredId, preferredName) {
      await queue;
      var selected = preferredId != null && preferredId !== "" ? _phFindCustomerById(preferredId) : null;
      var requestedName = selected ? normalize(selected.nama) : normalize(preferredName || nameField.value);
      if (activeName && requestedName === activeName) await saveDetails();
      return originalPrepare.apply(this, arguments);
    };
    window._setPelangganKeranjangUI(_pelangganDariNilai(nameField.value), nameField.value);
  }

  function init() {
    installPaging("pen-rab-body", "tbody > tr", "RAB stok menipis");
    installPaging("pen-chart-legend", ":scope > div", "distribusi kategori pengeluaran");
    installCustomerDetails();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();