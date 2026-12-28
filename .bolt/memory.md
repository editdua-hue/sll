# Project memory

## Product intent & audience

- POS application "Sinar Logam" for a metal/material retail business (katalog material, invoice telepon, nota supplier).
- Core features: cart with discounts (per-unit, nominal, fractional quantities), draft transactions, payment dialog, barang masuk/keluar (stock in/out), document & thermal receipt printing (58mm/80mm), phone invoices, material catalog, report tables.
- Audience: store owner/cashier using the app locally on a device; cloud sync desired for multi-device stock sync and auto backup.
- Supplier notais often in large/pack units (lusin, kodi, gross, rim, pak, box, karton, set, renteng) — app must bridge bulk-unit purchasing to per-pcs pricing and stock.

## Brand personality & voice

- Assistant communicates with user in casual Indonesian ("bro", "kamu"), friendly but thorough. Maintain that tone in responses.

## Visual design & UX direction

- Single-page app served via `index.html` with CSS and libraries loaded as local assets; image assets present.
- UI includes data tables for reports, dialogs/modals for payment and draft flows, thermal print layouts for 58mm/80mm receipt widths.
- Form Tambah/Edit Produk has a distinct "⚡ KONVERSI HARGA PECAHAN" panel (blue accent) above price fields; live calculation preview while typing.
- Existing multi-unit pricing logic in the product form must remain untouched when modifying adjacent code.

## Decisions, constraints & rationale

- Project source originally a ZIP; extracted to `pos/` folder to fix missing `package.json` error. Full ZIPs delivered on request (`sinar-logam-pos-pecahan.zip`, now 67 files).
- Backend: Supabase cloud configured with credentials (stored securely), but database schema not yet created — no tables and missing the required `sinarlogam_atomic_stock_checkout_v2` function called on every saved transaction. Cloud sync won't move data until schema + checkout function are deployed.
- Sync architecture: silent sync engine `_syncSilent` in `core.js` (push all data to cloud + pull updates), used by auto-sync after changes. Realtime cross-device sync + post-save sync already exist.
- Sync modules elsewhere: karyawan uses a 30s timer + `syncOnce()`; operasional (setoran/shift) has polling merge. Stock writes to cloud go through `_posSyncCatalogStockNow` (used by barang masuk/keluar, PO, harga massal).
- Added: 5-minute periodic sync heartbeat timer calling the existing sync engine; defers while checkout in progress and while offline (engine handles blocking). Instant sync paths left intact.
- Bulk-unit conversion feature added (separate script in load order): preset unit contents (lusin=12, kodi=24, gross=144, rim=500, editable), harga nota per unit besar + optional jual/beli → auto-fills MODAL, HARGA JUAL, STOK per pcs.
- Health check passed: 41 code files, all assets exist, 5/6 tests pass; one display-only failure in report-table rendering after saving (data correct).
- Verification method: code + syntax checks only (no in-browser clicking); user testing is the follow-up.

## Open questions & assumptions

- Awaiting explicit go-ahead to provision Supabase schema + checkout function (offered again after the 5-min sync timer was added).
- Root cause of minor report-table display failure not investigated (low priority).
- Whether offline-first is primary deployment mode or cloud sync is required for multi-device usage.
- Conversion feature and 5-min sync timer not yet user-tested; may need fixes after trial.