from __future__ import annotations
import io, json, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "cybertrace.db"
router = APIRouter(prefix="/api/report-studio", tags=["Case Report Studio"])


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


# Curated starter library, not an exhaustive legal database. Review the current
# official text and amendments before operational use.
LAW_LIBRARY: dict[str, dict[str, Any]] = {
    "IT_ACT_66": {
        "law_id": "IT_ACT_66", "act": "Information Technology Act, 2000", "section": "66",
        "title": "Computer related offences", "subject": "Dishonest or fraudulent acts covered by section 43",
        "punishment": "Imprisonment up to 3 years, or fine up to INR 5 lakh, or both.",
        "ingredients": ["An act described in section 43", "The act was done dishonestly or fraudulently"],
        "source_url": "https://www.indiacode.nic.in/bitstream/123456789/13116/1/it_act_2000_updated.pdf",
        "source_note": "Verify the exact subsection, facts, current amendments and applicable adjudication provisions."
    },
    "IT_ACT_66C": {
        "law_id": "IT_ACT_66C", "act": "Information Technology Act, 2000", "section": "66C",
        "title": "Punishment for identity theft", "subject": "Fraudulent or dishonest use of another person's electronic signature, password or unique identification feature",
        "punishment": "Imprisonment up to 3 years and fine up to INR 1 lakh.",
        "ingredients": ["Use of another person's electronic signature, password or unique identification feature", "Fraudulent or dishonest use"],
        "source_url": "https://www.indiacode.nic.in/bitstream/123456789/13116/1/it_act_2000_updated.pdf",
        "source_note": "Do not infer identity or unauthorised use from a display name, phone number or email address alone."
    },
    "IT_ACT_66D": {
        "law_id": "IT_ACT_66D", "act": "Information Technology Act, 2000", "section": "66D",
        "title": "Cheating by personation using computer resource", "subject": "Cheating by personation through a communication device or computer resource",
        "punishment": "Imprisonment up to 3 years and fine up to INR 1 lakh.",
        "ingredients": ["Cheating", "Personation", "Use of a communication device or computer resource"],
        "source_url": "https://www.indiacode.nic.in/bitstream/123456789/13116/1/it_act_2000_updated.pdf",
        "source_note": "Assess the elements of cheating and personation; a false message alone may not establish the offence."
    },
    "IT_ACT_66E": {
        "law_id": "IT_ACT_66E", "act": "Information Technology Act, 2000", "section": "66E",
        "title": "Violation of privacy", "subject": "Specified capture, publication or transmission of an image of a person's private area without consent in circumstances violating privacy",
        "punishment": "Imprisonment up to 3 years, or fine up to INR 2 lakh, or both.",
        "ingredients": ["Image of a statutory private area", "Capture, publication or transmission", "Absence of consent", "Circumstances violating privacy", "Required mental element"],
        "source_url": "https://www.indiacode.nic.in/bitstream/123456789/13116/1/it_act_2000_updated.pdf",
        "source_note": "Sensitive evidence must be access-restricted and handled with victim-protection safeguards."
    },
    "BNS_318_2": {
        "law_id": "BNS_318_2", "act": "Bharatiya Nyaya Sanhita, 2023", "section": "318(2)",
        "title": "Cheating", "subject": "Cheating where the case does not fall under the aggravated property-delivery provision",
        "punishment": "Imprisonment up to 3 years, or fine, or both.",
        "ingredients": ["Deception", "Fraudulent or dishonest inducement, or intentional inducement causing/likely to cause legally described harm"],
        "source_url": "https://www.indiacode.nic.in/indiacode/handle/123456789/20062",
        "source_note": "Select the precise subsection only after reviewing the complete statutory text and facts."
    },
    "BNS_318_4": {
        "law_id": "BNS_318_4", "act": "Bharatiya Nyaya Sanhita, 2023", "section": "318(4)",
        "title": "Cheating and dishonestly inducing delivery of property", "subject": "Cheating that dishonestly induces delivery of property or specified alteration/destruction of valuable security",
        "punishment": "Imprisonment up to 7 years and fine.",
        "ingredients": ["Cheating/deception", "Dishonest inducement", "Delivery of property or statutory specified act", "Causal connection between deception and inducement"],
        "source_url": "https://www.indiacode.nic.in/indiacode/handle/123456789/20062",
        "source_note": "Do not use merely because money was lost; the statutory ingredients and dishonest intention must be assessed."
    },
    "BNS_319": {
        "law_id": "BNS_319", "act": "Bharatiya Nyaya Sanhita, 2023", "section": "319",
        "title": "Cheating by personation", "subject": "Cheating by pretending to be another person or knowingly substituting/representing identity",
        "punishment": "Imprisonment up to 5 years, or fine, or both.",
        "ingredients": ["Cheating", "Pretending to be another person or statutory form of personation"],
        "source_url": "https://www.indiacode.nic.in/indiacode/handle/123456789/20062",
        "source_note": "Review possible overlap with IT Act section 66D; do not mechanically add punishments."
    }
}

class Party(BaseModel):
    role: str = Field(description="Complainant, victim, witness, account holder, suspected person etc.")
    display_name: str = "REDACTED"
    identifier_masked: str | None = None
    verification_status: Literal["not_checked", "unverified", "verified", "disputed"] = "not_checked"
    notes: str | None = None

class Finding(BaseModel):
    finding_id: str = Field(default_factory=lambda: "F-" + uuid.uuid4().hex[:8].upper())
    title: str
    description: str
    classification: Literal["observed", "reported", "inferred", "corroborated", "disputed", "unknown"]
    evidence_ids: list[str] = []
    method: str | None = None
    confidence_label: Literal["not_assessed", "low", "medium", "high"] = "not_assessed"
    limitations: list[str] = []

class LegalAssessment(BaseModel):
    law_id: str
    assessment_status: Literal["potentially_applicable", "insufficient_information", "not_supported", "legal_review_required"]
    ingredient_assessments: list[dict[str, Any]] = []
    supporting_evidence_ids: list[str] = []
    contrary_evidence_ids: list[str] = []
    missing_information: list[str] = []
    reviewer_notes: str | None = None
    reviewed_by: str | None = None
    reviewed_at: str | None = None

class ReportDraft(BaseModel):
    report_title: str = "Detailed Cybercrime Investigation Support Report"
    jurisdiction: str = "India"
    state: str = "Tamil Nadu"
    district: str | None = None
    police_station: str | None = None
    fir_or_complaint_reference: str | None = None
    investigating_officer: str | None = None
    incident_date_start: str | None = None
    incident_date_end: str | None = None
    report_classification: Literal["public_demo", "restricted", "confidential"] = "restricted"
    complaint_summary: str = ""
    incident_narrative: str = ""
    parties: list[Party] = []
    findings: list[Finding] = []
    technical_examinations: list[dict[str, Any]] = []
    custody_events: list[dict[str, Any]] = []
    electronic_record_certificate_status: Literal["not_assessed", "required_review", "prepared_by_authorised_person", "not_applicable"] = "not_assessed"
    witness_and_sources: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []
    relationships: list[dict[str, Any]] = []
    contradictions: list[dict[str, Any]] = []
    investigation_gaps: list[str] = []
    legal_assessments: list[LegalAssessment] = []
    recommended_lawful_steps: list[str] = []
    limitations: list[str] = []
    prepared_by: str = "CYBERTRACE AI (drafting assistant)"
    human_review_status: Literal["not_reviewed", "in_review", "approved_for_submission", "rejected"] = "not_reviewed"
    human_reviewer: str | None = None
    approval_notes: str | None = None


def init_report_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS case_reports (
            report_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, version INTEGER NOT NULL,
            report_json TEXT NOT NULL, created_at TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id))""")

@router.on_event("startup")
def startup_report_db():
    init_report_db()

@router.get("/legal-library")
def legal_library():
    return {"jurisdiction": "India", "law_version_note": "Starter catalogue; verify official consolidated text, amendments and incident-date applicability.", "laws": list(LAW_LIBRARY.values())}

@router.get("/{case_id}/schema")
def report_schema(case_id: str):
    with db() as c:
        exists = c.execute("SELECT id FROM cases WHERE id=?", (case_id,)).fetchone()
    if not exists:
        raise HTTPException(404, "Case not found")
    return {"case_id": case_id, "required_report_sections": [
        "cover_and_control", "case_particulars", "complaint_summary", "incident_narrative",
        "evidence_gallery", "evidence_register", "technical_examination", "timeline",
        "relationships", "parties_and_sources", "findings", "contradictions_and_gaps",
        "legal_assessment", "punishment_information", "evidence_to_law_matrix",
        "recommended_steps", "limitations", "approval", "appendices", "legal_references"],
        "payload_schema": ReportDraft.model_json_schema()}

@router.post("/{case_id}/draft")
def create_report_draft(case_id: str, payload: ReportDraft):
    with db() as c:
        case = c.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case:
            raise HTTPException(404, "Case not found")
        evidence = [dict(r) for r in c.execute(
            "SELECT id,filename,content_type,sha256,size,created_at FROM evidence WHERE case_id=? ORDER BY created_at",
            (case_id,)).fetchall()]
        previous = c.execute("SELECT MAX(version) FROM case_reports WHERE case_id=?", (case_id,)).fetchone()[0]
        version = (previous or 0) + 1
        report_id = "CTR-" + uuid.uuid4().hex[:10].upper()
        known_ids = {e["id"] for e in evidence}
        referenced_ids = set()
        for finding in payload.findings:
            referenced_ids.update(finding.evidence_ids)
        for item in payload.legal_assessments:
            referenced_ids.update(item.supporting_evidence_ids)
            referenced_ids.update(item.contrary_evidence_ids)
        unknown_ids = referenced_ids - known_ids
        if unknown_ids:
            raise HTTPException(400, "Unknown evidence ID(s) for this case: " + ", ".join(sorted(unknown_ids)))
        legal = []
        for item in payload.legal_assessments:
            law = LAW_LIBRARY.get(item.law_id)
            if not law:
                raise HTTPException(400, f"Unknown law_id: {item.law_id}. Use /legal-library.")
            legal.append({**law, **item.model_dump(exclude={"law_id"})})
        particulars = payload.model_dump(exclude={"legal_assessments"})
        particulars["human_review_status"] = "not_reviewed"
        particulars["human_reviewer"] = None
        data = {
            "report_id": report_id, "version": version, "case_id": case_id,
            "generated_at": utcnow(), "report_type": "investigation_support_draft",
            "legal_notice": "AI-assisted draft only. Not an FIR, charge sheet, police report under BNSS, legal opinion, court finding or notice. Human investigator and qualified legal review required.",
            "case": dict(case), "particulars": particulars,
            "evidence_gallery": evidence, "evidence_register": evidence,
            "legal_assessments": legal,
            "legal_framework": {"BNS": "Bharatiya Nyaya Sanhita, 2023", "BNSS": "Bharatiya Nagarik Suraksha Sanhita, 2023", "BSA": "Bharatiya Sakshya Adhiniyam, 2023", "IT_Act": "Information Technology Act, 2000"},
            "procedural_note": "BNSS section 193 governs the police report on completion of investigation; this generated document is not that statutory report. Electronic evidence custody sequence should be documented. BSA section 63 requirements may apply to computer output; obtain required certificate and prescribed particulars through authorised procedures. Check the law in force on the incident date and all amendments.",
            "legal_effective_date_note": "The legal catalogue is a limited starter set. Confirm the incident date, commencement, amendments, applicable State rules, statutory ingredients and current official consolidated text before relying on any provision.",
            "report_sections": ["Case particulars", "Complaint summary", "Incident narrative", "Evidence gallery", "Evidence register", "Technical findings", "Timeline", "Evidence relationships", "Parties and sources", "Findings", "Contradictions and gaps", "Indian legal assessment", "Punishment information", "Evidence-to-law mapping", "Recommended lawful steps", "Limitations", "Human approval", "Appendices", "Legal references"]
        }
        c.execute("INSERT INTO case_reports VALUES(?,?,?,?,?)", (report_id, case_id, version, json.dumps(data, ensure_ascii=False), utcnow()))
    return data

@router.get("/{case_id}/latest")
def latest_report(case_id: str):
    with db() as c:
        row = c.execute("SELECT report_json FROM case_reports WHERE case_id=? ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
    if not row:
        raise HTTPException(404, "No Case Report Studio draft exists for this case")
    return json.loads(row["report_json"])

@router.get("/{case_id}/pdf")
def report_pdf(case_id: str):
    with db() as c:
        row = c.execute("SELECT report_json FROM case_reports WHERE case_id=? ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Create a report draft first")
    data = json.loads(row["report_json"])
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
        from reportlab.lib.utils import ImageReader
        from xml.sax.saxutils import escape
    except ImportError:
        raise HTTPException(500, "Install reportlab using: pip install reportlab")
    buff = io.BytesIO()
    doc = SimpleDocTemplate(buff, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=17*mm, bottomMargin=17*mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="CTTitle", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#16324f")))
    styles.add(ParagraphStyle(name="CTSmall", parent=styles["BodyText"], fontSize=8, leading=10))
    story = [Paragraph("CYBERTRACE AI", styles["CTTitle"]), Paragraph("DETAILED CYBERCRIME INVESTIGATION SUPPORT REPORT", styles["Heading2"]), Spacer(1, 5*mm)]
    story.append(Paragraph("<b>AI-ASSISTED DRAFT — NOT AN OFFICIAL POLICE REPORT OR COURT FINDING</b>", styles["BodyText"]))
    story.append(Spacer(1, 4*mm))
    p = data["particulars"]
    fields = [["Report ID", data["report_id"]], ["Case ID", data["case_id"]], ["Version", str(data["version"])], ["Generated", data["generated_at"]], ["State", p.get("state") or "Not supplied"], ["District", p.get("district") or "Not supplied"], ["Police station", p.get("police_station") or "Not supplied"], ["FIR/complaint ref", p.get("fir_or_complaint_reference") or "Not supplied"], ["Incident period", f"{p.get('incident_date_start') or 'Unknown'} to {p.get('incident_date_end') or 'Unknown'}"]]
    t = Table(fields, colWidths=[43*mm, 130*mm]); t.setStyle(TableStyle([("BACKGROUND",(0,0),(0,-1),colors.HexColor("#eaf0f6")),("GRID",(0,0),(-1,-1),0.3,colors.grey),("VALIGN",(0,0),(-1,-1),"TOP"),("FONTSIZE",(0,0),(-1,-1),8),("LEFTPADDING",(0,0),(-1,-1),5),("RIGHTPADDING",(0,0),(-1,-1),5)])); story += [t, Spacer(1,5*mm)]
    def section(title, body):
        story.append(Paragraph(escape(title), styles["Heading2"]))
        safe_body = escape(body or "Not supplied.").replace("\n", "<br/>")
        story.append(Paragraph(safe_body, styles["BodyText"]))
        story.append(Spacer(1,3*mm))
    section("1. Complaint summary", p.get("complaint_summary", ""))
    section("2. Incident narrative", p.get("incident_narrative", ""))
    story.append(Paragraph("3. Evidence gallery", styles["Heading2"]))
    image_count = 0
    for e in data["evidence_gallery"]:
        candidates = list((BASE / "evidence_store").glob(e["id"] + ".*"))
        if not candidates or candidates[0].suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            continue
        try:
            reader = ImageReader(str(candidates[0]))
            iw, ih = reader.getSize()
            maxw, maxh = 150*mm, 85*mm
            scale = min(maxw / iw, maxh / ih)
            story.append(Paragraph(escape(e["id"] + " — " + e["filename"]), styles["Heading3"]))
            story.append(Image(str(candidates[0]), width=iw*scale, height=ih*scale))
            story.append(Spacer(1, 3*mm))
            image_count += 1
        except Exception:
            continue
    if image_count == 0:
        story.append(Paragraph("No image evidence is available for inline preview. Refer to the evidence register.", styles["BodyText"]))
    story.append(Paragraph("4. Evidence register", styles["Heading2"]))
    evrows = [["Evidence ID", "Filename", "Type", "SHA-256"]]
    evrows += [[e["id"], e["filename"], e.get("content_type") or "unknown", e["sha256"]] for e in data["evidence_register"]]
    et = Table(evrows, colWidths=[27*mm, 48*mm, 30*mm, 68*mm], repeatRows=1)
    et.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dce8f2")),("GRID",(0,0),(-1,-1),0.25,colors.grey),("FONTSIZE",(0,0),(-1,-1),6),("VALIGN",(0,0),(-1,-1),"TOP"),("WORDWRAP",(0,0),(-1,-1),"CJK")])); story += [et, Spacer(1,4*mm)]
    section("5. Technical examination", "\n".join([json.dumps(x, ensure_ascii=False) for x in p.get("technical_examinations", [])]))
    section("6. Findings", "\n".join([f"{f['finding_id']} — {f['title']}: {f['description']} [{f['classification']}; evidence: {', '.join(f['evidence_ids']) or 'none linked'}]" for f in p.get("findings", [])]))
    section("7. Witnesses and sources", "\n".join([json.dumps(x, ensure_ascii=False) for x in p.get("witness_and_sources", [])]))
    section("8. Electronic evidence custody", "\n".join([json.dumps(x, ensure_ascii=False) for x in p.get("custody_events", [])]) + "\nBSA Section 63 certificate status: " + p.get("electronic_record_certificate_status", "not_assessed"))
    section("9. Timeline", "\n".join([json.dumps(x, ensure_ascii=False) for x in p.get("timeline", [])]))
    section("10. Evidence relationships", "\n".join([json.dumps(x, ensure_ascii=False) for x in p.get("relationships", [])]))
    section("11. Contradictions and gaps", "\n".join([json.dumps(x, ensure_ascii=False) for x in p.get("contradictions", [])] + p.get("investigation_gaps", [])))
    story.append(Paragraph("12. Indian legal assessment", styles["Heading2"]))
    for law in data["legal_assessments"]:
        section(f"{law['act']} — Section {law['section']}: {law['title']}", f"<b>Assessment:</b> {law['assessment_status']}<br/><b>Subject:</b> {law['subject']}<br/><b>Statutory punishment text:</b> {law['punishment']}<br/><b>Ingredients:</b> {'; '.join(law['ingredients'])}<br/><b>Supporting evidence IDs:</b> {', '.join(law.get('supporting_evidence_ids', []))}<br/><b>Contrary evidence IDs:</b> {', '.join(law.get('contrary_evidence_ids', []))}<br/><b>Missing information:</b> {'; '.join(law.get('missing_information', []))}<br/><b>Official source:</b> {law['source_url']}<br/><b>Reviewer:</b> {law.get('reviewed_by') or 'Not reviewed'}")
    section("13. Recommended lawful steps", "\n".join(p.get("recommended_lawful_steps", [])))
    section("14. Limitations", "\n".join(p.get("limitations", [])))
    section("15. Approval", f"Status: {p.get('human_review_status')}<br/>Reviewer: {p.get('human_reviewer') or 'Not assigned'}<br/>Notes: {p.get('approval_notes') or 'None'}")
    section("16. Legal and procedural note", data["procedural_note"] + "\n" + data["legal_effective_date_note"])
    doc.build(story)
    buff.seek(0)
    return StreamingResponse(buff, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename={data['report_id']}.pdf"})
