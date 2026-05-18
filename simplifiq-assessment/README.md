# SimplifIQ — Automated Lead Intelligence System

## Overview
SimplifIQ Assessment is a production-grade, print-optimized, and self-contained lead capture automation pipeline. It enables enterprise firms to ingest inbound leads, parse company metadata, scrape homepages, and perform parallel search intelligence queries. Using Google Gemini AI, the system automatically creates personalized audit reports, renders beautiful PDF documentations, and delivers them via email. As a bonus integration, every lead submission is dynamically synchronized to a Google Sheets database and archived in a secure Google Drive folder, forming a seamless end-to-end CRM workflow.

---

## System Architecture

The following ASCII pipeline diagram illustrates the flow of a lead request through the automated system:

```
┌─────────────────────────────────────────────────────────────┐
│                    SIMPLIFIQ PIPELINE                        │
└─────────────────────────────────────────────────────────────┘

  [Lead Form]
      │
      ▼
  [FastAPI /submit-lead]
      │
      ├──► Pydantic Validation
      │         │ FAIL → Return 422 with error message
      │         │ PASS ↓
      ▼
  [Background Pipeline]
      │
      ├──► 1. Company Enrichment (httpx + BS4 + SerpAPI)
      │         │ FAIL → Continue with empty enrichment
      │         │ PASS → enriched_data dict
      │
      ├──► 2. Gemini 1.5 Flash Report Generation
      │         │ FAIL → Retry once → Fallback template
      │         │ PASS → Structured JSON report
      │
      ├──► 3. PDF Creation (WeasyPrint + Jinja2)
      │         │ FAIL → Log error + stop pipeline
      │         │ PASS → PDF saved to /pdfs
      │
      ├──► 4. Email Delivery (Gmail SMTP)
      │         │ FAIL → Retry once → Log failure
      │         │ PASS → Email sent with PDF attachment
      │
      ├──► 5. Google Sheets Logging (Bonus)
      │         │ FAIL → Log locally, continue
      │         │ PASS → Row appended to sheet
      │
      └──► 6. Google Drive Archiving (Bonus)
                │ FAIL → Log locally, continue
                │ PASS → PDF uploaded to Drive folder
```

---

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| Backend | FastAPI + Uvicorn | REST API + pipeline orchestration |
| Validation | Pydantic | Lead form data validation |
| Scraping | httpx + BeautifulSoup4 | Company website data extraction |
| Enrichment | SerpAPI | Google search results + news snippets |
| AI | Google Gemini 2.5 Flash | Personalized report generation |
| PDF | WeasyPrint + Jinja2 | Professional PDF report creation |
| Email | Gmail SMTP | Automated email delivery |
| Logging | Google Sheets API | Live lead tracker (bonus) |
| Storage | Google Drive API | PDF archiving (bonus) |
| Frontend | HTML + CSS + JS | Lead intake form |

---

## Project Structure

The project directory layout is as follows:
```
simplifiq-assessment/
├── backend/
│   ├── main.py              # FastAPI app, routes, background pipeline
│   ├── enrichment.py        # Website scraper and SerpAPI enrichment
│   ├── report_generator.py  # Gemini API integration and prompt logic
│   ├── pdf_creator.py       # WeasyPrint PDF generation with Jinja2
│   ├── email_sender.py      # Gmail SMTP email with PDF attachment
│   └── google_sync.py       # Google Sheets logging and Drive upload
├── templates/
│   └── report.html          # Jinja2 HTML template for PDF report
├── frontend/
│   ├── index.html           # Lead intake form UI
│   └── style.css            # Form styling
├── .env.template            # Environment variable template (no real keys)
├── requirements.txt         # All Python dependencies
└── README.md                # This file
```

---

## Prerequisites

Ensure you have the following installed and configured before running the platform:
- Python 3.11 or higher
- pip (Python package installer)
- A Gmail account with 2-Step Verification enabled
- A Google Cloud project (for Sheets + Drive bonus)
- Gemini API key (free at aistudio.google.com)
- SerpAPI key (free tier at serpapi.com)

---

## Setup Instructions

### Step 1 — Clone the repository
```bash
git clone https://github.com/YOUR_USERNAME/simplifiq-assessment.git
cd simplifiq-assessment
```

### Step 2 — Create virtual environment
```bash
python -m venv venv

# On Windows:
venv\Scripts\activate

# On Mac/Linux:
source venv/bin/activate
```

### Step 3 — Install dependencies
```bash
pip install -r requirements.txt
```

### Step 4 — Configure environment variables
```bash
cp .env.template .env
```
Then open `.env` and fill in each value:

| Variable | How to get it |
|---|---|
| GEMINI_API_KEY | Visit aistudio.google.com → Get API Key |
| GMAIL_ADDRESS | Your Gmail address |
| GMAIL_APP_PASSWORD | Google Account → Security → 2FA → App Passwords |
| SERPAPI_KEY | serpapi.com → Dashboard → API Key (free tier) |
| GOOGLE_SERVICE_ACCOUNT_JSON | Google Cloud Console → IAM → Service Accounts → Create → Download JSON |
| GOOGLE_SHEET_ID | From your Google Sheet URL: /spreadsheets/d/THIS_PART/edit |
| GOOGLE_DRIVE_FOLDER_ID | From your Drive folder URL: /folders/THIS_PART |

### Step 5 — Run the server
```bash
# Run from the root directory using the backend module reference
uvicorn backend.main:app --reload
```

### Step 6 — Open the form
Navigate your browser to the local static server address:
```
http://localhost:8000/frontend/index.html
```

---

## How to Test

### Manual test:
1. Open `http://localhost:8000/frontend/index.html`
2. Fill in all form fields with real or dummy company data.
3. Click the submit button.
4. You should receive:
   - Immediate response: `"Your report is being generated"` displayed in a premium glassmorphic modal.
   - An email with the custom business audit PDF attached within 30-60 seconds.
   - A new row logged automatically in your Google Sheet (if configured).
   - The PDF automatically uploaded to your Drive folder (if configured).

### API test with curl:
```bash
curl -X POST http://localhost:8000/submit-lead \
  -H "Content-Type: application/json" \
  -d '{
    "full_name": "John Smith",
    "email": "john@example.com",
    "company_name": "Acme Corp",
    "company_website": "https://acmecorp.com",
    "industry": "SaaS",
    "role": "CEO",
    "company_size": "11-50",
    "message": "Looking to automate our lead pipeline"
  }'
```

### Health check:
```bash
curl http://localhost:8000/health
```

---

## Environment Variables Reference

```
GEMINI_API_KEY          — Google Gemini 1.5 Flash API key
GMAIL_ADDRESS           — Sender Gmail address
GMAIL_APP_PASSWORD      — Gmail App Password (not your login password)
SERPAPI_KEY             — SerpAPI key for search enrichment
GOOGLE_SERVICE_ACCOUNT_JSON — Path to service account JSON file
GOOGLE_SHEET_ID         — Target Google Sheet ID for lead logging
GOOGLE_DRIVE_FOLDER_ID  — Target Drive folder ID for PDF archiving
```

---

## Error Handling Strategy

The pipeline is hardened to maintain absolute structural integrity during execution:

| Stage | Failure Scenario | Fallback Behaviour |
|---|---|---|
| Form validation | Invalid email or missing field | Return 422 with field-level errors |
| Website scraping | Timeout or unreachable | Skip, continue with form data only |
| SerpAPI | Key missing or limit exceeded | Skip enrichment, continue pipeline |
| Gemini API | API error or bad JSON | Retry once, then use fallback template |
| PDF creation | WeasyPrint error | Log full traceback, stop pipeline |
| Email sending | SMTP auth or network error | Retry once, log failure, continue |
| Sheets logging | Auth or API error | Log locally, do not crash |
| Drive upload | Auth or API error | Log locally, do not crash |

---

## Assumptions and Design Decisions

- **Choice of Google Gemini 2.5 Flash**: Selected because it offers highly capable contextual comprehension, rapid execution times, and a generous free API tier suitable for evaluation assessments.
- **FastAPI BackgroundTasks instead of Celery**: FastAPI's internal `BackgroundTasks` executes asynchronous background processes cleanly without introducing heavy infrastructural dependencies like Redis or RabbitMQ, which are unnecessary for single-instance prototype workloads.
- **Gmail SMTP over SendGrid**: Using standard Gmail App Passwords eliminates third-party transactional email API sign-up friction and provides reliable deliverability out-of-the-box.
- **WeasyPrint over ReportLab**: Renders print-optimized vector PDF reports directly from standard HTML/CSS. This allows us to use web typography and badges, which are significantly faster to customize than manual pixel coordinate drawing in ReportLab.
- **Stateless Architecture**: The system utilizes Google Sheets as a live cloud CRM database, eliminating local SQLite/PostgreSQL database overhead while maintaining shared visibility.
- **SerpAPI Free Tier Adequacy**: The 100 queries/month free tier is fully adequate for integration checkovers and assessment validation runs.
- **Enrichment Resilience**: Enrichment is designed to fail gracefully. If a company website blocks scraping (due to Cloudflare or SPAs), the AI continues generating reports using raw form details.

---

## Known Limitations

- **SerpAPI Free Tier Limits**: The free allocation provides 100 search searches per month. Since we run two parallel queries per lead, you can run a maximum of 50 end-to-end leads monthly before upgrade.
- **SPA Scraper Blindspot**: Direct requests via `httpx` will fetch blank server pages on Single Page Applications (SPAs) before JavaScript executes. To mitigate this, SerpAPI queries fetch Google's pre-rendered search indices instead.
- **SMTP Volume Constraints**: Personal Gmail accounts enforce an outbound limit of 500 emails per day. High traffic should transition to Google Workspace SMTP or SendGrid.
- **System Compiler Dependencies**: WeasyPrint requires local GTK runtime DLLs. On Windows, our system bypasses DLL loading issues by automatically falling back to invoking a self-packaged portable compiler.
- **Variable AI Quality**: Gemini's contextual depth is direct-proportional to the public footprint of the targeted firm.
- **Gemini 2.5 Output Truncation & JSON Quirks**: Large complex audit reports can exceed standard 2048 token boundaries, causing JSON truncation and decoding crashes. The system mitigates this by boosting output limits to **8,192 tokens**, using `json.loads(..., strict=False)` to accept raw string newlines, and running regular expression pre-parsing filters to strip any generated trailing commas.

---

## Bonus Features

### Google Sheets Integration
- Every successful lead is appended instantly to your tracking worksheet.
- Dynamic check evaluates headers automatically, inserting column labels `[Timestamp, Full Name, Email, Company, Website, Industry, Role, Company Size, Report Status]` on blank spreadsheets.
- Acts as a real-time cloud CRM dashboard.

### Google Drive Integration
- Every compiled PDF business audit is uploaded directly to a shared GDrive folder.
- Dynamic naming convention binds files to `{CompanyName}_{Timestamp}.pdf`.
- Yields a centralized document archive accessible to sales reps.

---

## License
MIT License — free to use and modify.
