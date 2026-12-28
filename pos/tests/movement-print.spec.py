"""Check movement printing against sample records without a physical printer."""
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path(__file__).resolve().parents[1]
SHOTS=Path('/tmp/browser/movement-print')
SHOTS.mkdir(parents=True,exist_ok=True)
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True)
  context=await browser.new_context()
  await context.add_init_script('window.print=function(){window.printCalls=(window.printCalls||0)+1}')
  page=await context.new_page()
  await page.route('http://localhost:8080/movement-test',lambda r:r.fulfill(body='<!doctype html><html><body></body></html>',content_type='text/html'))
  await page.goto('http://localhost:8080/movement-test')
  await page.evaluate(r'''() => {
   window.getThermalSettings=()=>({nama_toko:'SINAR LOGAM',tagline:'Jual alat & bahan bangunan',alamat1:'Jl. Garuda (Depan Islamic Center) Baturaja',alamat2:'Telp. (0735) 7051050'});
   window.ACTIVITY_LOG=['masuk','keluar'].map((mode,index)=>({id:index+1,['barang_'+mode]:{nomor:(index?'BK':'BM')+'-20261212-001',tanggal:'2026-12-12',dibuat:'2026-12-12T00:45:00Z',penerima:'ARIZKI',pengambil:'EXGO',asal:'SINAR LOGAM — GUDANG UTAMA',tujuan:'SINAR LOGAM — CABANG BATURAJA',catatan:'Barang diperiksa sebelum diserahkan.\nSimpan di tempat kering.',items:[{nama:'SEMEN BATURAJA 50 KG',satuan:'ZAK',jumlah:25},{nama:'BESI BETON ULIR 10 MM',satuan:'BATANG',jumlah:12},{nama:'PAKU 2 INCI',satuan:'KG',jumlah:5}]}}));
  }''')
  before=await page.evaluate('JSON.stringify(ACTIVITY_LOG)')
  for mode in ['masuk','keluar']:
   await page.add_script_tag(content=(ROOT/'js'/f'barang_{mode}.js').read_text())
   async with page.expect_popup() as event:
    await page.evaluate(f'cetakBarang{mode.title()}({1 if mode=="masuk" else 2})')
   popup=await event.value
   await popup.wait_for_function('window.printCalls===1')
   assert await popup.locator('tbody tr').count()==3
   assert await popup.locator('tbody tr td:last-child').all_text_contents()==['25','12','5']
   assert await page.evaluate('JSON.stringify(ACTIVITY_LOG)')==before
   await popup.emulate_media(media='print')
   await popup.screenshot(path=str(SHOTS/f'{mode}.png'))
   await popup.close()
   print('PASS:',mode,'quantities preserved, record unchanged, printed once')
  await page.evaluate("ACTIVITY_LOG[1].barang_keluar.items[0].nama='NAMA BARANG SANGAT PANJANG '.repeat(12);ACTIVITY_LOG[1].barang_keluar.catatan='Catatan panjang '.repeat(35)")
  async with page.expect_popup() as event:
   await page.evaluate('cetakBarangKeluar(2)')
  popup=await event.value
  await popup.wait_for_function('window.printCalls===1')
  await popup.emulate_media(media='print')
  await popup.screenshot(path=str(SHOTS/'long.png'))
  print('Long-text horizontal overflow:',await popup.evaluate('document.documentElement.scrollWidth>window.innerWidth'))
  await browser.close()
asyncio.run(main())
