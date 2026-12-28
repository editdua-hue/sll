"""Check single/all customer invoice print flows using the delivery-note phone source."""
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.route('http://localhost:8080/invoice-test', lambda route: route.fulfill(body='<!doctype html><html><body></body></html>', content_type='text/html'))
        await page.goto('http://localhost:8080/invoice-test', wait_until='domcontentloaded')
        await page.set_content('<input id="tgl-pilih" value="2026-12-11"><div id="modal-invoice-plg"></div>')
        await page.add_script_tag(content=(ROOT / 'js/surat_jalan.js').read_text())
        await page.evaluate('''() => {
          window._namaItemDenganVarian=i=>i.nama;
          window.PELANGGAN_LIST=[
            {id:1,plg_kode:'5',nama:'BUDI',alamat:'JL GARUDA',telepon:'081234567890'},
            {id:2,plg_kode:'6',nama:'ANI',alamat:'JL MERDEKA',telepon:'089876543210'},
            {id:3,plg_kode:'7',nama:'TONO',alamat:'JL PASAR',telepon:''}];
          window.LAPORAN=[1,2,3].map((id)=>({id,pelanggan_id:id,plg:String(id+4),
            tgl:'2026-12-11',nama:'SEMEN',jml:1,harga:72000,satuan:'ZAK',diskon:2000}));
        }''')
        async with page.expect_popup() as event:
            await page.evaluate("cetakInvoiceSatuPLG('5','2026-12-11')")
        popup=await event.value
        await popup.wait_for_load_state()
        assert await popup.locator('.inv-mid').get_by_text('081234567890',exact=True).count()==1
        assert await popup.locator('.inv-mid').get_by_text('Telepon',exact=True).count()==1
        await popup.screenshot(path='/tmp/invoice-phone.png')
        await popup.close()
        async with page.expect_popup() as event:
            await page.evaluate('cetakInvoiceSemuaPLG()')
        popup=await event.value
        await popup.wait_for_load_state()
        assert await popup.locator('.inv-wrap').count()==3
        for name, phone in [('BUDI','081234567890'),('ANI','089876543210')]:
            invoice=popup.locator('.inv-wrap').filter(has=popup.get_by_text(name,exact=True))
            assert await invoice.locator('.inv-mid').get_by_text(phone,exact=True).count()==1
        empty=popup.locator('.inv-wrap').filter(has=popup.get_by_text('TONO',exact=True))
        assert await empty.get_by_text('Telepon',exact=True).count()==0
        assert await page.evaluate('''() => {
          PELANGGAN_LIST[0].telepon='0812 <123> & 456';
          var el=document.createElement('div');
          el.innerHTML=_buildInvoiceHtml('5','2026-12-11',[LAPORAN[0]],false);
          return Array.from(el.querySelectorAll('.inv-mid .val')).some(e=>e.textContent==='0812 <123> & 456');
        }''')
        print('PASS: single invoice, all invoices, correct phone per customer, empty phone omitted, safe escaping')
        await browser.close()
asyncio.run(main())
