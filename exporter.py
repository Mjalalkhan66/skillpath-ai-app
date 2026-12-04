"""Builds the downloadable "Learning Pack" (PDF or Word) from the learner's saved state.
Every link comes from static/resources.json or is a generated YouTube search URL; learner text is never turned into a link."""
import io, os, re, json, datetime
from pathlib import Path
from urllib.parse import quote_plus
from xml.sax.saxutils import escape

RES_PATH = Path(__file__).parent / "static" / "resources.json"
NAVY, PURPLE, BLUE, GREY = "#12163A", "#6D4AFF", "#1D4ED8", "#6B7094"
_res = None


def resources():
    global _res
    if _res is None: _res = json.loads(RES_PATH.read_text(encoding="utf-8"))
    return _res


def clean(x, n=600):
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(x if x is not None else ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


def lst(x, n=40):
    return [clean(i) for i in x[:n] if clean(i)] if isinstance(x, list) else []


def yt_search(q): return "https://www.youtube.com/results?search_query=" + quote_plus(clean(q, 120))


CERT = {"free": "Free certificate/badge available", "paid": "Free to learn; certificate costs extra",
        "none": "Free to learn; no certificate", "check": "Free to learn; check the site for certificate options"}


def course_item(c, checked):
    detail = c["desc"] + " " + CERT.get(c["cert"], "") + "." + ((" " + c["note"]) if c.get("note") else "")
    if c.get("v"): detail += " [checked " + checked + "]"
    return {"runs": [("a", c["title"], c["url"]), ("g", f"  {c['platform']} · {c['level']} · {c['duration']}")],
            "sub": [[("t", detail)], [("a", c["url"], c["url"])]]}


def video_item(v, checked):
    kind = {"channel": "Channel", "video": "Video", "playlist": "Playlist"}.get(v["kind"], "Video")
    sub = [[("t", v["desc"] + (" [checked " + checked + "]" if v.get("v") else ""))], [("a", v["url"], v["url"])]]
    return {"runs": [("a", v["title"], v["url"]), ("g", "  YouTube " + kind)], "sub": sub}


def build_model(state, include=None):
    """Returns {title, subtitle, meta, sections:[{h, blocks:[{t:'p'|'h3'|'li', ...}]}], notes}."""
    inc = {k: True for k in ("roadmap", "courses", "videos", "projects", "portfolio")}
    if isinstance(include, dict): inc.update({k: bool(v) for k, v in include.items() if k in inc})
    state = state if isinstance(state, dict) else {}
    res = resources(); checked = res["checked"]; labels = res["subjects"]
    profile = state.get("profile") if isinstance(state.get("profile"), dict) else {}
    career = state.get("career") if isinstance(state.get("career"), dict) else {}
    careers = [c for c in state.get("careers", []) if isinstance(c, dict)] if isinstance(state.get("careers"), list) else []
    rm = state.get("rm") if isinstance(state.get("rm"), dict) else {}
    stages = [s for s in rm.get("stages", []) if isinstance(s, dict)] if isinstance(rm.get("stages"), list) else []
    if not career and not careers:
        raise ValueError("Complete the AI interview first, then download your pack.")

    def valid(subs): return [s for s in lst(subs, 12) if s in labels]
    cur_subs = valid(career.get("subjects")) if career else []
    if not cur_subs: cur_subs = list(dict.fromkeys(s for c in careers for s in valid(c.get("subjects"))))

    def resource_blocks(subs):
        b = []
        if inc["courses"]:
            cs = [c for c in res["courses"] if c["subject"] in subs]
            if cs:
                b.append({"t": "h3", "text": "Free courses"})
                b += [dict(course_item(c, checked), t="li") for c in cs]
        if inc["videos"]:
            vs = [v for v in res["videos"] if any(s in subs for s in v["subjects"])]
            if vs:
                b.append({"t": "h3", "text": "YouTube channels and videos"})
                b += [dict(video_item(v, checked), t="li") for v in vs]
        return b

    title = clean(career.get("title")) or "Your recommended careers"
    meta = []
    for k, lab in (("level", "Level"), ("hoursPerDay", "Study time per day"), ("style", "Learning style")):
        if profile.get(k): meta.append((lab, clean(profile[k], 80) + (" hours" if k == "hoursPerDay" and str(profile[k]).replace(".", "").isdigit() else "")))
    if lst(profile.get("interests"), 8): meta.append(("Interests", ", ".join(lst(profile["interests"], 8))))
    secs = []
    intro = []
    if profile.get("summary"): intro.append({"t": "p", "runs": [("t", clean(profile["summary"], 800))]})
    if career.get("overview"): intro.append({"t": "p", "runs": [("b", "About this career: "), ("t", clean(career["overview"], 800))]})
    if career.get("why"): intro.append({"t": "p", "runs": [("b", "Why it fits you: "), ("t", clean(career["why"], 800))]})
    for k, lab in (("skills", "Key skills"), ("languages", "Languages"), ("tools", "Tools")):
        if lst(career.get(k)): intro.append({"t": "p", "runs": [("b", lab + ": "), ("t", ", ".join(lst(career[k])))]})
    if career.get("duration"): intro.append({"t": "p", "runs": [("b", "Typical learning time: "), ("t", clean(career["duration"], 80))]})
    if intro: secs.append({"h": "Your profile", "blocks": intro})

    if not career and careers:
        secs.append({"h": "Recommended careers", "blocks": [{"t": "li", "runs": [("b", clean(c.get("title"))), ("t", " - " + clean(c.get("overview"), 300))]} for c in careers[:6]]})

    if inc["roadmap"] and stages:
        for i, s in enumerate(stages[:12]):
            subs = valid([s.get("subject")]) or cur_subs
            b = [{"t": "p", "runs": [("g", f"Estimated time: {clean(s.get('duration'), 60) or 'flexible'}   |   Prerequisites: {clean(s.get('prerequisites'), 200) or 'none'}")]}]
            if lst(s.get("objectives")): b += [{"t": "h3", "text": "Learning objectives"}] + [{"t": "li", "runs": [("t", o)]} for o in lst(s["objectives"], 8)]
            topics = lst(s.get("topics"), 15)
            if topics:
                b.append({"t": "h3", "text": "Topics (open the link to find a video)"})
                for tix, tp in enumerate(topics):
                    done = isinstance(state.get("done"), dict) and state["done"].get(f"s{i}t{tix}")
                    b.append({"t": "li", "runs": [("t", ("[x] " if done else "[ ] ") + tp + "  "), ("a", "YouTube search", yt_search(tp + " tutorial"))]})
            b += resource_blocks(subs)
            if lst(s.get("exercises")): b += [{"t": "h3", "text": "Practice exercises"}] + [{"t": "li", "runs": [("t", e)]} for e in lst(s["exercises"], 6)]
            secs.append({"h": f"Stage {i + 1}: {clean(s.get('name'), 120) or 'Stage'}", "blocks": b})
    elif inc["courses"] or inc["videos"]:
        for sub in cur_subs:
            b = resource_blocks([sub])
            if b: secs.append({"h": labels[sub], "blocks": b})

    projs = [p for p in state.get("proj", []) if isinstance(p, dict)] if isinstance(state.get("proj"), list) else []
    if inc["projects"] and projs:
        b = []
        for p in projs[:8]:
            b.append({"t": "h3", "text": f"{clean(p.get('title'), 120)} ({clean(p.get('difficulty'), 30)})"})
            b.append({"t": "p", "runs": [("t", clean(p.get("description"), 500))]})
            steps = lst(p.get("steps"), 8)
            b += [{"t": "li", "runs": [("t", f"{n + 1}. {x}")]} for n, x in enumerate(steps)]
            for k, lab in (("datasets", "Datasets"), ("github", "GitHub tip"), ("tips", "Portfolio tip")):
                if p.get(k): b.append({"t": "p", "runs": [("b", lab + ": "), ("t", clean(p[k], 300))]})
            b.append({"t": "p", "runs": [("a", "Find tutorials on YouTube", yt_search(clean(p.get("title"), 80) + " project tutorial"))]})
        secs.append({"h": "Recommended projects", "blocks": b})

    if inc["portfolio"]:
        pf = state.get("pf") if isinstance(state.get("pf"), dict) else {}
        items = ["Personal introduction", "Skills & technologies", "Completed projects", "GitHub profile", "README files written", "Certificates", "Education", "Resume", "Contact information", "Personal website"]
        secs.append({"h": "Portfolio checklist", "blocks": [{"t": "li", "runs": [("t", ("[x] " if pf.get(x) else "[ ] ") + x)]} for x in items] + [
            {"t": "p", "runs": [("a", "GitHub Skills (free)", "https://skills.github.com/"), ("g", "   |   "), ("a", "Pro Git book (free)", "https://git-scm.com/book/en/v2")]}]})

    notes = ["Everything listed here is free to learn. Some platforms charge for certificates or offer extra paid content; each entry says what applies.",
             f"Links marked [checked] were verified on {checked}. Other links are official course or channel pages that were not re-checked; if one has moved, search for the course name.",
             "YouTube search links open live search results for the topic, so they stay valid even when individual videos change."]
    return {"title": "Your SkillPath Learning Pack", "subtitle": title, "date": datetime.date.today().strftime("%d %B %Y"), "meta": meta, "sections": secs, "notes": notes}


# ----------------------------------------------------------------------------- PDF
_fonts = False


def _pdf_fonts():
    global _fonts
    if _fonts: return
    import reportlab
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    d = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    for n, f in (("Vera", "Vera.ttf"), ("VeraBd", "VeraBd.ttf"), ("VeraIt", "VeraIt.ttf"), ("VeraBI", "VeraBI.ttf")):
        pdfmetrics.registerFont(TTFont(n, os.path.join(d, f)))
    pdfmetrics.registerFontFamily("Vera", normal="Vera", bold="VeraBd", italic="VeraIt", boldItalic="VeraBI")
    _fonts = True


def _p(s):  # characters this PDF font cannot draw become "?"
    return s.encode("cp1252", "replace").decode("cp1252")


def make_pdf(model):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
    _pdf_fonts()
    st = lambda n, **k: ParagraphStyle(n, fontName=k.pop("fontName", "Vera"), **k)
    body = st("b", fontSize=9.5, leading=13.5, textColor=colors.HexColor(NAVY), spaceAfter=3)
    h1 = st("h1", fontName="VeraBd", fontSize=15, leading=19, textColor=colors.HexColor(PURPLE), spaceBefore=14, spaceAfter=6)
    h3 = st("h3", fontName="VeraBd", fontSize=10.5, leading=14, textColor=colors.HexColor(NAVY), spaceBefore=7, spaceAfter=3)
    li = st("li", fontSize=9.5, leading=13.5, textColor=colors.HexColor(NAVY), leftIndent=14, bulletIndent=3, spaceAfter=1)
    sub = st("sub", fontSize=8.5, leading=11.5, textColor=colors.HexColor(NAVY), leftIndent=14, spaceAfter=1)

    def mk(runs):
        out = []
        for r in runs:
            k, t = r[0], _p(escape(r[1]))
            if k == "b": out.append(f"<b>{t}</b>")
            elif k == "g": out.append(f'<font color="{GREY}" size="8">{t}</font>')
            elif k == "a": out.append(f'<a href="{escape(r[2], {chr(34): "&quot;"})}" color="{BLUE}"><u>{t}</u></a>')
            else: out.append(t)
        return "".join(out)

    story = []
    cover = Table([[Paragraph("SkillPath AI", st("c0", fontName="VeraBd", fontSize=10, textColor=colors.HexColor("#A5B4FC")))],
                   [Paragraph(_p(escape(model["title"])), st("c1", fontName="VeraBd", fontSize=22, leading=27, textColor=colors.white))],
                   [Paragraph(_p(escape(model["subtitle"])), st("c2", fontSize=13, leading=17, textColor=colors.HexColor("#C7D2FE")))],
                   [Paragraph("Prepared " + model["date"], st("c3", fontSize=8.5, textColor=colors.HexColor("#A5B4FC")))]], colWidths=[174 * mm])
    cover.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(NAVY)), ("LEFTPADDING", (0, 0), (-1, -1), 14), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [cover, Spacer(1, 10)]
    if model["meta"]:
        t = Table([[Paragraph(f"<b>{_p(escape(a))}</b>", body), Paragraph(_p(escape(b)), body)] for a, b in model["meta"]], colWidths=[45 * mm, 129 * mm])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E3E5F3")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story += [t, Spacer(1, 4)]
    for sec in model["sections"]:
        head = Paragraph(_p(escape(sec["h"])), h1); first = True
        for b in sec["blocks"]:
            if b["t"] == "h3": f = Paragraph(_p(escape(b["text"])), h3)
            elif b["t"] == "p": f = Paragraph(mk(b["runs"]), body)
            else:
                items = [Paragraph(mk(b["runs"]), li, bulletText="•")] + [Paragraph(mk(s), sub) for s in b.get("sub", []) if s]
                f = KeepTogether(items)
            if first: story.append(KeepTogether([head, f])); first = False
            else: story.append(f)
        if first: story.append(head)
    story += [Spacer(1, 10), Paragraph("Notes", h3)] + [Paragraph(_p(escape(n)), li, bulletText="•") for n in model["notes"]]

    def foot(c, d):
        c.saveState(); c.setFont("Vera", 7.5); c.setFillColor(colors.HexColor(GREY))
        c.drawString(18 * mm, 10 * mm, "SkillPath AI - Learning Pack"); c.drawRightString(192 * mm, 10 * mm, f"Page {d.page}"); c.restoreState()
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                      title=_p(model["title"]), author="SkillPath AI").build(story, onFirstPage=foot, onLaterPages=foot)
    return buf.getvalue()


# ----------------------------------------------------------------------------- DOCX
def make_docx(model):
    from docx import Document
    from docx.shared import Pt, RGBColor, Mm
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    hexrgb = lambda h: RGBColor.from_string(h.lstrip("#"))
    doc = Document()
    sec = doc.sections[0]; sec.page_width, sec.page_height = Mm(210), Mm(297)
    for a in ("left_margin", "right_margin"): setattr(sec, a, Mm(20))
    sec.top_margin = sec.bottom_margin = Mm(18)
    n = doc.styles["Normal"]; n.font.name = "Calibri"; n.font.size = Pt(10.5); n.font.color.rgb = hexrgb(NAVY)
    n.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    for name, size, color in (("Heading 1", 16, PURPLE), ("Heading 2", 12, NAVY)):
        s = doc.styles[name]; s.font.name = "Calibri"; s.font.size = Pt(size); s.font.bold = True; s.font.color.rgb = hexrgb(color)
        s.element.rPr.rFonts.set(qn("w:ascii"), "Calibri"); s.element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    doc.core_properties.title = clean(model["title"]); doc.core_properties.author = "SkillPath AI"

    def link(par, text, url, size=None):
        rid = par.part.relate_to(url, RT.HYPERLINK, is_external=True)
        h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid)
        r = OxmlElement("w:r"); pr = OxmlElement("w:rPr")
        c = OxmlElement("w:color"); c.set(qn("w:val"), BLUE.lstrip("#")); pr.append(c)
        if size:
            sz = OxmlElement("w:sz"); sz.set(qn("w:val"), str(int(size * 2))); pr.append(sz)
        u = OxmlElement("w:u"); u.set(qn("w:val"), "single"); pr.append(u)
        r.append(pr); t = OxmlElement("w:t"); t.text = text; t.set(qn("xml:space"), "preserve"); r.append(t); h.append(r); par._p.append(h)

    def fill(par, runs):
        for r in runs:
            k = r[0]
            if k == "a": link(par, r[1], r[2], 8.5 if r[1] == r[2] else None)
            else:
                x = par.add_run(r[1])
                if k == "b": x.bold = True
                if k == "g": x.font.size = Pt(8.5); x.font.color.rgb = hexrgb(GREY)

    banner = doc.add_table(rows=1, cols=1); cell = banner.rows[0].cells[0]
    tcPr = cell._tc.get_or_add_tcPr(); shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), NAVY.lstrip("#")); tcPr.append(shd)
    p = cell.paragraphs[0]; r = p.add_run("SkillPath AI"); r.font.size = Pt(10); r.bold = True; r.font.color.rgb = hexrgb("#A5B4FC")
    p = cell.add_paragraph(); r = p.add_run(model["title"]); r.font.size = Pt(24); r.bold = True; r.font.color.rgb = RGBColor(255, 255, 255)
    p = cell.add_paragraph(); r = p.add_run(model["subtitle"]); r.font.size = Pt(14); r.font.color.rgb = hexrgb("#C7D2FE")
    p = cell.add_paragraph(); r = p.add_run("Prepared " + model["date"]); r.font.size = Pt(9); r.font.color.rgb = hexrgb("#A5B4FC")
    doc.add_paragraph()
    for a, b in model["meta"]:
        p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(1); p.add_run(a + ": ").bold = True; p.add_run(b)
    for s in model["sections"]:
        doc.add_heading(s["h"], level=1)
        for b in s["blocks"]:
            if b["t"] == "h3": doc.add_heading(b["text"], level=2)
            elif b["t"] == "p": fill(doc.add_paragraph(), b["runs"])
            else:
                p = doc.add_paragraph(style="List Bullet"); p.paragraph_format.space_after = Pt(1); fill(p, b["runs"])
                for sub in b.get("sub", []):
                    if sub:
                        q = doc.add_paragraph(); q.paragraph_format.left_indent = Mm(11); q.paragraph_format.space_after = Pt(1); fill(q, sub)
    doc.add_heading("Notes", level=1)
    for t in model["notes"]: doc.add_paragraph(t, style="List Bullet")
    buf = io.BytesIO(); doc.save(buf); return buf.getvalue()


def make(fmt, state, include=None):
    model = build_model(state, include)
    return make_pdf(model) if fmt == "pdf" else make_docx(model)
