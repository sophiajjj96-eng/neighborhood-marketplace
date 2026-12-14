"""Click through the buyer and seller flows at four screen sizes and save screenshots of the key screens.

Run:  python tools/viewport_check.py [path/to/index.html]

Sizes: 1280x720, 1440x900, 1920x1080 and 390x844 (phone). At each size it checks that the hero copy
is not clipped and the slide arrows don't cover the button, that nothing scrolls sideways, that the
whole buyer flow (listing, checkout, verification, tracker, payout, review) and seller flow (AI
listing, quote, publish, clear-out tab) work, that a reload brings the page back, and that the
console shows zero errors. Only the Leaflet library is allowed through, like tools/e2e_test.py.
Screenshots go to tools/screenshots/<size>_<screen>.png.
"""
import sys, pathlib
from playwright.sync_api import sync_playwright
page_path=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'index.html').resolve()
shots=pathlib.Path(__file__).parent/'screenshots'; shots.mkdir(exist_ok=True)
SIZES=[(1280,720),(1440,900),(1920,1080),(390,844)]
results=[]
def check(name,cond):
    results.append((name,bool(cond))); print(('PASS ' if cond else 'FAIL ')+name)
def leaflet_only(r):
    u=r.request.url
    r.continue_() if (u.startswith(('file://','data:')) or 'cdnjs.cloudflare.com/ajax/libs/leaflet/' in u) else r.abort()
HERO_JS='''(()=>{const s=document.querySelector('#campaign .campaign-slide.on'),r=s.getBoundingClientRect(),copy=s.querySelector('.campaign-copy').getBoundingClientRect();
 const els=[...s.querySelectorAll('.campaign-kicker,.campaign-content h1,.campaign-content p,.campaign-cta')].map(e=>e.getBoundingClientRect());
 const ctrl=document.querySelector('#campaign .campaign-controls').getBoundingClientRect(),cta=s.querySelector('.campaign-cta').getBoundingClientRect();
 const h1=s.querySelector('h1');
 return {inside:els.every(e=>e.top>=r.top-1&&e.bottom<=r.bottom+1&&e.left>=copy.left-1&&e.right<=copy.right+1),
   ctaClear:cta.bottom<=ctrl.top||cta.top>=ctrl.bottom||cta.right<=ctrl.left||cta.left>=ctrl.right,
   h1Fits:h1.scrollWidth<=h1.clientWidth+1}})()'''
NO_SIDEWAYS='document.documentElement.scrollWidth<=window.innerWidth+1'

with sync_playwright() as p:
    b=p.chromium.launch()
    for w,h in SIZES:
        tag=f'{w}x{h}'; print(f'\n== {tag} ==')
        ctx=b.new_context(viewport={'width':w,'height':h})
        pg=ctx.new_page(); pg.route('**/*',leaflet_only)
        errs=[]
        pg.on('pageerror',lambda e:errs.append(str(e)))
        pg.on('console',lambda m:errs.append(m.text) if m.type=='error' else None)
        shot=lambda name,**kw: pg.screenshot(path=str(shots/f'{tag}_{name}.png'),**kw)
        pg.goto(page_path.as_uri()); pg.wait_for_timeout(400)

        # Hero: all three slides
        for i in range(3):
            pg.evaluate(f'window.scrollTo(0,0);setCampaign({i})'); pg.wait_for_timeout(800)
            r=pg.evaluate(HERO_JS)
            check(f'{tag} hero slide {i+1}: copy not clipped, headline fits, arrows clear of the button',r['inside'] and r['h1Fits'] and r['ctaClear'])
            if i==0: shot('hero')
        check(f'{tag} nothing scrolls sideways on Explore',pg.evaluate(NO_SIDEWAYS))
        pg.evaluate('setCampaign(0)'); pg.wait_for_timeout(300)
        pg.click('#campaign .campaign-slide.on .campaign-cta'); pg.wait_for_timeout(900)
        check(f'{tag} EXPLORE scrolls to the listings',pg.evaluate('window.scrollY')>100); shot('listings')

        # Buyer flow
        pg.click('#mapToggle'); pg.wait_for_timeout(1100)
        box=pg.locator('#flatironMap').bounding_box()
        check(f'{tag} Map shows the map in view with pins',box and 0<=box['y']<h*0.5 and pg.locator('#flatironMap .map-price').count()>=5); shot('map')
        pg.click('#listToggle'); pg.wait_for_timeout(200)
        pg.locator('#products .card').first.click(); pg.wait_for_timeout(250); shot('listing_detail')
        pg.click('.seller-link'); pg.wait_for_timeout(200); pg.click('text=Back to listing'); pg.wait_for_timeout(200)
        pg.click('#method-delivery'); pg.locator('.checkout-time').first.click()
        pg.fill('#checkout-address','125 W 26th St'); pg.fill('#checkout-zip','10001')
        pg.fill('#buyqty','8'); pg.dispatch_event('#buyqty','input')
        pg.evaluate("document.querySelector('.checkout-modal').scrollTop=1e5"); pg.wait_for_timeout(150)
        check(f'{tag} checkout shows $590 delivery for 8 and a readable quantity',
              '$590' in pg.locator('#checkout-fee').inner_text() and pg.locator('#buyqty').bounding_box()['width']>=50)
        shot('checkout')
        pg.click('#checkout-submit'); pg.wait_for_timeout(200)
        pg.fill('#vphone','9175550148'); pg.click('#vsend'); pg.fill('#vcode','123456'); pg.click('text=Verify >> nth=-1'); pg.wait_for_timeout(800)
        check(f'{tag} booking opens the tracker',pg.locator('#track').is_visible()); shot('tracker_booked')
        for _ in range(3): pg.click('text=Next step ▸'); pg.wait_for_timeout(150)
        pg.wait_for_timeout(2500); shot('tracker_on_the_way')
        pg.click('text=Next step ▸'); pg.wait_for_timeout(200)
        pg.locator('.check-line input').nth(0).check(); pg.locator('.check-line input').nth(1).check()
        pg.click('text=Confirm and release payment'); pg.wait_for_timeout(300)
        check(f'{tag} payout shows the 50/50 split','50%' in pg.locator('.track-hero p').inner_text())
        pg.locator('#tSide .track-card').last.scroll_into_view_if_needed(); shot('payout')
        pg.click('[aria-label="5 stars for the seller"]'); pg.click('[aria-label="5 stars for the crew"]')
        pg.click('text=Post review'); pg.wait_for_timeout(200)
        pg.click("text=See it on the seller's profile"); pg.wait_for_timeout(200); pg.click('.seller-modal .close')
        pg.click('#navprofile'); pg.wait_for_timeout(200)
        for t in ['Clear-out','Purchases','Deliveries','About','My Listings']:
            pg.click(f'.profile-tabs button:has-text("{t}")'); pg.wait_for_timeout(150)
            if t=='Clear-out': shot('clearout',full_page=True)
        check(f'{tag} My Page tabs render without sideways scroll',pg.evaluate(NO_SIDEWAYS))

        # Seller flow
        pg.click('#navsell'); pg.wait_for_timeout(200); pg.click('.shutter'); pg.wait_for_timeout(3300)
        shot('sell_ai_listing')
        pg.fill('#inventory','50'); pg.dispatch_event('#inventory','input')
        check(f'{tag} quote updates from inventory','$1,600' in pg.locator('#quote-box').inner_text())
        pg.fill('#inventory','32'); pg.dispatch_event('#inventory','input')
        pg.click('text=Publish listing →'); pg.wait_for_timeout(400)
        check(f'{tag} published listing appears with "Inspection booked"','Inspection booked' in pg.locator('#products .card').first.inner_text())
        pg.locator('#products .card').first.scroll_into_view_if_needed(); shot('published')

        # Reload
        pg.reload(); pg.wait_for_timeout(500)
        check(f'{tag} reload brings back a clean page',pg.locator('#products .card').count()==5 and pg.locator('#campaign .campaign-slide.on').count()==1)
        check(f'{tag} zero console errors',not errs)
        if errs: print(errs)
        ctx.close()
    b.close()
print(f"\n{sum(ok for _,ok in results)}/{len(results)} checks passed")
sys.exit(0 if all(ok for _,ok in results) else 1)
