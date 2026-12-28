"""Regression test: native browser receipt flow; no physical printer required."""
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'js/modules.js').read_text()
JS = SOURCE[SOURCE.index('var _DEFAULT_THERMAL_SETTINGS='):SOURCE.index('function _fmtTgl(')]
JS += SOURCE[SOURCE.index('function _buildThermalBlockKustom('):SOURCE.index('function eksekusiCetakThermal(')]
JS += SOURCE[SOURCE.index('// THERMAL_PRINT_SAFE_START'):]
JS += '''
var _thermalNamaPelanggan='', _thermalAlamat='', _thermalOfflinePending=false;
function _esc(s) { return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
function _namaItemDenganVarian(i) { return i.nama; }
'''

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        await context.add_init_script('''
          window.focus = function() {};
          window.print = function() {
            window.printCalls = (window.printCalls || 0) + 1;
            window.printReady = Array.from(document.querySelectorAll('.store-name img'))
              .every(function(i) { return i.complete && i.naturalWidth > 0; });
          };
        ''')
        page = await context.new_page()
        await page.set_content('<!doctype html><html><body>POS receipt test</body></html>')
        await page.add_script_tag(content=JS)
        cases = [('80', 'SINAR LOGAM', 1), ('58', 'SINAR LOGAM', 1),
                 ('80', 'SINAR LOGAM TOKO BANGUNAN NAMA PANJANG SEKALI', 3)]
        for width, name, count in cases:
            async with page.expect_popup() as event:
                await page.evaluate('''({width,name,count}) => {
                  var s=Object.assign({},_DEFAULT_THERMAL_SETTINGS,{paper_width:width,nama_toko:name});
                  var html='';
                  for(var i=0;i<count;i++) html+=_buildThermalBlockKustom(String(i+5),
                    [{nama:'SEMEN BATURAJA',jml:1,satuan:'ZAK',harga:72000,diskon:2000}],
                    '2026-12-04','08:20',count>1,s,13389+i,
                    {metode:'TUNAI',tunai:100000});
                  _openThermalWin('STRUK PLG',html,s);
                }''', {'width': width, 'name': name, 'count': count})
            popup = await event.value
            await popup.wait_for_function('window.printCalls === 1')
            assert await popup.evaluate('window.printReady'), 'Print ran before heading image loaded'
            assert await popup.locator('.store-name img').count() == count
            assert await popup.locator('.store-name').all_text_contents() == [''] * count
            assert await popup.get_by_text('SEMEN BATURAJA', exact=True).count() == count
            assert await popup.get_by_text('Rp 70.000', exact=True).count() == count
            assert await popup.get_by_text('Rp 30.000', exact=True).count() == count
            assert await popup.locator('.store-name img').evaluate_all(
                '(imgs) => imgs.every(i => i.src.startsWith("data:image/png;") && i.naturalWidth <= ' +
                ('384' if width == '58' else '576') + ')')
            assert await popup.locator('.store-name img').evaluate_all('''imgs => imgs.every(img => {
              var c=document.createElement('canvas'); c.width=img.naturalWidth;c.height=img.naturalHeight;
              var ctx=c.getContext('2d');ctx.drawImage(img,0,0);var d=ctx.getImageData(0,0,c.width,c.height).data;
              var ink=false;
              for(var i=0;i<d.length;i+=4){if(d[i]!==0 && d[i]!==255)return false;
                if(d[i]!==d[i+1] || d[i]!==d[i+2] || d[i+3]!==255)return false;
                if(d[i]===0)ink=true;}
              return ink;
            })'''), 'Heading must contain black ink on white, without gray pixels'
            await popup.evaluate('window.opener._thermalPrintReady(window)')
            assert await popup.evaluate('window.printCalls') == 1, 'Duplicate print request'
            screenshots = Path('/tmp/browser/pos-print')
            screenshots.mkdir(parents=True, exist_ok=True)
            await popup.screenshot(path=str(screenshots / f'{width}-{count}.png'))
            await popup.close()
            print(f'PASS: {width} mm, {count} receipts, title bitmap ready, values unchanged, one print')
        # A closed popup must not start a print job.
        assert await page.evaluate('''async () => {
          var win={closed:true,print:function(){throw new Error('closed window printed')}};
          await _thermalPrintReady(win);return true;
        }''')
        print('PASS: closed print window skipped')
        await browser.close()

asyncio.run(main())
