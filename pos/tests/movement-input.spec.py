"""Regression tests for real movement forms; cloud writes use a deterministic fixture."""
import asyncio
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
ROOT=Path(__file__).resolve().parents[1]
SHOTS=Path('/tmp/browser/movement-input'); SHOTS.mkdir(parents=True,exist_ok=True)
async def main():
 async with async_playwright() as pw:
  browser=await pw.chromium.launch(headless=True)
  for mode,prefix,person in [('masuk','bm','penerima'),('keluar','bk','pengambil')]:
   context=await browser.new_context()
   page=await context.new_page()
   soup=BeautifulSoup((ROOT/'index.html').read_text(),'html.parser')
   tab=soup.find(id='tab-barang-'+mode)
   html='<!doctype html><html><head><style>'+ (ROOT/'style.min.css').read_text()+'</style></head><body>'+str(tab)+'<style>.content{display:block!important}</style></body></html>'
   await page.route('http://localhost:8080/movement-input-test',lambda r:r.fulfill(body=html,content_type='text/html'))
   await page.goto('http://localhost:8080/movement-input-test')
   await page.evaluate('''() => {
    window.KATALOG=[{id:1,nama:'Semen Baturaja 50 Kg',satuan:'ZAK',stok:50},{id:2,nama:'Besi Beton 10 MM',satuan:'BTG',stok:40},{id:3,nama:'Besi Beton 10 MM',satuan:'KG',stok:60},{id:4,nama:'Besi Lama',stok:10,_deleted:true},{id:5,nama:'Paku <B> 2 Inci',stok:20}];
    window.ACTIVITY_LOG=[];window.getNamaToko=()=> 'toko pusat';window.getTanggalLokal=()=> '2026-12-12';window.customConfirm=async()=>true;window.customAlert=async(message)=>{window.lastAlert=message};window._initSupabase=()=>true;window._posSyncCatalogStockNow=async product=>product;window.dbPutOne=async(table,entry)=>{window.lastStored=JSON.parse(JSON.stringify(entry))};window.tambahLog=()=>{};
   }''')
   await page.add_script_tag(content=(ROOT/'js'/f'barang_{mode}.js').read_text())
   await page.evaluate(f'renderBarang{mode.title()}()')
   input=page.locator('#'+prefix+'-lines .barang-keluar-product-input').first
   # Partial words in any order and lowercase produce matching live suggestions.
   await input.fill('10 besi')
   assert await input.input_value()=='10 BESI'
   options=page.get_by_role('option')
   assert await options.count()==2
   assert all('BESI BETON 10 MM' in s for s in await options.all_text_contents())
   await options.nth(1).click()
   assert await input.get_attribute('data-product-id')=='3'
   assert await input.input_value()=='BESI BETON 10 MM'
   print('PASS',mode,'partial-name suggestions and duplicate IDs selected correctly')
   # Editing clears the previous ID; a new keyboard choice replaces it.
   await input.fill('semen')
   assert await input.get_attribute('data-product-id') is None
   await input.press('ArrowDown'); await input.press('Enter')
   assert await input.get_attribute('data-product-id')=='1'
   print('PASS',mode,'keyboard selection does not reuse the previous item')
   await input.fill('besi lama')
   assert await page.get_by_role('option').count()==0
   await input.fill('paku')
   assert await page.get_by_role('option').count()==1
   assert await page.get_by_role('option').locator('b').count()==0
   await input.press('Escape')
   assert await input.get_attribute('aria-expanded')=='false'
   print('PASS',mode,'deleted items excluded and product names remain safe text')
   await input.fill('semen'); await input.press('Enter')
   await page.locator('#'+prefix+'-'+person).fill('andi saputra')
   await page.locator('#'+prefix+'-asal').fill('gudang pusat')
   await page.locator('#'+prefix+'-tujuan').fill('cabang timur')
   await page.locator('#'+prefix+'-catatan').fill('periksa barang\nsebelum dikirim')
   for field,expected in [(person,'ANDI SAPUTRA'),('asal','GUDANG PUSAT'),('tujuan','CABANG TIMUR'),('catatan','PERIKSA BARANG\nSEBELUM DIKIRIM')]:
    assert await page.locator('#'+prefix+'-'+field).input_value()==expected
   print('PASS',mode,'all report text inputs automatically uppercase')
   await page.locator('#'+prefix+'-lines .barang-keluar-quantity-input').fill('2')
   await page.locator('#'+prefix+'-save-button').click()
   await page.wait_for_function('ACTIVITY_LOG.length===1 && ACTIVITY_LOG[0]["barang_'+mode+'"].status==="SELESAI"')
   record=await page.evaluate('ACTIVITY_LOG[0]["barang_'+mode+'"]')
   assert record[person]=='ANDI SAPUTRA' and record['asal']=='GUDANG PUSAT' and record['tujuan']=='CABANG TIMUR'
   assert record['catatan']=='PERIKSA BARANG\nSEBELUM DIKIRIM'
   assert record['items'][0]['id']==1 and record['items'][0]['nama']=='SEMEN BATURAJA 50 KG' and record['items'][0]['jumlah']==2
   assert await page.locator('#'+prefix+'-riwayat').get_by_text('ANDI SAPUTRA',exact=False).count()==1
   assert await page.evaluate('KATALOG[0].stok')==(52 if mode=='masuk' else 48)
   print('PASS',mode,'saved record and history uppercase, correct product and quantity')
   await page.screenshot(path=str(SHOTS/(mode+'-saved.png')))
   # Check an extra dynamic row and mobile list bounds.
   await page.set_viewport_size({'width':390,'height':844})
   await page.evaluate(f'tambahBarisBarang{mode.title()}()')
   extra=page.locator('#'+prefix+'-lines .barang-keluar-product-input').last
   await extra.fill('besi')
   await page.screenshot(path=str(SHOTS/(mode+'-mobile.png')))
   bounds=await page.locator('.movement-product-suggestions:not([hidden])').bounding_box()
   assert bounds and bounds['x']>=0 and bounds['x']+bounds['width']<=390
   await page.locator('#'+prefix+'-lines .barang-keluar-remove').last.click()
   assert await page.locator('.movement-product-suggestions:not([hidden])').count()==0
   print('PASS',mode,'dynamic rows and mobile suggestions')
   await context.close()
  await browser.close()
asyncio.run(main())
