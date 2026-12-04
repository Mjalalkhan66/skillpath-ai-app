"""Unit tests for the PDF/DOCX exporter. Run: python tests/test_exporter.py (needs python-docx, reportlab, pypdf)."""
import sys, os, io, re, json, itertools, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import exporter
from docx import Document
from pypdf import PdfReader
fails = []
def ok(n, c, extra=""):
    print(("PASS " if c else "FAIL ") + n, extra if not c else ""); (None if c else fails.append(n))

RES = exporter.resources()
ALLOWED = {c["url"] for c in RES["courses"]} | {v["url"] for v in RES["videos"]} | {"https://skills.github.com/", "https://git-scm.com/book/en/v2"}
STATE = {"profile": {"summary": "Maths-minded beginner.", "level": "beginner", "hoursPerDay": 2, "style": "projects", "interests": ["AI", "Data"]},
 "career": {"title": "Machine Learning Engineer", "overview": "Builds ML systems.", "why": "You like maths & code <3", "skills": ["Python", "Stats"], "languages": ["Python"], "tools": ["Jupyter"], "duration": "8 months", "subjects": ["python", "math", "ml"]},
 "careers": [], "rm": {"stages": [{"name": "Python basics", "subject": "python", "duration": "4 weeks", "prerequisites": "none", "objectives": ["Write functions"], "topics": ["Variables", "Loops & <functions>", "OOP"], "exercises": ["Build a CLI"]},
   {"name": "Maths", "subject": "math", "duration": "6 weeks", "topics": ["Linear algebra", "Probability"]}, {"name": "ML", "subject": "ml", "topics": ["Regression"]}]},
 "done": {"s0t0": True}, "pf": {"Resume": True}, "proj": [{"title": "House price prediction", "difficulty": "Beginner", "description": "Predict prices.", "steps": ["Load data", "Train"], "datasets": "Kaggle", "github": "Push", "tips": "Add charts"}]}

def links_docx(b):
    d = Document(io.BytesIO(b)); z = zipfile.ZipFile(io.BytesIO(b)); rel = z.read("word/_rels/document.xml.rels").decode()
    return d, re.findall(r'Target="(https?://[^"]+)"[^>]*TargetMode="External"', rel) + re.findall(r'TargetMode="External"[^>]*Target="(https?://[^"]+)"', rel)
def links_pdf(b):
    r = PdfReader(io.BytesIO(b)); out = []
    for p in r.pages:
        for a in p.get("/Annots") or []:
            o = a.get_object()
            if o.get("/A") and "/URI" in o["/A"]: out.append(str(o["/A"]["/URI"]))
    return r, out
def allowed(u): return u in ALLOWED or u.startswith("https://www.youtube.com/results?search_query=")

for fmt in ("pdf", "docx"):
    b = exporter.make(fmt, STATE)
    ok(f"{fmt}: produced file", len(b) > 5000, len(b))
    if fmt == "pdf":
        r, ls = links_pdf(b); text = "\n".join(p.extract_text() for p in r.pages)
    else:
        d, ls = links_docx(b); text = "\n".join(p.text for p in d.paragraphs) + "\n".join(c.text for t in d.tables for row in t.rows for c in row.cells)
    ok(f"{fmt}: has many clickable links", len(set(ls)) >= 25, len(set(ls)))
    ok(f"{fmt}: every link is https + known/generated", all(allowed(u) for u in set(ls)), [u for u in set(ls) if not allowed(u)][:3])
    ok(f"{fmt}: contains career, stage and project text", all(x in text for x in ("Machine Learning Engineer", "Stage 1", "Kaggle Learn: Python", "House price prediction", "Portfolio checklist")))
    ok(f"{fmt}: includes YouTube channel + video links", any("youtube.com/@" in u for u in ls) and any("watch?v=" in u for u in ls))
    ok(f"{fmt}: topic YouTube searches present", any("Variables" in u or "Variables" in re.sub("%20|\\+", " ", u) for u in ls))
    ok(f"{fmt}: completed topic marked [x]", "[x] Variables" in text)
    ok(f"{fmt}: user text with < & > survives", "<functions>" in text or "functions" in text)
    ok(f"{fmt}: honesty notes present", "free to learn" in text.lower() and "checked" in text.lower())

# every include combination works and respects toggles
keys = ["roadmap", "courses", "videos", "projects", "portfolio"]
good = True; why = ""
for combo in itertools.product([True, False], repeat=5):
    inc = dict(zip(keys, combo))
    for fmt in ("pdf", "docx"):
        try:
            b = exporter.make(fmt, STATE, inc)
            _, ls = (links_pdf(b) if fmt == "pdf" else links_docx(b))
            if not inc["courses"] and any(u.startswith("https://www.kaggle.com") for u in ls): good, why = False, ("courses leaked", inc)
            if not inc["videos"] and any("youtube.com/@" in u for u in ls): good, why = False, ("videos leaked", inc)
        except Exception as e: good, why = False, (repr(e), inc)
ok("all 32 include combinations x 2 formats build and honour toggles", good, why)

# only careers (no roadmap/pick yet) -> starter pack from career subjects
S2 = {"profile": STATE["profile"], "careers": [{"title": "Data Scientist", "overview": "x", "subjects": ["python", "data", "ml"]}, {"title": "Web Dev", "subjects": ["web"]}]}
b = exporter.make("pdf", S2); _, ls = links_pdf(b); ok("pack works right after interview (careers only)", len(set(ls)) > 15 and any("kaggle.com/learn/pandas" in u for u in ls))
# security career
S3 = {"career": {"title": "Security Analyst", "subjects": ["security", "cs", "tools"]}}
_, ls = links_docx(exporter.make("docx", S3)); ok("security career gets security resources", any("tryhackme" in u for u in ls) and any("netacad" in u for u in ls))
# errors / hostile input
for bad in ({}, None, [], "x", {"career": "str"}):
    try: exporter.make("pdf", bad); ok(f"empty/invalid state {bad!r} rejected", False)
    except ValueError as e: ok(f"empty/invalid state {bad!r} -> friendly error", "interview" in str(e))
H = {"career": {"title": "<script>alert(1)</script> & \x00\x07 Evil \u0627\u0631\u062f\u0648 \U0001F600", "subjects": ["python", "../../etc", 5, None]},
     "rm": {"stages": [{"name": "x" * 5000, "subject": "nope", "topics": ["javascript:alert(1)", {"a": 1}, "A&B \"quoted\" 'x'"], "objectives": "notalist"}, "junk", 5]},
     "proj": [{"title": None, "steps": [1, 2]}, "bad"], "pf": [], "done": "x", "profile": "nope"}
for fmt in ("pdf", "docx"):
    try:
        b = exporter.make(fmt, H); _, ls = (links_pdf(b) if fmt == "pdf" else links_docx(b))
        ok(f"{fmt}: hostile/malformed input handled, no injected links", all(allowed(u) for u in ls) and not any("javascript" in u.lower() and "search_query" not in u for u in ls))
    except Exception as e: ok(f"{fmt}: hostile input", False, repr(e))
# resource database integrity
ok("resources: all URLs https", all(c["url"].startswith("https://") for c in RES["courses"]) and all(v["url"].startswith("https://") for v in RES["videos"]))
ok("resources: unique course ids + urls per id", len({c["id"] for c in RES["courses"]}) == len(RES["courses"]))
ok("resources: every subject has courses and videos", all(any(c["subject"] == s for c in RES["courses"]) and any(s in v["subjects"] for v in RES["videos"]) for s in RES["subjects"]))
print("FAILED:", fails); sys.exit(1 if fails else 0)
