"""Run python tests/browser.py [URL]. Starts a loopback static server by default."""
from pathlib import Path
import atexit, tempfile, shutil, json
from urllib.parse import urljoin, urlparse
import functools
import http.server
import threading
import os
import sys
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "docs"
if len(sys.argv)>1:
    url = sys.argv[1]
else:
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    atexit.register(server.shutdown)
    url = f"http://127.0.0.1:{server.server_port}/"

urls=[(url,w) for w in (320,360,390,700,768,830,900,1024,1280,1440)]
if len(sys.argv)==1:
    tmp=tempfile.TemporaryDirectory()
    shutil.copytree(ROOT,Path(tmp.name)/"portfolio")
    alt=http.server.ThreadingHTTPServer(("127.0.0.1",0),
         functools.partial(QuietHandler,directory=tmp.name))
    threading.Thread(target=alt.serve_forever,daemon=True).start()
    atexit.register(alt.shutdown)
    urls.append((f"http://127.0.0.1:{alt.server_port}/portfolio/",390))


def links(page,url):
    checked=set()
    for path in ("","source.html","reference.html","resume.html"):
        page.goto(urljoin(url,path))
        assert page.title()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for a in page.locator("a").all():
            assert a.text_content().strip() or a.get_attribute("aria-label")
            target=urljoin(page.url,a.get_attribute("href"))
            if target in checked:
                continue
            checked.add(target)
            info=urlparse(target)
            if info.netloc!=urlparse(url).netloc:
                assert info.scheme=="https" and info.netloc in {"github.com","docs.aws.amazon.com"}
                continue
            r=page.request.get(target.split("#")[0])
            assert r.ok,(target,r.status)
            if info.fragment:
                assert f'id="{info.fragment}"' in r.text(),target
        if os.getenv("AXE_JS"):
            page.add_script_tag(path=os.environ["AXE_JS"])
            violations=page.evaluate("""async () => (await axe.run({runOnly: {
                type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']
            }})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)])""")
            assert not violations,(path,violations)
    assert page.request.get(urljoin(url,"results.json")).json()==summary
    print(len(checked),"targets checked",flush=True)


summary=json.loads((ROOT/"results.json").read_text())
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    for url,width in urls:
        errors=[]
        page=browser.new_page(viewport={"width":width,"height":900},reduced_motion="reduce")
        page.on("pageerror",lambda exc: errors.append(str(exc)))
        page.on("requestfailed",lambda req: errors.append(req.url))
        requests=[]
        page.on("console",lambda msg: errors.append(msg.text) if msg.type=="error" else None)
        page.on("request",lambda req: requests.append(req.url))
        page.add_init_script("""window.shifts=0;new PerformanceObserver(list=>{
            for (const e of list.getEntries()) if(!e.hadRecentInput) shifts+=e.value
        }).observe({type:'layout-shift',buffered:true})""")
        page.goto(url,wait_until="load")
        page.evaluate("document.fonts.ready")
        page.set_default_timeout(8000)
        def click(s):
            page.locator(s).click()
        def eq(s,value):
            assert page.locator(s).inner_text()==value,(s,page.locator(s).inner_text(),value)
        assert page.locator("#stack path").count()>100
        assert page.locator("#chart div").count()==28
        assert "Jonathan Benito Andrew" in page.title()
        assert page.evaluate("getComputedStyle(document.body).backgroundColor")=="rgb(7, 12, 22)"
        assert page.evaluate("getComputedStyle(document.querySelector('.pulse')).animationName")=="none"
        assert page.locator("#stack").get_attribute("aria-label")
        eq("#net",f'{summary["net_idr"]:,}')
        eq("#attemptCount",f'{summary["arrivals"]:,}')
        eq("#factCount",f'{summary["exported"]:,}')
        assert page.locator("#comparison tr").count()==30
        assert page.locator("#comparison tr").last.locator("td").nth(4).text_content()=="N/A"
        assert page.locator("#comparison tr").last.locator("td").nth(1).text_content()=="0"
        assert page.evaluate("window.shifts")<0.02
        page.keyboard.press("Tab")
        assert page.locator(".skip:focus-visible").count()==1
        if width<=740:
            click("#menu")
            assert page.locator("#nav").is_visible()
            assert page.locator('#nav a[href="#work"]:focus').count()
            page.keyboard.press("Escape")
            assert not page.locator("#nav").is_visible() and page.locator("#menu:focus").count()
            click("#menu")
        click('#nav a[href="#work"]')
        before=len(requests)
        page.locator("#pay").focus()
        page.keyboard.press("Enter")
        page.keyboard.press("Space")
        eq("#accepted","1")
        eq("#total","Rp 8,499,000")
        eq("#arrivals","3")
        eq("#replays","2")
        eq("#naive","Rp 25,497,000")
        eq("#difference","Overstated by Rp 16,998,000")
        click("#refund")
        click("#refund")
        eq("#total","Rp 7,999,000")
        eq("#accepted","2")
        eq("#replays","3")
        click("#conflict")
        click("#over")
        eq("#total","Rp 7,999,000")
        eq("#accepted","2")
        eq("#arrivals","7")
        eq("#naive","Rp 24,497,000")
        eq("#difference","Overstated by Rp 16,498,000")
        assert "Conflict" in page.locator("#log").inner_text()
        assert len(set(page.locator("#log td:first-child").all_text_contents()))==7
        click("#fail")
        eq("#total","Rp 7,999,000")
        eq("#pending","1")
        assert "6,299,000" in page.locator("#batchResult").inner_text()
        assert page.locator("#fail").is_disabled() and page.locator("#recover:focus").count()
        page.keyboard.press("Enter")
        eq("#total","Rp 7,999,000")
        eq("#pending","0")
        assert "11,198,000" in page.locator("#batchResult").inner_text()
        assert page.locator("#batchLog li").count()==5
        assert page.locator("#recover").is_disabled() and page.locator("#batchResult:focus").count()
        click("#resetDemo")
        eq("#total","Rp 8,499,000")
        eq("#arrivals","1")
        # The shortcut reuses the ledger and fills only missing steps.
        for mode in ("fresh","refund-first"):
            if mode=="refund-first":
                click("#refund")
                click("#pay")
            click("#example")
            eq("#total","Rp 7,999,000")
            eq("#naive","Rp 24,997,000")
            eq("#arrivals","4")
            eq("#accepted","2")
            eq("#replays","2")
            assert page.locator("#trail").get_attribute("open") is not None
            assert page.locator("#example").is_disabled()
            assert page.locator("#total:focus").count()
            click("#resetDemo")
            assert page.locator("#example").is_enabled()
        click("#refund")
        click("#refund")
        eq("#difference","Understated by Rp 500,000")
        click("#resetDemo")
        eq("#difference","")
        eq("#fastPayments",f'{summary["payments"]:,}')
        eq("#fastRecovered",f'{summary["recovered"]:,}')
        eq("#fastReplays",f'{summary["statuses"]["duplicate"]:,}')
        for prod in ["Orbit","Lumen","Nova","Atlas",""]:
            page.select_option("#product",prod)
            assert page.locator("#daily tr").count()==28
            num=sum(v["orders"] for v in summary["daily_product"] if not prod or v["product"]==prod)
            assert page.locator("#chartSub").inner_text().startswith(f"{num:,} orders")
            page.locator("#day").press("Home")
            day=next(r for r in summary["daily_product" if prod else "daily"]
                     if r["day"]=="2026-07-01" and (not prod or r["product"]==prod))
            eq("#dateLabel",f'Jul 1 · {day["orders"]:,} orders')
            eq("#dayValue",f'Gross Rp {day["gross_idr"]:,}')
            page.locator("#day").press("End")
            assert page.locator("#chart div.selected:last-child").count()==1
        for mode in ("cloud","local"):
            click("#"+mode)
            for stage in page.locator("#stages button").all():
                stage.click()
                assert stage.get_attribute("aria-pressed")=="true"
                target=page.locator("#stage a").get_attribute("href")
                if not target.startswith("https:"):
                    assert (ROOT/target.split("#")[0]).exists(),target
        assert len(requests)==before,requests[before:]
        for disclosure in page.locator("summary").all():
            disclosure.click()
        overflow=page.evaluate("""() => [...document.querySelectorAll('h1,h2,h3,.btn,.balance,.counters,.panel,.metrics,.toggle,header,.flow,.section,.actions,nav.open,.intro')].filter(el=>el.scrollWidth > el.clientWidth+2 || el.getBoundingClientRect().right>window.innerWidth+2).map(el=>[el.className,el.clientWidth,el.scrollWidth])""")
        assert not overflow,(width,overflow)
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        if width==390 or width==1440:
            for loc,ext in [('header [download]',".pdf"),('#evidence [download]',".json")]:
                with page.expect_download() as out:
                    click(loc)
                assert out.value.suggested_filename.endswith(ext)
                assert out.value.path().read_bytes()==(ROOT/out.value.suggested_filename).read_bytes()
        small=page.evaluate("""()=>[...document.querySelectorAll('button,summary,select,.btn,nav a')].filter(
        e=>e.clientWidth&&(e.offsetWidth<44||e.offsetHeight<44)).map(e=>e.outerHTML.slice(0,100))""")
        assert not small,(width,small)
        page.evaluate("""() => {const sizes=[...document.querySelectorAll(
            'p,.btn,.caption,.counters,button,summary,nav a,.lead,.textlink,td,th,.equation strong,.metrics b,.balance'
        )].map(el=>[el,parseFloat(getComputedStyle(el).fontSize)])
        for(const [el,size] of sizes) el.style.setProperty('font-size',size*2+'px','important')}""")
        overflow=page.evaluate("""() => [...document.querySelectorAll(
            'h1,h2,h3,.btn,.balance,.counters,.panel,.metrics,.toggle,header,.flow,.section,.actions,nav.open,.intro,.equation'
        )].filter(el=>el.scrollWidth>el.clientWidth+2 || el.getBoundingClientRect().right>innerWidth+2)
        .map(el=>[el.tagName,el.className,el.clientWidth,el.scrollWidth])""")
        assert not overflow,(width,overflow)
        if width in (390,1440):
            links(page,url)
        assert not errors,errors
        print(width, "pass",flush=True)
        page.close()
    browser.close()
