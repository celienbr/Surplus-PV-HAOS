"""Read-only Ingress fixture on a Pixel-sized Chromium viewport. No POSTs."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from test_dashboard_assets_http import ingress_fixture

parser=argparse.ArgumentParser()
parser.add_argument('captures',type=Path)
parser.add_argument('--before',action='store_true')
args=parser.parse_args()
args.captures.mkdir(exist_ok=True,parents=True)
cards=('grid','boiler','solarman','solar','weather','pac','settings')
# Contrast against actual composited ancestor backgrounds, including selected nav.
contrast="""e=>{
 const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
 const c=canvas.getContext('2d',{willReadFrequently:true});
 const paint=(color)=>{c.fillStyle=color;c.fillRect(0,0,1,1)};
 const luminance=()=>[...c.getImageData(0,0,1,1).data].slice(0,3)
  .map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
  .reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
 const a=[];for(let n=e;n;n=n.parentElement)a.unshift(n);
 paint('white');for(const n of a)paint(getComputedStyle(n).backgroundColor);
 const b=luminance();paint(getComputedStyle(e).stroke);const f=luminance();
 return (Math.max(b,f)+.05)/(Math.min(b,f)+.05);
}"""
with sync_playwright() as pw, ingress_fixture() as (base,fixture):
 browser=pw.chromium.launch(executable_path='/usr/bin/chromium')
 for theme in ('dark','light'):
  ctx=browser.new_context(viewport={'width':412,'height':915},is_mobile=True,has_touch=True,
                          locale='fr-CH',color_scheme=theme,device_scale_factor=1)
  page=ctx.new_page()
  errors=[];posts=[]
  page.on('pageerror',lambda err:errors.append(str(err)))
  def route(r):
   if not r.request.url.startswith(base) or r.request.method!='GET':
    posts.append(r.request.method+' '+r.request.url)
    return r.abort()
   return r.continue_()
  ctx.route('**/*',route)
  page.goto(base+'#systeme')
  f=page.locator
  expect(f('html')).to_have_attribute('data-theme',theme)
  expect(f('#card-settings')).to_be_visible()
  expect(f('#systeme')).to_be_visible()
  ratios=[]
  def suns(root):
   for item in root.locator('.sun-stroke:visible,.sun-disc:visible').all():
    ratios.append(item.evaluate(contrast))
    assert ratios[-1]>=3, (theme,ratios[-1],item.evaluate('e=>e.outerHTML'))
    if 'sun-disc' in item.get_attribute('class'):
     assert item.evaluate("e=>getComputedStyle(e).fill")=='rgb(255, 204, 50)'
  def capture(name,locator=None):
   page.wait_for_timeout(100)
   if locator:locator.screenshot(path=args.captures/f'{theme}-{name}.png',animations='disabled')
   else:page.screenshot(path=args.captures/f'{theme}-{name}.png',animations='disabled')
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  if not args.before:
   for card in cards:
    icon=f('#card-'+card+' .leading svg')
    expect(icon).to_be_visible()
    assert icon.bounding_box()['width']>=30
   suns(page)
   assert f('#card-boiler .boiler-water .steam').count()==1
  capture('entrees',f('#entrees'))
  for card in cards:
   f('#card-'+card+' summary').click()
   expect(f('#card-'+card+' .detail')).to_be_visible()
   if not args.before:expect(f('#card-'+card+' .leading svg')).to_be_visible()
   f('#card-'+card+' summary').click()
  f('#expand-all').click()
  assert all(f('#card-'+card).get_attribute('open') is not None for card in cards)
  f('#expand-all').click()
  f('#diagnostic-switch').click()
  f('a[href="#balance-diagnostic"]').click()
  expect(f('#drawer')).to_be_visible()
  source=f('#balance-diagnostic details').first
  expect(source).to_be_visible()
  if not args.before:
   assert source.locator('.source-icon svg,.source-icon:is(svg)').count()==4
   for icon in source.locator('.source-icon svg,.source-icon:is(svg)').all():expect(icon).to_be_visible()
  capture('sources',source)
  f('#close-drawer').click()
  f('#leave-diagnostic').click()
  f('.bottom [href="#pilotage"]').click()
  expect(f('#pilotage')).to_be_visible()
  if not args.before:
   expect(f('#house-boiler .boiler-water .steam')).to_be_visible()
   suns(page)
  capture('maison')
  f('#auto-link').click()
  expect(f('#drawer')).to_be_visible()
  expect(page.frame_locator('#boiler-frame').locator('#boiler-auto-options')).to_be_visible()
  f('#close-drawer').click()
  f('.bottom [href="#accueil"]').click()
  expect(f('#go-boiler')).to_be_visible()
  if not args.before:
   expect(f('#go-boiler .boiler-water .steam')).to_be_visible()
   suns(page)
  capture('energie')
  f('#go-boiler').click()
  expect(f('#pilotage')).to_be_visible()
  assert not errors and not posts,(errors,posts)
  print(theme, '7 Entrées, sources, navigation, Auto et Boiler OK',
        'contrastes soleil min '+str(round(min(ratios),2)) if ratios else 'avant',flush=True)
  ctx.close()
 browser.close()
