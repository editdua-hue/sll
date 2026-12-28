"""Browser regression of real POS cart, per-unit discounts and saved report values.
Network/cloud and persistence adapters use deterministic local fixtures; no real store is written.
Run: python3 tests/cart-discount.spec.py
"""
import asyncio, mimetypes
from pathlib import Path
from urllib.parse import urlparse, unquote
from playwright.async_api import async_playwright
ROOT=Path(__file__).resolve().parents[1]
SHOTS=Path('/tmp/browser/cart-discount'); SHOTS.mkdir(parents=True,exist_ok=True)
async def main():
 async with async_playwright() as pw:
  browser=await pw.chromium.launch(headless=True)
  page=await browser.new_page(viewport={'width':886,'height':897})
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  async def assets(route):
   rel=unquote(urlparse(route.request.url).path).removeprefix('/pos-v7/')
   p=ROOT/rel
   if p.is_file(): await route.fulfill(body=p.read_bytes(),content_type=mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
   else: await route.fulfill(status=404,body='Not found')
  await page.route('http://localhost:8080/pos-v7/**',assets)
  await page.route('https://**',lambda r:r.abort())
  await page.goto('http://localhost:8080/pos-v7/index.html',wait_until='load')
  await page.wait_for_function('typeof tambahBaris==="function" && typeof hitungDiskonBaris==="function"')
  await page.evaluate('''() => {
   isLoggedIn=true;currentRole='owner';KATALOG=[{id:1,nama:'SEMEN BATURAJA',satuan:'ZAK',harga:72000,modal:60000,stok:100,batas_tawar_aktif:false}];LAPORAN=[];
   document.querySelectorAll('.modal-overlay').forEach(e=>e.style.display='none');
   document.querySelectorAll('[id*=login]').forEach(e=>{if(e.id==='login-screen'||e.id==='login-overlay')e.style.display='none'});
   document.querySelectorAll('.content').forEach(e=>e.style.display='none');
   const tab=document.querySelector('#tab-input')||document.querySelector('#wadah-input').closest('.content');if(tab)tab.style.display='block';
   document.querySelector('#wadah-input').innerHTML='';
   tambahBaris({kid:1,nama:'SEMEN BATURAJA',satuan:'ZAK',jml:1,harga_input:72,modal_input:60,plg:'1'});
  }''')
  # Actual cart editor, not a demo calculator.
  await page.locator('.cart-menu-btn').click()
  discount=page.get_by_role('spinbutton',name='Diskon per satuan dalam ribuan rupiah')
  await discount.fill('2')
  assert await page.evaluate('hitungTotalDraft().total')==70000
  assert await page.evaluate('hitungDiskonBaris(document.querySelector("#wadah-input .input-row")).netPrice')==70000
  print('PASS Rp72000/zak - Rp2000/zak = Rp70000/zak')
  for _ in range(4): await page.get_by_role('button',name='Tambah jumlah',exact=True).click()
  assert await page.evaluate('hitungTotalDraft().total')==140000
  assert await page.evaluate('hitungDiskonBaris(document.querySelector("#wadah-input .input-row")).totalDiscount')==4000
  assert await discount.input_value()=='2'
  assert '140.000' in await page.locator('.reference-cart-price').inner_text()
  print('PASS 2 zak: diskon Rp4000, total Rp140000')
  for _ in range(4): await page.get_by_role('button',name='Tambah jumlah',exact=True).click()
  assert await page.evaluate('hitungTotalDraft().total')==210000
  assert await page.evaluate('hitungDiskonBaris(document.querySelector("#wadah-input .input-row")).totalDiscount')==6000
  assert '6.000' in await page.locator('#checkout-discount').inner_text()
  assert '216.000' in await page.locator('#checkout-subtotal').inner_text()
  print('PASS 3 zak: subtotal Rp216000, diskon Rp6000, total Rp210000')
  await page.locator('.cart-menu-btn').click()
  assert 'NOMINAL:' not in await page.locator('.cart-chips').inner_text()
  await page.screenshot(path=str(SHOTS/'cart-three.png'))
  await page.locator('.cart-menu-btn').click()
  nominal=page.get_by_role('textbox',name='Nominal pembelian dalam rupiah')
  await nominal.fill('140000')
  assert await page.evaluate('hitungDiskonBaris(document.querySelector("#wadah-input .input-row")).qty')==2
  assert await page.evaluate('hitungTotalDraft().total')==140000
  print('PASS beli nominal Rp140000 menghasilkan 2 zak setelah diskon')
  # Decimal quantities, independent lines and capped invalid discount.
  await page.evaluate('''() => {const r=document.querySelector('#wadah-input .input-row');r.querySelector('.i-jml').value='2.5';updateTotalDraftBar()}''')
  assert await page.evaluate('hitungTotalDraft().total')==175000
  print('PASS jumlah pecahan 2.5 zak menghasilkan Rp175000')
  await discount.fill('100')
  assert await page.evaluate('hitungTotalDraft().total')==0
  await discount.fill('-2')
  assert await page.evaluate('hitungTotalDraft().total')==180000
  await discount.fill('2')
  await page.evaluate('''() => {document.querySelector('.i-jml').value='2';tambahBaris({nama:'PAKU',satuan:'KG',jml:3,harga_input:10,diskon_input:1,modal_input:5,plg:'1'});updateTotalDraftBar()}''')
  assert await page.evaluate('hitungTotalDraft().total')==167000
  print('PASS diskon terpisah: semen 2 zak Rp140000 + paku 3 kg Rp27000')
  # Reload saved draft through real form creation.
  await page.evaluate('''() => {simpanDraft();const rows=JSON.parse(localStorage.getItem(K_DFT)).rows;document.querySelector('#wadah-input').innerHTML='';rows.forEach(tambahBaris);updateTotalDraftBar()}''')
  assert await page.evaluate('hitungTotalDraft().total')==167000
  print('PASS draft mempertahankan diskon per satuan')
  # Real payment dialog lists the same net line totals.
  await page.evaluate('bukaModalBayarSimpan()')
  assert '140.000' in await page.locator('#bs-item-list').inner_text()
  assert '27.000' in await page.locator('#bs-item-list').inner_text()
  assert '167.000' in await page.locator('#bs-total-display').inner_text()
  await page.screenshot(path=str(SHOTS/'payment.png'))
  print('PASS dialog pembayaran Rp167000')
  # Save through actual report builder with external adapters stubbed.
  await page.evaluate('''() => {
   window._siapkanPelangganTransaksi=async()=>null;window._initSupabase=()=>null;
   window.customConfirm=async()=>true;window.customAlert=async()=>{};
   window.dbPutMany=async(store,rows)=>{window.savedStores=window.savedStores||{};window.savedStores[store]=JSON.parse(JSON.stringify(rows))};
   window.dbPutOne=async()=>{};window._triggerSyncSetelahSimpan=()=>{};
   window._pembayaranInfo={checkout_id:'test-discount-v7',metode:'TUNAI',kasir:'TEST',uang_terima:167000};
   window._posGetOfflineQueue=async()=>[];
   window.dbApplyBatch=async(writes)=>{window.savedWrites=JSON.parse(JSON.stringify(writes))};
  }''')
  await page.evaluate('simpanLaporanLengkap()')
  rows=await page.evaluate('LAPORAN.map(r=>({nama:r.nama,jml:r.jml,harga:r.harga,diskon:r.diskon,total:r.jml*r.harga-r.diskon}))')
  assert len(rows)==2 and rows[0]['diskon']==4000 and rows[0]['total']==140000
  assert rows[1]['diskon']==3000 and rows[1]['total']==27000
  assert await page.evaluate('savedWrites.find(w=>w.store==="laporan").items[0].diskon')==4000
  assert 'SEMEN BATURAJA' in await page.locator('#tabel-harian').inner_text()
  assert '140.000' in await page.locator('#tabel-harian').inner_text()
  print('PASS laporan tersimpan diskon total Rp4000/Rp3000 dan terbaca kembali di laporan')
  # Existing automatic wholesale pricing must now write unit, not line discount.
  await page.evaluate('''() => {KATALOG[0].harga_grosir=70;KATALOG[0].min_qty_grosir=2;
   document.querySelector('#wadah-input').innerHTML='';tambahBaris({kid:1,nama:'SEMEN BATURAJA',satuan:'ZAK',jml:3,harga_input:72});
   document.querySelector('#wadah-input .i-jml').dispatchEvent(new Event('input',{bubbles:true}));updateTotalDraftBar()}''')
  assert await page.locator('#wadah-input .in-diskon').input_value()=='2'
  assert await page.evaluate('hitungTotalDraft().total')==210000
  print('PASS harga grosir tetap Rp70000/zak, total 3 zak Rp210000')
  await page.set_viewport_size({'width':390,'height':844})
  await page.evaluate('document.querySelectorAll(".modal-overlay").forEach(e=>e.style.display="none")')
  await page.screenshot(path=str(SHOTS/'mobile.png'))
  print('Page errors:',errors);assert not errors
  await browser.close()
asyncio.run(main())
