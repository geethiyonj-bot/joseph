from __future__ import annotations
import hashlib, json, re, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "cybertrace.db"
UPLOAD_DIR = BASE / "evidence_store"
UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(title="CYBERTRACE AI", version="0.1.0",
              description="Evidence-first cybercrime investigation prototype")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

URL_RE = re.compile(r'https?://[^\s<>"\']+', re.I)
EMAIL_RE = re.compile(r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b', re.I)
PHONE_RE = re.compile(r'(?<!\w)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\w)')
TXN_RE = re.compile(r'\b(?:UTR|UPI|TXN|REF|ORDER)[\s:#-]*[A-Z0-9-]{6,}\b', re.I)
DATE_RE = re.compile(r'\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b')

def now():
    return datetime.now(timezone.utc).isoformat()

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS cases(
          id TEXT PRIMARY KEY, title TEXT NOT NULL, complaint TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'Open', created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS evidence(
          id TEXT PRIMARY KEY, case_id TEXT NOT NULL, filename TEXT NOT NULL,
          content_type TEXT, sha256 TEXT NOT NULL, size INTEGER NOT NULL,
          extracted_text TEXT NOT NULL, created_at TEXT NOT NULL,
          FOREIGN KEY(case_id) REFERENCES cases(id));
        CREATE TABLE IF NOT EXISTS analyses(
          id TEXT PRIMARY KEY, case_id TEXT NOT NULL, result_json TEXT NOT NULL,
          created_at TEXT NOT NULL);
        """)
        count = c.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        if count == 0:
            cid = "CASE-DEMO-001"
            complaint = ("Fictional training complaint. A person reports receiving a message "
                         "claiming to be from Example Bank on 2026-12-18. The message asked the "
                         "recipient to visit https://secure-example.invalid/login and reply to "
                         "support@example.invalid. A sample UPI reference UTR: DEMO20261218001 "
                         "was included. The complainant says a payment may have been made; "
                         "the payment is not independently verified.")
            c.execute("INSERT INTO cases VALUES(?,?,?,?,?)",
                      (cid, "Example phishing complaint (fictional)", complaint, "Open", now()))
            eid = "EVD-DEMO-001"
            digest = hashlib.sha256(complaint.encode()).hexdigest()
            c.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?)",
                      (eid, cid, "fictional_complaint.txt", "text/plain", digest,
                       len(complaint.encode()), complaint, now()))

class CaseIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    complaint: str = Field(min_length=10, max_length=20000)

def rows(sql, args=()):
    with db() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]

def one(sql, args=()):
    with db() as c:
        r = c.execute(sql, args).fetchone()
        return dict(r) if r else None

@app.on_event("startup")
def startup():
    init_db()

@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE / "static" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    return {"status": "ok", "product": "CYBERTRACE AI", "mode": "local-demo"}

@app.get("/api/cases")
def list_cases():
    result = rows("SELECT id,title,status,created_at FROM cases ORDER BY created_at DESC")
    return {"cases": result}

@app.post("/api/cases")
def create_case(payload: CaseIn):
    cid = "CASE-" + uuid.uuid4().hex[:8].upper()
    with db() as c:
        c.execute("INSERT INTO cases VALUES(?,?,?,?,?)",
                  (cid, payload.title, payload.complaint, "Open", now()))
        eid = "EVD-" + uuid.uuid4().hex[:8].upper()
        raw = payload.complaint.encode()
        c.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?)",
                  (eid, cid, "complaint_text.txt", "text/plain",
                   hashlib.sha256(raw).hexdigest(), len(raw), payload.complaint, now()))
    return {"case_id": cid, "evidence_id": eid}

@app.get("/api/cases/{case_id}")
def case_detail(case_id: str):
    case = one("SELECT * FROM cases WHERE id=?", (case_id,))
    if not case:
        raise HTTPException(404, "Case not found")
    ev = rows("SELECT id,filename,content_type,sha256,size,created_at FROM evidence WHERE case_id=? ORDER BY created_at", (case_id,))
    analysis = one("SELECT result_json,created_at FROM analyses WHERE case_id=? ORDER BY created_at DESC LIMIT 1", (case_id,))
    return {"case": case, "evidence": ev,
            "analysis": json.loads(analysis["result_json"]) if analysis else None}

@app.post("/api/cases/{case_id}/evidence")
async def upload_evidence(case_id: str, file: UploadFile = File(...)):
    if not one("SELECT id FROM cases WHERE id=?", (case_id,)):
        raise HTTPException(404, "Case not found")
    allowed = {".txt", ".pdf", ".csv", ".json", ".png", ".jpg", ".jpeg", ".webp"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(400, "Allowed formats: TXT, PDF, CSV, JSON, PNG, JPG, WEBP")
    data = await file.read()
    if not data or len(data) > 12 * 1024 * 1024:
        raise HTTPException(400, "File must be between 1 byte and 12 MB")
    eid = "EVD-" + uuid.uuid4().hex[:8].upper()
    digest = hashlib.sha256(data).hexdigest()
    stored = UPLOAD_DIR / f"{eid}{suffix}"
    stored.write_bytes(data)
    extracted = ""
    if suffix in {".txt", ".csv", ".json"}:
        extracted = data.decode("utf-8", errors="replace")
    elif suffix == ".pdf":
        try:
            import fitz
            doc = fitz.open(stream=data, filetype="pdf")
            extracted = "\n".join(page.get_text() for page in doc)[:100000]
        except Exception:
            extracted = ""
    with db() as c:
        c.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?)",
                  (eid, case_id, file.filename or stored.name, file.content_type,
                   digest, len(data), extracted, now()))
    return {"evidence_id": eid, "sha256": digest,
            "text_extracted": bool(extracted),
            "note": "Image stored and hashed; OCR is not enabled in this prototype." if suffix in {".png",".jpg",".jpeg",".webp"} else "Evidence ingested."}

def unique_matches(pattern, text):
    return sorted(set(m.group(0).rstrip(".,);]") for m in pattern.finditer(text)))

def domain_of(url):
    try:
        host = (urlparse(url).hostname or "").lower()
        return host
    except Exception:
        return ""

def analyse_case(case_id: str):
    case = one("SELECT * FROM cases WHERE id=?", (case_id,))
    if not case:
        raise HTTPException(404, "Case not found")
    evs = rows("SELECT * FROM evidence WHERE case_id=? ORDER BY created_at", (case_id,))
    full_text = "\n".join([case["complaint"]] + [e["extracted_text"] for e in evs])
    urls, emails = unique_matches(URL_RE, full_text), unique_matches(EMAIL_RE, full_text)
    phones, txns = unique_matches(PHONE_RE, full_text), unique_matches(TXN_RE, full_text)
    dates = unique_matches(DATE_RE, full_text)
    indicators = []
    for kind, vals in [("url", urls), ("email", emails), ("phone_candidate", phones), ("transaction_reference", txns)]:
        for val in vals:
            indicators.append({"type": kind, "value": val,
                               "status": "unverified",
                               "source_evidence_ids": [e["id"] for e in evs],
                               "verification_note": "Extracted from supplied material; not independently verified."})
    # Cross-case matching is limited to exact shared technical indicators.
    all_cases = rows("SELECT id,title,complaint FROM cases WHERE id<>?", (case_id,))
    related = []
    current_values = {i["value"].lower() for i in indicators}
    for other in all_cases:
        other_text = other["complaint"] + "\n" + "\n".join(
            r["extracted_text"] for r in rows("SELECT extracted_text FROM evidence WHERE case_id=?", (other["id"],)))
        other_vals = set(x.lower() for x in (
            unique_matches(URL_RE, other_text) + unique_matches(EMAIL_RE, other_text) +
            unique_matches(TXN_RE, other_text)))
        shared = sorted(current_values.intersection(other_vals))
        if shared:
            related.append({"case_id": other["id"], "title": other["title"],
                            "shared_indicators": shared,
                            "interpretation": "Possible lead only; shared data does not establish common control or guilt."})
    # A URL syntax check is deliberately not a live reputation verdict.
    url_checks = []
    for u in urls:
        host = domain_of(u)
        url_checks.append({"url": u, "host": host,
                           "https": u.lower().startswith("https://"),
                           "host_is_ip": bool(re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host)),
                           "syntax_assessment": "Review manually",
                           "warning": "No DNS, certificate, registration or threat-intelligence lookup was performed."})
    timeline = []
    for d in dates:
        timeline.append({"date_text": d, "event": "Date mentioned in submitted complaint/evidence",
                         "source": "Submitted text", "status": "needs investigator confirmation"})
    if not timeline:
        timeline.append({"date_text": "Unknown", "event": "No recognisable date extracted",
                         "source": "Analysis", "status": "information gap"})
    facts = [
      {"label":"Evidence files received","value":len(evs),"classification":"observed"},
      {"label":"Extracted URLs","value":len(urls),"classification":"observed"},
      {"label":"Extracted email addresses","value":len(emails),"classification":"observed"},
      {"label":"Phone candidates","value":len(phones),"classification":"unverified"},
      {"label":"Transaction references","value":len(txns),"classification":"unverified"},
      {"label":"Possible related cases","value":len(related),"classification":"lead"}
    ]
    agents = [
      {"agent":"Observation Agent","status":"complete","finding":f"Reviewed {len(evs)} evidence item(s)."},
      {"agent":"Evidence Extraction Agent","status":"complete","finding":f"Extracted {len(indicators)} candidate indicator(s)."},
      {"agent":"Fact Separation Agent","status":"complete","finding":"Claims remain allegations unless independently corroborated."},
      {"agent":"Timeline Agent","status":"complete","finding":f"Created {len(timeline)} date-based timeline item(s)."},
      {"agent":"Identity Verification Agent","status":"limited","finding":"No identity claim is treated as verified from contact details alone."},
      {"agent":"Contradiction Agent","status":"limited","finding":"No reliable independent witness statements were supplied for contradiction testing."},
      {"agent":"Correlation Agent","status":"complete","finding":f"Found {len(related)} possible cross-case link(s) using exact indicator matches."},
      {"agent":"Threat Intelligence Agent","status":"limited","finding":"External threat-intelligence sources are not connected in this offline prototype."},
      {"agent":"Investigation Planner","status":"complete","finding":"Generated safe, authorised next-step suggestions."},
      {"agent":"Victim Protection Agent","status":"complete","finding":"Minimise exposure of personal data; assess immediate financial or account risk."},
      {"agent":"Report Auditor","status":"complete","finding":"Findings include provenance and uncertainty labels."}
    ]
    next_steps = [
      "Preserve original files and record the acquisition context, date, time and receiving officer.",
      "Confirm transaction details through authorised institutional channels; do not infer payment completion from a reference string.",
      "Verify any reported website or sender using approved threat-intelligence and official provider channels.",
      "Request missing original message headers, full URLs and relevant transaction confirmation where legally authorised.",
      "Compare related complaints only after checking indicator provenance and possible shared public infrastructure.",
      "Have an investigator review every lead before contacting a person or taking enforcement action."
    ]
    result = {
      "case_id":case_id, "generated_at":now(), "methodology":"DETECT-12",
      "executive_summary":f"Analysis processed {len(evs)} evidence item(s), extracted {len(indicators)} candidate indicator(s), and identified {len(related)} possible cross-case link(s). These are investigative leads, not findings of guilt.",
      "facts_and_counts":facts, "indicators":indicators, "url_checks":url_checks,
      "timeline":timeline, "related_cases":related, "agents":agents,
      "next_steps":next_steps,
      "verification_logic":{
        "integrity":"SHA-256 recorded at ingestion; confirms byte-level consistency only if recalculated against the preserved file.",
        "extraction":"Pattern match only; candidate indicators require manual review.",
        "corroboration":"Requires an independent source or separately acquired evidence; repeated text in one complaint is not independent corroboration.",
        "identity":"No identity is verified by a phone number, email address, display name or URL alone.",
        "attribution":"No suspect attribution or guilt determination is made."
      },
      "limitations":["No live URL visits or external threat-intelligence lookup.",
                     "No image OCR in this prototype.",
                     "Dates are extracted as text and are not automatically treated as event timestamps.",
                     "No chain-of-custody certification or forensic acquisition validation."]
    }
    aid = "AN-" + uuid.uuid4().hex[:8].upper()
    with db() as c:
        c.execute("INSERT INTO analyses VALUES(?,?,?,?)",
                  (aid, case_id, json.dumps(result), now()))
    return result

@app.post("/api/cases/{case_id}/analyse")
def run_analysis(case_id: str):
    return analyse_case(case_id)

@app.get("/api/cases/{case_id}/report")
def get_report(case_id: str):
    a = one("SELECT result_json FROM analyses WHERE case_id=? ORDER BY created_at DESC LIMIT 1", (case_id,))
    if not a:
        return analyse_case(case_id)
    return json.loads(a["result_json"])

@app.get("/api/graph")
def graph():
    cases = rows("SELECT id,title,complaint FROM cases")
    nodes, edges, index = [], [], {}
    for c in cases:
        nodes.append({"id":c["id"],"label":c["title"],"kind":"case"})
        text_blob = c["complaint"] + "\n" + "\n".join(
            r["extracted_text"] for r in rows("SELECT extracted_text FROM evidence WHERE case_id=?", (c["id"],)))
        vals = set(x.lower() for x in (unique_matches(URL_RE,text_blob)+unique_matches(EMAIL_RE,text_blob)+unique_matches(TXN_RE,text_blob)))
        for v in vals:
            index.setdefault(v, []).append(c["id"])
    for value, owners in index.items():
        if len(owners) > 1:
            iid = "IND-" + hashlib.sha1(value.encode()).hexdigest()[:8]
            nodes.append({"id":iid,"label":value,"kind":"indicator"})
            for owner in owners:
                edges.append({"source":owner,"target":iid,"label":"shared indicator"})
    return {"nodes":nodes,"edges":edges}

@app.exception_handler(Exception)
async def general_error(request, exc):
    return JSONResponse(status_code=500, content={"detail":"Unexpected server error. Check terminal logs."})

# Detailed India-jurisdiction Cybercrime Case Report Studio
from app.report_studio import router as report_studio_router
app.include_router(report_studio_router)
