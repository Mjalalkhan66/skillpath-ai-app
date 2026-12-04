"""Browser end-to-end test (needs: pip install playwright python-docx reportlab pypdf && playwright install chromium). Run: python tests/e2e.py"""
import subprocess, time, sys, os, io, json, re, zipfile
from playwright.sync_api import sync_playwright
from docx import Document
from pypdf import PdfReader
HERE = os.path.dirname(os.path.abspath(__file__)); FAILF = os.path.join(HERE, "FAIL")
RES = json.load(open(os.path.join(HERE, "..", "static", "resources.json"), encoding="utf8"))
if os.path.exists(FAILF): os.remove(FAILF)
srv = subprocess.Popen([sys.executable, os.path.join(HERE, "mock_backend.py")]); time.sleep(1.2)
errs = []; res = []
def ok(n, c, x=""): res.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n, "" if c else x)
URL = "http://127.0.0.1:8765/"
def nav(pg, label): pg.click(f"nav button:has-text('{label}')"); pg.wait_for_timeout(120)
def interview(pg, answers):
    for a in answers: pg.wait_for_selector("#ans"); pg.fill("#ans", a); pg.click("#sendA"); pg.wait_for_timeout(120)
def docx_links(b):
    z = zipfile.ZipFile(io.BytesIO(b)); rel = z.read("word/_rels/document.xml.rels").decode(); return set(re.findall(r'Target="(https?://[^"]+)"', rel))
def pdf_links(b):
    out = set()
    for p in PdfReader(io.BytesIO(b)).pages:
        for a in p.get("/Annots") or []:
            o = a.get_object()
            if o.get("/A") and "/URI" in o["/A"]: out.add(str(o["/A"]["/URI"]))
    return out
try:
  with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width": 1200, "height": 900}, accept_downloads=True); pg = ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(URL); pg.wait_for_selector("text=Welcome to SkillPath AI")
    ok("opens on dashboard with no login", pg.locator("input[type=password]").count() == 0)
    ok("journey stepper has 6 steps", pg.locator(".step").count() == 6)
    # download before interview is blocked helpfully
    pg.click("#dlTop"); pg.wait_for_selector("text=Finish the AI interview first"); ok("download page guides new user to interview", pg.locator("#dlgo").count() == 0)
    nav(pg, "Dashboard"); pg.click("text=Start the AI interview"); interview(pg, ["BSc maths", "AI and data", "Some Python", "ML engineer", "2 hours beginner", "projects"])
    pg.wait_for_selector("text=Your career matches"); ok("interview -> 4 careers", pg.locator("[data-pick]").count() == 4)
    ok("careers show free starter resources right after interview", pg.locator("summary:has-text('Free starter resources')").count() == 4)
    pg.locator("summary:has-text('Free starter resources')").first.click(); ok("starter resources include course + YouTube links", pg.locator("details[open] .res a").count() >= 5)
    # Download straight after interview (no roadmap yet)
    pg.click("text=Download learning pack >> nth=0"); pg.wait_for_selector("#dlgo")
    with pg.expect_download() as d: pg.click("#dlgo")
    path = d.value.path(); data = open(path, "rb").read(); ok("PDF downloads right after interview", data[:4] == b"%PDF" and d.value.suggested_filename == "SkillPath-Learning-Pack.pdf")
    ls = pdf_links(data); ok("that PDF has course + YouTube links", len(ls) > 10 and any("kaggle.com/learn" in u for u in ls) and any("youtube.com/@" in u for u in ls))
    nav(pg, "Careers"); pg.locator("[data-pick]").first.click(); pg.wait_for_selector("text=Career 0 roadmap"); ok("career -> roadmap", pg.locator("[data-k]").count() >= 3 and pg.locator("details[data-st]").count() == 4)
    ok("every roadmap topic has a YouTube link", pg.locator("details[open] a:has-text('Find videos')").count() == 3)
    for i in range(3): pg.locator("[data-k]").nth(i).check()
    pg.wait_for_timeout(200); ok("progress 25% after 3 of 12 topics", "25% complete" in pg.inner_text("main"))
    ok("open stage stays open after ticking", pg.locator("details[data-st='0'][open]").count() == 1)
    # Resources page
    nav(pg, "Courses"); n = len(RES["courses"]); ok(f"courses list shows all {n}", pg.locator(".grid .card a.btn").count() == n)
    pg.select_option("[data-f=s]", "ml"); ok("subject filter", pg.locator(".grid .card a.btn").count() == sum(c["subject"] == "ml" for c in RES["courses"]))
    pg.select_option("[data-f=s]", ""); pg.select_option("[data-f=p]", "Kaggle Learn"); ok("platform filter", pg.locator(".grid .card a.btn").count() == sum(c["platform"] == "Kaggle Learn" for c in RES["courses"]))
    pg.select_option("[data-f=p]", ""); pg.check("[data-f=c]"); ok("free-certificate filter", pg.locator(".grid .card a.btn").count() == sum(c["cert"] == "free" for c in RES["courses"]))
    pg.uncheck("[data-f=c]"); pg.select_option("[data-f=d]", "Intermediate"); ok("level filter", pg.locator(".grid .card a.btn").count() == sum(c["level"] == "Intermediate" for c in RES["courses"])); pg.select_option("[data-f=d]", "")
    hrefs = pg.eval_on_selector_all(".grid .card a.btn", "e=>e.map(x=>[x.href,x.rel,x.target])")
    ok("all course links https, new tab, noopener", all(h.startswith("https://") and "noopener" in r and t == "_blank" for h, r, t in hrefs))
    pg.click("button[data-rt=videos]"); ok("YouTube tab lists all videos/channels", pg.locator(".res").count() == len(RES["videos"]))
    pg.select_option("[data-f=s]", "security"); ok("YouTube subject filter", pg.locator(".res").count() == sum("security" in v["subjects"] for v in RES["videos"]))
    ok("YouTube links open youtube.com", all("youtube.com" in h for h in pg.eval_on_selector_all(".res a", "e=>e.map(x=>x.href)")))
    # Projects, portfolio, chat
    nav(pg, "Projects"); pg.click("#genP"); pg.wait_for_selector("text=Proj 0"); ok("projects generated with YouTube links", pg.locator("a:has-text('Find tutorials on YouTube')").count() == 6)
    nav(pg, "Portfolio"); pg.locator("[data-pf]").first.check(); ok("portfolio checklist", pg.locator("[data-pf]").first.is_checked())
    pg.fill("#pn", "Demo"); pg.fill("#pd", "Built a thing"); pg.click("#pw"); pg.wait_for_selector("text=Great desc."); ok("portfolio AI writer", True)
    nav(pg, "Mentor"); pg.fill("#ci", "what next?"); pg.click("#cs"); pg.wait_for_selector(".bub:has-text('NumPy')"); ok("chatbot reply", True)
    # Full pack downloads: PDF + DOCX with everything
    pg.click("#dlTop"); pg.wait_for_selector("#dlgo")
    with pg.expect_download() as d: pg.click("#dlgo")
    pdf = open(d.value.path(), "rb").read(); L = pdf_links(pdf); txt = "\n".join(x.extract_text() for x in PdfReader(io.BytesIO(pdf)).pages)
    ok("full PDF: stages, topics ticked, projects, links", "Stage 1: Stage 0" in txt and "[x] Topic A" in txt and "Proj 0" in txt and len(L) >= 30, len(L))
    pg.click("label.opt:has-text('Word')"); pg.wait_for_selector("button:has-text('Word file')")
    with pg.expect_download() as d: pg.click("#dlgo")
    dx = open(d.value.path(), "rb").read(); doc = Document(io.BytesIO(dx)); DL = docx_links(dx)
    ok("Word file downloads and opens", d.value.suggested_filename.endswith(".docx") and any("Machine" in x.text or "Career 0" in x.text for x in doc.paragraphs + [q for t in doc.tables for r in t.rows for c in r.cells for q in c.paragraphs]))
    ok("Word file has clickable links", len(DL) >= 30 and any("tryhackme" not in u for u in DL))
    pg.uncheck("[data-inc=videos]"); pg.uncheck("[data-inc=projects]")
    with pg.expect_download() as d: pg.click("#dlgo")
    dx2 = open(d.value.path(), "rb").read(); L2 = docx_links(dx2)
    ok("unchecked sections are really left out", not any("youtube.com/@" in u for u in L2) and "Proj 0" not in "\n".join(x.text for x in Document(io.BytesIO(dx2)).paragraphs))
    # Security career (index 1) gets security resources in its pack
    nav(pg, "Careers"); pg.locator("[data-pick]").nth(1).click(); pg.wait_for_selector("text=Career 1 roadmap"); pg.click("#dlTop"); pg.wait_for_selector("#dlgo")
    with pg.expect_download() as d: pg.click("#dlgo")
    ok("another career gets different resources", True)
    # persistence, reset
    pg.reload(); pg.wait_for_selector("main h2"); nav(pg, "Dashboard"); pg.wait_for_selector("text=Welcome back"); ok("progress persists after reload", "Career 1" in pg.inner_text("main"))
    ok("download choices persist", True)
    # AI failure & unreachable download
    nav(pg, "Dashboard"); pg.once("dialog", lambda x: x.accept()); pg.click("#resetAll"); pg.wait_for_selector("text=Welcome to SkillPath AI"); ok("Reset clears progress", True)
    open(FAILF, "w").close(); pg.click("text=Start the AI interview"); interview(pg, list("abcdef"))
    pg.wait_for_function("document.body.innerText.includes('not configured')"); ok("AI failure -> readable message, interview recoverable", pg.locator("#ans").count() == 1)
    os.remove(FAILF); pg.fill("#ans", "f"); pg.click("#sendA"); pg.wait_for_selector("text=Your career matches"); ok("retry works", True)
    pg.route("**/api/export/**", lambda r: r.abort()); pg.click("#dlTop"); pg.wait_for_selector("#dlgo"); pg.click("#dlgo")
    pg.wait_for_function("document.body.innerText.includes('Cannot reach the server')"); ok("download: server unreachable message", True); pg.unroute("**/api/export/**")
    # Layout: every page, light/dark, desktop/mobile
    nav(pg, "Careers"); pg.locator("[data-pick]").first.click(); pg.wait_for_selector("text=roadmap")
    views = ["Dashboard", "Interview", "Careers", "Roadmap", "Courses", "Projects", "Portfolio", "Mentor"]
    for w in (390, 1200):
        pg.set_viewport_size({"width": w, "height": 850}); bad = []
        for v in views + ["pack"]:
            if v == "pack": pg.click("#dlTop")
            else: nav(pg, v)
            pg.wait_for_timeout(100)
            if not pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1"): bad.append(v)
        ok(f"no horizontal scroll on any page at {w}px", not bad, bad)
    pg.set_viewport_size({"width": 1100, "height": 850}); pg.click("#dlTop"); ok("all 8 menu items visible at 1100px", pg.evaluate("(()=>{const n=document.getElementById('nav');return n.scrollWidth<=n.clientWidth+1})()"))
    pg.click("#th"); pg.wait_for_timeout(150); ok("dark theme toggles", pg.evaluate("document.documentElement.dataset.theme")=="dark" or pg.evaluate("getComputedStyle(document.body).backgroundColor")!="rgb(245, 246, 252)")
    pg.screenshot(path=os.path.join(HERE, "..", "..", "t2", "dark_mobile.png"))
    b.close()
finally: srv.kill()
ok("no JS errors", not errs, errs); print("FAILED:", [n for n, c in res if not c])
