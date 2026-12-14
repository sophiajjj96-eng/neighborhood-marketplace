"""End-to-end test of the Secondhand prototype in a real browser.

Setup:  pip install playwright && python -m playwright install chromium
Run:    python tools/e2e_test.py [path/to/index.html]

It blocks every outside host except the Leaflet library on cdnjs, to copy the environments where
map tile servers are blocked (the reason Mapbox showed a gray map). Then it walks the whole flow:
hero buttons, map pins, seller profile, checkout (delivery fee, dates, quantity, building access),
phone verification, delivery tracker, damage report, confirm and payout split, review, auto-play,
My Page tabs, the Sell flow, a reload, and finally the same booking with the map library blocked
(offline). Screenshots go to tools/screenshots/.
"""
import sys, pathlib, datetime
from playwright.sync_api import sync_playwright
page_path=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'index.html').resolve()
shots=pathlib.Path(__file__).parent/'screenshots'; shots.mkdir(exist_ok=True)
errors=[]; results=[]
TODAY=datetime.date.today().isoformat()
def check(name,cond):
    results.append((name,bool(cond))); print(('PASS ' if cond else 'FAIL ')+name)
def leaflet_only(r):
    u=r.request.url
    r.continue_() if (u.startswith('file://') or u.startswith('data:') or 'cdnjs.cloudflare.com/ajax/libs/leaflet/' in u) else r.abort()
def copy_is_clean(pg,where):
    t=pg.evaluate('document.body.innerText')
    check(f'no em dash or "students" in visible copy ({where})','—' not in t and 'student' not in t.lower())
def open_delivery_checkout(pg,qty=None):
    pg.locator('#products .card').first.click(); pg.wait_for_timeout(200)
    pg.click('#method-delivery'); pg.locator('.checkout-time').first.click()
    if qty: pg.fill('#buyqty',str(qty)); pg.dispatch_event('#buyqty','input')
    pg.fill('#checkout-address','125 W 26th St'); pg.fill('#checkout-zip','10001')

with sync_playwright() as p:
    b=p.chromium.launch()
    pg=b.new_page(viewport={'width':1280,'height':900})
    pg.route('**/*',leaflet_only)
    pg.on('pageerror',lambda e:errors.append(str(e)))
    pg.on('console',lambda m:errors.append('console: '+m.text) if m.type=='error' else None)
    pg.goto(page_path.as_uri())

    # Hero buttons scroll to the listings without errors
    n=len(errors)
    for slide in (0,1):
        pg.evaluate(f'window.scrollTo(0,0);setCampaign({slide})'); pg.wait_for_timeout(300)
        pg.click('#campaign .campaign-slide.on .campaign-cta'); pg.wait_for_timeout(900)
        check(f'hero button on slide {slide+1} scrolls to the listings',pg.evaluate('window.scrollY')>150)
    check('hero buttons raise no errors',len(errors)==n)
    pg.evaluate('setCampaign(0);window.scrollTo(0,0)')
    check('first listing is not the demo account\'s own',pg.locator('#products .card .store').first.inner_text().strip()!='↗ Studio North')
    check('every card shows an inspection grade',pg.locator('#products .card').count()==pg.locator('#products .card .grade-badge').count()>=5)
    copy_is_clean(pg,'Explore')

    pg.click('#mapToggle'); pg.wait_for_timeout(900)
    check('map shows 5 price pins',pg.locator('#flatironMap .map-price').count()>=5)
    check('street map drawn without tile servers',pg.locator('#flatironMap canvas').count()>=2)
    box=pg.locator('#flatironMap').bounding_box()
    check('Map button scrolls the map into view',box and 0<=box['y']<300)
    pg.locator('#flatironMap').screenshot(path=str(shots/'explore_map.png'))
    pg.click('#listToggle')

    # Delivery fee: Lugg box-truck rate plus Secondhand's margin
    check('delivery fee is $590 for 8, $650 for 12, capped at $740',
          pg.evaluate("[deliveryFee({},8),deliveryFee({},12),deliveryFee({},40)]")==[590,650,740])
    pg.locator('#products .card').first.click(); pg.wait_for_timeout(200)
    pg.click('.seller-link'); pg.wait_for_timeout(200)
    check('seller profile opens from listing',pg.locator('.seller-modal').count()==1)
    pg.click('text=Back to listing'); pg.wait_for_timeout(200)
    check('detail view shows the inspection grade','Grade' in pg.locator('#detail-grade').inner_text())
    enabled=pg.eval_on_selector_all('.checkout-day:not([disabled])','els=>els.map(e=>e.dataset.date)')
    check('pickup calendar has open dates, none in the past',len(enabled)>5 and min(enabled)>TODAY)
    pg.click('#method-delivery'); pg.wait_for_timeout(150)
    enabled=pg.eval_on_selector_all('.checkout-day:not([disabled])','els=>els.map(e=>e.dataset.date)')
    sel=pg.get_attribute('.checkout-day.selected','data-date')
    check('delivery calendar has no past dates and preselects a future date',len(enabled)>5 and min(enabled)>=TODAY and sel>=TODAY)
    check("no booking date after the seller's removal deadline",max(enabled)<=pg.evaluate('items[0].until'))
    check('delivery windows are 1 hour',all(t in ('9 AM – 10 AM','10 AM – 11 AM','11 AM – 12 PM','12 PM – 1 PM','1 PM – 2 PM','2 PM – 3 PM','3 PM – 4 PM','4 PM – 5 PM','8 AM – 9 AM')
          for t in pg.locator('.checkout-time').all_inner_texts()))
    check('pickup-location box hides in delivery mode',not pg.locator('#checkout-pickup-info').is_visible())
    check('booking line names the Lugg partner API as simulated',pg.locator('#lugg-note').is_visible() and 'simulated' in pg.locator('#lugg-note').inner_text())
    pg.locator(f'.checkout-day[data-date="{TODAY}"]').click(); pg.wait_for_timeout(100)
    check('today offers on-demand delivery (ASAP, about 30 min)',pg.locator('.checkout-time').all_inner_texts()==['ASAP, about 30 min'])
    pg.locator('.checkout-day:not([disabled])').nth(1).click()
    pg.locator('.checkout-time').first.click()
    pg.fill('#buyqty','8'); pg.dispatch_event('#buyqty','input')
    check('checkout charges $590 delivery for 8 desks','$590' in pg.locator('#checkout-fee').inner_text() and pg.locator('#total').inner_text()=='$1,390')
    qty=pg.evaluate("(()=>{const e=document.getElementById('buyqty'),s=getComputedStyle(e);return e.clientWidth-parseFloat(s.paddingLeft)-parseFloat(s.paddingRight)})()")
    check('quantity number is visible (content box at least 24px wide)',qty>=24)
    pg.locator('#buyqty').scroll_into_view_if_needed(); pg.locator('.checkout-bottom').screenshot(path=str(shots/'checkout_quantity.png'))
    pg.fill('#checkout-address','125 W 26th St'); pg.fill('#checkout-zip','10001'); pg.fill('#acc-dock','Loading dock on W 25th St')
    copy_is_clean(pg,'checkout')
    pg.click('#checkout-submit'); pg.wait_for_timeout(200)
    check('phone verification appears before first booking',pg.locator('#vtitle').count()==1)
    pg.fill('#vphone','9175550148'); pg.click('#vsend'); pg.fill('#vcode','123456'); pg.click('text=Verify >> nth=-1'); pg.wait_for_timeout(700)
    check('tracker opens after booking',pg.locator('#track').is_visible())
    check('truck route follows real streets',pg.evaluate('route.length')>3)
    check('building access notes carry into the tracker','Loading dock on W 25th St' in pg.locator('#tSide').inner_text())
    for _ in range(3): pg.click('text=Next step ▸'); pg.wait_for_timeout(150)
    check('stage: On the way',pg.locator('.track-hero h1').inner_text()=='On the way')
    pg.wait_for_timeout(3000); pg.screenshot(path=str(shots/'on_the_way.png'))
    pg.click('text=Next step ▸'); pg.wait_for_timeout(200)
    check('confirm locked until items are checked',pg.locator('text=Confirm and release payment').is_disabled())
    pg.locator('.check-line input').nth(0).check(); pg.locator('.check-line input').nth(1).check()
    pg.click('text=Confirm and release payment'); pg.wait_for_timeout(200)
    check('payment released',pg.locator('.track-hero h1').inner_text()=='Payment released')
    hero=pg.locator('.track-hero p').inner_text(); pay=pg.locator('.pay-status').inner_text()
    check("payout shows the seller's 50% share and Secondhand's 50%",'50%' in hero and '$400' in hero and 'Secondhand keeps' in hero and '50%' in pay)
    pg.screenshot(path=str(shots/'payout_split.png'))
    pg.click('[aria-label="4 stars for the seller"]'); pg.click('[aria-label="5 stars for the crew"]')
    pg.fill('#reviewText','Desks were exactly as listed.'); pg.click('text=Post review'); pg.wait_for_timeout(200)
    pg.click("text=See it on the seller's profile"); pg.wait_for_timeout(200)
    check('review shows on seller profile',pg.locator('.review').first.inner_text().startswith('You'))
    pg.click('.seller-modal .close')
    pg.click('text=Restart')
    for _ in range(4): pg.click('text=Next step ▸'); pg.wait_for_timeout(100)
    pg.click('text=Report damage or a missing item'); pg.fill('#inote','One desk leg is bent'); pg.click('text=Send report'); pg.wait_for_timeout(200)
    check('issue report pauses payment','Paused' in pg.locator('.pay-status').inner_text())
    pg.click('text=Support resolved it (demo)'); pg.wait_for_timeout(200)
    pg.click('text=Restart'); pg.click('#autoBtn'); pg.wait_for_timeout(18500)
    check('auto-play stops at Arrived for the buyer',pg.locator('.track-hero h1').inner_text()=='Arrived')
    pg.click('text=My deliveries'); pg.wait_for_timeout(300)
    check('delivery rows open the tracker',pg.locator('.history-row.clickable').count()>=1)
    check('no scheduled delivery is dated in the past',pg.evaluate(
        "deliveryOrders.filter(d=>(d.orderId?orderStatus(orders[d.orderId]):d.status)==='Scheduled').every(d=>new Date(d.date.split(' · ')[0])>=TODAY)"))
    pg.click('#navprofile'); pg.click('.profile-tabs button:has-text("Clear-out")'); pg.wait_for_timeout(200)
    check('seller clear-out tab renders',pg.locator('.clear-hero').count()==1)
    co=pg.locator('#profile-content').inner_text()
    check('clear-out math matches a 15-person office ($1,200 fee, $2,180 resale, $1,090 back, $110 net)',
          all(s in co for s in ('$1,200','$2,180','$1,090','$110','15 desks, 15 chairs')) and not any(s in co for s in ('$5,400','+$1,500','63 items',"You're ahead")))
    check('My Page rating matches the public profile',pg.locator('#my-rating').inner_text().startswith(pg.evaluate("profileFor('Studio North').rating.toFixed(1)")))
    copy_is_clean(pg,'Clear-out')
    pg.screenshot(path=str(shots/'clearout.png'),full_page=True)
    pg.click('.profile-tabs button:has-text("Purchases")'); pg.wait_for_timeout(100)
    check('Purchases tab has no sofa','Sofa' not in pg.locator('#profile-content').inner_text())

    # Sell flow: no "I'll deliver", deadline and quote, new listing shows inspection booked
    pg.click('#navsell'); pg.click('.shutter'); pg.wait_for_timeout(3300)
    ai=pg.locator('.ai-dialog').inner_text()
    check("Sell flow has no seller-delivers option and preselects Lugg","I'll deliver" not in ai and 'Lugg' in pg.locator('.ai-delivery.selected').inner_text())
    check('Sell flow quotes $1,200 and the 50/50 split','$1,200' in pg.locator('#quote-box').inner_text() and '50/50' in ai and pg.input_value('#deadline')>TODAY)
    check('AI listing prices per item','per set' not in ai and 'Price · each' in ai)
    pg.screenshot(path=str(shots/'sell_ai_listing.png'))
    pg.click('text=Publish listing →'); pg.wait_for_timeout(300)
    check('new listing shows "Inspection booked" before grading','Inspection booked' in pg.locator('#products .card').first.inner_text())

    # Reload resets to a clean demo
    pg.reload(); pg.wait_for_timeout(500)
    check('reload renders the listings again',pg.locator('#products .card').count()==5)
    b.close()

    # Offline: block the map library too. The rest of the flow has to keep working.
    b=p.chromium.launch(); off=b.new_page(viewport={'width':1280,'height':900})
    off.route('**/*',lambda r: r.continue_() if r.request.url.startswith(('file://','data:')) else r.abort())
    off_errors=[]; off.on('pageerror',lambda e:off_errors.append(str(e)))
    off.goto(page_path.as_uri())
    off.click('#mapToggle'); off.wait_for_timeout(300)
    check('offline: map shows a plain message instead of breaking',off.locator('.map-error').is_visible())
    off.click('#listToggle'); open_delivery_checkout(off)
    off.click('#checkout-submit'); off.fill('#vphone','9175550148'); off.click('#vsend'); off.fill('#vcode','123456'); off.click('text=Verify >> nth=-1'); off.wait_for_timeout(500)
    for _ in range(4): off.click('text=Next step ▸'); off.wait_for_timeout(100)
    check('offline: booking and tracker still work',off.locator('.track-hero h1').inner_text()=='Arrived')
    off.screenshot(path=str(shots/'offline_tracker.png'))
    check('offline: no JavaScript errors',not off_errors)
    if off_errors: print(off_errors)
    b.close()
check('no JavaScript errors',not errors)
if errors: print(errors)
print(f"\n{sum(ok for _,ok in results)}/{len(results)} checks passed")
sys.exit(0 if all(ok for _,ok in results) else 1)
