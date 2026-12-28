"""Recent materials use transaction kid, never product name.
Run: python3 tests/recent-materials.spec.py
Real POS UI and report builder; external writes are isolated local fixtures.
"""
import asyncio, mimetypes, os
from pathlib import Path
from urllib.parse import urlparse, unquote
from playwright.async_api import async_playwright
ROOT=Path(os.environ.get('POS_TEST_ROOT', str(Path(__file__).resolve().parents[1])))
SHOTS=Path('/tmp/browser/recent-materials'); SHOTS.mkdir(parents=True,exist_ok=True)
async def main():
 async with async_playwright() as pw:
  browser=await pw.chromium.launch(headless=True)
  page=await browser.new_page(viewport={'width':886,'height':897})
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  async def assets(route):
   rel=unquote(urlparse(route.request.url).path).removeprefix('/pos-v8/')
   p=ROOT/rel
   if p.is_file():await route.fulfill(body=p.read_bytes(),content_type=mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
   else:await route.fulfill(status=404,body='Not found')
  await page.route('http://localhost:8080/pos-v8/**',assets)
  await page.route('https://**',lambda r:r.abort())
  await page.goto('http://localhost:8080/pos-v8/index.html',wait_until='load')
  await page.wait_for_function('typeof renderMaterialCatalog==="function" && typeof tambahBaris==="function"')
  await page.evaluate('''() => {
   isLoggedIn=true;currentRole='owner';KATALOG=[
    {id:101,nama:'PAKU BETON 1"',satuan:'KOTAK',harga:72000,modal:60000,stok:100,kategori:'PAKU'},
    {id:102,nama:'PAKU BETON 1"',satuan:'BH',harga:2000,modal:1000,stok:100,kategori:'PAKU'},
    {id:103,nama:'SEMEN',satuan:'ZAK',harga:72000,modal:60000,stok:0,kategori:'SEMEN'}];
   LAPORAN=[{tgl:'2026-12-15',plg:'1',id:1700000000001,kid:'102',nama:'PAKU BETON 1"',satuan:'BH',jml:3},
    {tgl:'2026-12-15',plg:'1',id:1700000000002,kid:103,nama:'SEMEN',satuan:'ZAK',jml:2}];
   document.querySelectorAll('.modal-overlay').forEach(e=>e.style.display='none');
   document.querySelectorAll('[id*=login]').forEach(e=>{if(e.id==='login-screen'||e.id==='login-overlay')e.style.display='none'});
   document.querySelectorAll('.content').forEach(e=>e.style.display='none');
   const tab=document.querySelector('#tab-input')||document.querySelector('#wadah-input').closest('.content');if(tab)tab.style.display='block';
   document.querySelector('#wadah-input').innerHTML='';resetMaterialCatalog();
  }''')
  async def ids():return await page.locator('#material-card-grid [data-pos-material-add]').evaluate_all('(els)=>els.map(e=>e.dataset.posMaterialAdd)')
  assert await ids()==['103','102'],await ids()
  assert '3 TERJUAL' in await page.locator('#material-card-grid [data-pos-material-add="102"]').inner_text()
  print('PASS only actual transaction IDs shown; latest first even out of stock; string/numeric IDs match')
  await page.screenshot(path=str(SHOTS/'recent-only.png'))
  search=page.locator('#material-search');await search.fill('PAKU BETON')
  await page.wait_for_function('Array.from(document.querySelectorAll("#material-card-grid [data-pos-material-add]")).map(e=>e.dataset.posMaterialAdd).sort().join()=== "101,102"')
  assert set(await ids())=={'101','102'}
  assert '0 TERJUAL' in await page.locator('#material-card-grid [data-pos-material-add="101"]').inner_text()
  assert '3 TERJUAL' in await page.locator('#material-card-grid [data-pos-material-add="102"]').inner_text()
  print('PASS same name, different units: separate sales totals; both remain searchable')
  await page.locator('#material-card-grid [data-pos-material-add="101"]').click()
  assert await page.locator('#wadah-input .input-row').get_attribute('data-kid')=='101'
  assert await page.locator('#wadah-input .i-satuan').input_value()=='KOTAK'
  await page.evaluate('''() => {
   window._siapkanPelangganTransaksi=async()=>null;window._initSupabase=()=>null;
   window.customConfirm=async()=>true;window.customAlert=async()=>{};
   window.dbPutMany=async()=>{};window.dbPutOne=async()=>{};window._triggerSyncSetelahSimpan=()=>{};
   window._pembayaranInfo={checkout_id:'test-recent-id-v8',metode:'TUNAI',kasir:'TEST',uang_terima:72000};
   window._posGetOfflineQueue=async()=>[];window.dbApplyBatch=async(writes)=>{window.savedWrites=JSON.parse(JSON.stringify(writes))};
  }''')
  await page.evaluate('simpanLaporanLengkap()')
  assert await page.evaluate('String(savedWrites.find(w=>w.store==="laporan").items[0].kid)')=='101'
  await page.get_by_role('button',name='TRANSAKSI BARU',exact=True).click()
  await page.evaluate('resetMaterialCatalog()')
  assert await ids()==['101','103','102'],await ids()
  assert '1 TERJUAL' in await page.locator('#material-card-grid [data-pos-material-add="101"]').inner_text()
  assert '3 TERJUAL' in await page.locator('#material-card-grid [data-pos-material-add="102"]').inner_text()
  print('PASS select KOTAK, save actual checkout, read back correct product ID and latest card')
  await page.screenshot(path=str(SHOTS/'saved-kotak.png'))
  await page.evaluate('''() => {searchQuery='';sortKolom='terakhir';sortAsc=true;invalidateKatalogCache()}''')
  assert await page.evaluate('getFilteredKatalog().map(k=>String(k.id))')==['101','103','102']
  print('PASS master catalog recent sort also uses product IDs')
  await page.evaluate('''() => {LAPORAN=[{id:1700000000003,nama:'PAKU BETON 1"',jml:50},{tgl:'2026-12-15',plg:'1',id:1700000000002,kid:102,nama:'PAKU BETON 1"',jml:3}];resetMaterialCatalog()}''')
  assert await ids()==['102']
  assert '3 TERJUAL' in await page.locator('#material-card-grid [data-pos-material-add="102"]').inner_text()
  print('PASS report with missing product ID does not select same-name products')
  await page.evaluate('''() => {LAPORAN=[];resetMaterialCatalog()}''')
  assert set(await ids())=={'101','102','103'}
  print('PASS empty history retains usable catalog')
  await page.set_viewport_size({'width':390,'height':844})
  await search.fill('PAKU BETON')
  await page.wait_for_function('Array.from(document.querySelectorAll("#material-card-grid [data-pos-material-add]")).map(e=>e.dataset.posMaterialAdd).sort().join()=== "101,102"')
  await page.screenshot(path=str(SHOTS/'mobile-search.png'))
  assert set(await ids())=={'101','102'}
  assert not errors,errors
  print('PASS mobile search; no page errors')
  await browser.close()
asyncio.run(main())
