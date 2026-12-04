"""SkillPath AI backend: keeps the LLM API key private and serves the frontend. No accounts, no database.
Run: uvicorn main:app --reload"""
import os, re, json, time
from pathlib import Path
from collections import defaultdict
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).parent
if (BASE / ".env").exists():  # load KEY=VALUE lines from .env (real environment variables win)
    for line in (BASE / ".env").read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

app = FastAPI(title="SkillPath AI")
hits = defaultdict(list)

def limit(ip, n=int(os.getenv("RATE_LIMIT", "40"))):  # n AI calls per 10 minutes per visitor IP
    now = time.time(); hits[ip] = [t for t in hits[ip] if now - t < 600]
    if len(hits[ip]) >= n: raise HTTPException(429, "Too many AI requests. Please wait a few minutes.")
    hits[ip].append(now)

async def llm(messages, as_json=False):
    key = os.getenv("LLM_API_KEY")
    if not key or key.startswith("PASTE_"): raise HTTPException(503, "AI is not configured: set LLM_API_KEY in the .env file (see README).")
    payload = {"model": os.getenv("LLM_MODEL", "llama-3.3-70b-versatile"), "messages": messages}
    if as_json: payload["response_format"] = {"type": "json_object"}
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1") + "/chat/completions",
                             headers={"Authorization": "Bearer " + key}, json=payload)
    except httpx.HTTPError: raise HTTPException(502, "Could not reach the AI service.")
    if r.status_code != 200: raise HTTPException(502, f"AI service error ({r.status_code}). Check LLM_API_KEY, LLM_BASE_URL and LLM_MODEL.")
    return r.json()["choices"][0]["message"]["content"]

class Msgs(BaseModel): messages: list[dict]; json_mode: bool = False

@app.post("/api/ai")
async def ai(b: Msgs, request: Request):
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()) or (request.client.host if request.client else "?")
    limit(ip)
    msgs = [{"role": m.get("role") if m.get("role") in ("user", "assistant", "system") else "user", "content": str(m.get("content", ""))[:8000]} for m in b.messages[-20:]]
    text = await llm(msgs, b.json_mode)
    if b.json_mode:
        try: return {"json": json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip()).strip())}
        except ValueError: raise HTTPException(502, "AI returned invalid JSON. Please retry.")
    return {"text": text}

class ExportReq(BaseModel): state: dict = {}; include: dict = {}

@app.post("/api/export/{fmt}")
def export(fmt: str, b: ExportReq):
    if fmt not in ("pdf", "docx"): raise HTTPException(404, "Unknown format.")
    if len(json.dumps(b.state)) > 600_000: raise HTTPException(413, "Data too large.")
    try:
        import exporter  # needs python-docx and reportlab
        data = exporter.make(fmt, b.state, b.include)
    except ImportError: raise HTTPException(503, "Export libraries missing. Run: pip install -r requirements.txt")
    except ValueError as e: raise HTTPException(400, str(e))
    mime = "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content=data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="SkillPath-Learning-Pack.{fmt}"'})

@app.get("/api/health")
def health(): return {"ok": True, "build": 4}

@app.middleware("http")
async def no_cache(request, call_next):  # always serve the newest frontend files
    r = await call_next(request)
    if not request.url.path.startswith("/api"): r.headers["Cache-Control"] = "no-store"
    return r

app.mount("/", StaticFiles(directory=str(BASE / "static"), html=True), name="static")
