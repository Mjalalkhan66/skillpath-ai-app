"""Stand-in for main.py used by the browser tests: same API, canned AI answers, REAL exporter."""
import json, os, sys, http.server
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, ".."); STATIC = os.path.join(ROOT, "static")
sys.path.insert(0, ROOT)
import exporter
def ai_json(p):
    if "Analyze this learner" in p:
        return {"profile": {"name": "Sam", "summary": "Math-minded beginner into AI.", "level": "beginner", "hoursPerDay": 2, "style": "projects", "interests": ["AI"]},
                "careers": [{"title": f"Career {i}", "overview": "ov", "why": "because", "skills": ["a", "b"], "prerequisites": "none", "languages": ["Python"], "tools": ["Jupyter"], "difficulty": "Medium", "duration": "6 months", "progression": "Junior > Senior", "subjects": ["python", "math", "ml"] if i != 1 else ["security", "cs", "tools"]} for i in range(4)]}
    if "learning roadmap" in p:
        return {"stages": [{"name": f"Stage {i}", "subject": s, "duration": "4 weeks", "prerequisites": "none", "objectives": ["o1", "o2"], "topics": ["Topic A", "Topic B", "Topic C"], "exercises": ["e1"]} for i, s in enumerate(["python", "math", "data", "ml"])]}
    if "Recommend 6 projects" in p:
        return {"projects": [{"title": f"Proj {i}", "description": "d", "difficulty": "Beginner", "skills": ["s"], "tools": ["t"], "steps": ["1", "2"], "datasets": "x", "output": "y", "github": "g", "tips": "t"} for i in range(6)]}
    if "portfolio description" in p: return {"description": "Great desc.", "readme": "# README"}
    return {}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/api/health": return self.send(200, {"ok": True, "build": 4})
        f = self.path.split("?")[0]; f = "/index.html" if f == "/" else f
        try: d = open(STATIC + f, "rb").read()
        except Exception: return self.send(404, {"detail": "nf"})
        ct = "text/html" if f.endswith("html") else "application/json" if f.endswith("json") else "application/javascript"
        self.send_response(200); self.send_header("Content-Type", ct); self.end_headers(); self.wfile.write(d)
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or "{}")
        if self.path == "/api/ai":
            if os.path.exists(os.path.join(HERE, "FAIL")): return self.send(503, {"detail": "AI is not configured: set LLM_API_KEY in the .env file (see README)."})
            if b.get("json_mode"): return self.send(200, {"json": ai_json(b["messages"][-1]["content"])})
            return self.send(200, {"text": "Next learn NumPy and Pandas."})
        if self.path.startswith("/api/export/"):
            fmt = self.path.rsplit("/", 1)[1]
            if fmt not in ("pdf", "docx"): return self.send(404, {"detail": "Unknown format."})
            try: data = exporter.make(fmt, b.get("state", {}), b.get("include", {}))
            except ValueError as e: return self.send(400, {"detail": str(e)})
            self.send_response(200); self.send_header("Content-Type", "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            self.send_header("Content-Disposition", f'attachment; filename="SkillPath-Learning-Pack.{fmt}"'); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data); return
        self.send(404, {})
http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
