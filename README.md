# CYBERTRACE AI — working prototype

A local, evidence-first cybercrime investigation prototype built with FastAPI, SQLite and a browser UI.

## Run it

1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Create and activate a virtual environment (recommended).
4. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

5. Start the application:

   ```bash
   uvicorn app.main:app --reload
   ```

6. Open http://127.0.0.1:8000

The first run creates a local SQLite database and a fictional demonstration case.

## Prototype features

- Create and list investigation cases.
- Upload `.txt`, `.pdf`, `.csv`, `.json` and image evidence (images are stored and hashed; OCR is a production extension).
- Calculate SHA-256 hashes for uploaded files.
- Extract URLs, email addresses, phone-like strings, transaction references and dates from readable evidence.
- Run modular DETECT-12 analysis agents.
- Compare indicators across cases and create a relationship graph.
- Build a chronological event timeline.
- Separate allegations, extracted indicators, technical checks and unknowns.
- Generate an evidence-linked JSON investigation report.

## Evidence and verification safeguards

- A matching SHA-256 hash proves that the stored bytes have not changed since ingestion; it does **not** prove that the original evidence is authentic or truthful.
- Regex extraction is a lead, not verification.
- URL parsing checks syntax and obvious characteristics only. The prototype does not visit suspicious websites.
- Cross-case shared indicators suggest a possible relationship, not common ownership or guilt.
- Phone numbers and email addresses are not identity proof.
- The report explicitly distinguishes `observed`, `corroborated`, `unverified` and `unknown`.
- A human investigator must review every finding before operational use.

## Architecture notes

This prototype uses deterministic agents so it works without an AI API key. For a production/hackathon expansion:
- Replace the simple orchestrator with LangGraph stateful workflows.
- Add an LLM only for bounded extraction, summarisation and question generation; require evidence IDs for every factual statement.
- Add authorised threat-intelligence connectors with source, timestamp, terms of use and response provenance.
- Add OCR (for example Tesseract) for images and scanned PDFs.
- Use PostgreSQL/Supabase, role-based access, encryption, immutable audit events and controlled retention.
- Add investigator authentication, case-level permissions, malware scanning and secure object storage before real evidence is accepted.

## Important

Use fictional or properly authorised test data only. Do not upload real victim information to this demo. This is a hackathon prototype, not a certified forensic tool and not a substitute for official police systems or legal procedures.

## CASE REPORT STUDIO — India cybercrime report module

The prototype now includes a detailed report builder at the bottom of the dashboard.

### What it generates

- Report cover and case particulars.
- Complaint summary and incident narrative.
- Evidence gallery (uploaded image evidence is embedded in the PDF where supported).
- Evidence register with file name, MIME type, size, SHA-256 and acquisition timestamp.
- Technical examinations, findings, timeline, relationships and contradictions.
- Witness/source notes, electronic evidence custody entries and BSA certificate status.
- Indian legal assessments with statutory ingredients, punishment text, supporting/contrary evidence IDs and missing information.
- Lawful next steps, limitations and human-review status.
- JSON and PDF exports.

### API endpoints

- `GET /api/report-studio/legal-library` — returns the starter India legal catalogue.
- `GET /api/report-studio/{case_id}/schema` — returns the report section list and Pydantic JSON schema.
- `POST /api/report-studio/{case_id}/draft` — validates evidence references and creates a versioned draft.
- `GET /api/report-studio/{case_id}/latest` — returns the latest report JSON.
- `GET /api/report-studio/{case_id}/pdf` — downloads the latest report PDF.

### Legal library starter entries

The starter catalogue includes IT Act sections 66, 66C, 66D and 66E, and BNS sections 318(2), 318(4) and 319. It is intentionally limited and is not a complete Indian law database. The investigator/legal reviewer must verify the official consolidated text, incident date, commencement and amendments, territorial/state rules, ingredients, exceptions and current punishment before relying on a provision. The system never automatically selects a charge or declares guilt.

### Example request

See `examples/report_draft.json`. Replace the example evidence ID with an ID belonging to the selected case. Every evidence ID referenced by a finding or legal assessment is checked against that case. Unknown evidence IDs are rejected.

### Important legal and forensic boundaries

- This is an investigation-support draft, not an FIR, statutory police report under BNSS section 193, charge sheet, legal opinion, challan or court judgment.
- A draft is always forced to `not_reviewed`; this prototype has no authentication or approval workflow. Do not treat its status as official approval.
- BNSS section 193 includes police-report requirements and sequence of custody for electronic devices. The report has a place to document custody events, but the prototype does not independently certify custody.
- BSA sections 61–63 address electronic/digital records and admissibility; the applicable section 63 certificate/process must be completed by the appropriate person under current law and rules. A SHA-256 hash alone does not prove truth, source authenticity or admissibility.
- Use fictional or properly authorised training data only. The local prototype has no user authentication, role-based access, encryption-at-rest, malware scanning, immutable audit log or secure multi-user deployment. Do not upload real victim evidence until those controls are implemented and independently reviewed.
