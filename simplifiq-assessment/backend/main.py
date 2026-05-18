"""
backend/main.py – FastAPI Server Application & Background Execution Pipeline.

This module exposes lead ingestion endpoints, coordinates data routing, serves static
frontend landing files, and orchestrates the asynchronous background lead processing pipeline
(scraping, Gemini generation, PDF compilation, Gmail outreach, and Google Sheets/Drive sync).
"""

import logging
from contextlib import asynccontextmanager
from typing import Optional
from pathlib import Path
from fastapi import BackgroundTasks, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, HttpUrl

import enrichment
import report_generator
import pdf_creator
import email_sender
import google_sync
from error_handler import pipeline_error

# ─── System Logging Configuration ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger("simplifiq.main")

# ─── Lifespan Management ──────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manages FastAPI application startup and teardown cycles.
    """
    logger.info("SimplifIQ Assessment API starting up …")
    yield
    logger.info("SimplifIQ Assessment API shut down.")


# ─── Application Instantiation ────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent

app = FastAPI(
    title="SimplifIQ Assessment API",
    version="1.0.0",
    description="Lead intake, enrichment, and AI report generation pipeline.",
    lifespan=lifespan,
)

# NOTE: Enforce permissive CORS rules to support various local client origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve the static frontend layout directly from the FastAPI root
app.mount("/frontend", StaticFiles(directory=str(BASE_DIR / "frontend")), name="frontend")


# ─── Data Transfer Schemas ────────────────────────────────────────────────────
class LeadForm(BaseModel):
    """
    Pydantic schema enforcing strict validation rules on inbound lead forms.
    """
    full_name: str
    email: EmailStr
    company_name: str
    company_website: HttpUrl
    industry: str
    role: str
    company_size: Optional[str] = None   # e.g., "1-10", "11-50"
    message: str                         # Custom lead business details

    model_config = {
        "json_schema_extra": {
            "example": {
                "full_name": "Jane Doe",
                "email": "jane@acme.com",
                "company_name": "Acme Corp",
                "company_website": "https://acme.com",
                "industry": "SaaS",
                "role": "Head of Growth",
                "company_size": "11-50",
                "message": "Looking for AI-powered sales automation.",
            }
        }
    }


# ─── Background Lead Pipeline ──────────────────────────────────────────────────
async def run_pipeline(lead_data: LeadForm) -> None:
    """
    Executes the end-to-end lead processing pipeline asynchronously.

    Coordinates website scraping, dual-model AI report generation, WeasyPrint
    compilation, email dispatch, and Google Sheets/Drive synchronization.
    Each step is isolated so failures do not interrupt secondary operations.

    Args:
        lead_data (LeadForm): The validated Pydantic lead record.

    Returns:
        None
    """
    lead_dict = lead_data.model_dump()
    logger.info(f"Pipeline started for {lead_data.email}")

    # ── Step 1: Company Enrichment (Concurrently Scrapes Site & Queries SerpAPI) ────
    enriched_data: dict = {}
    try:
        enriched_data = await enrichment.enrich_company(lead_dict)
        logger.info(f"[Step 1] Enrichment OK for {lead_data.company_name}")
    except Exception as exc:
        pipeline_error("enrichment", exc, lead_data.email)
        # FALLBACK: Proceed with blank data if scraping/search fails
        logger.warning("[Step 1] Enrichment failed – continuing with empty data.")

    # ── Step 2: AI Report Generation (Dual-Model Gemini Retry Loop) ────────────────
    report_data: dict = {}
    try:
        report_data = report_generator.generate_report(lead_dict, enriched_data)
        logger.info("[Step 2] Report generation OK.")
    except Exception as exc:
        pipeline_error("report_generator (attempt 1)", exc, lead_data.email)
        logger.warning("[Step 2] First attempt failed – retrying with fallback model …")
        try:
            # RETRY: Re-attempt AI narrative using the robust alternative alias
            report_data = report_generator.generate_report(lead_dict, enriched_data)
            logger.info("[Step 2] Report generation OK on retry.")
        except Exception as exc2:
            pipeline_error("report_generator (attempt 2)", exc2, lead_data.email)
            # FALLBACK: Return basic text block if AI rate limits are exceeded
            logger.warning("[Step 2] Retry failed – using basic fallback template.")
            report_data = {
                "fallback": True,
                "lead": lead_dict,
                "enriched": enriched_data,
                "summary": (
                    f"Thank you for reaching out, {lead_data.full_name}. "
                    "We are reviewing your submission and will be in touch shortly."
                ),
            }

    # ── Step 3: PDF Creator (HTML + Jinja2 compiling to vector A4) ─────────────────
    pdf_path: Optional[str] = None
    try:
        pdf_path = pdf_creator.create_pdf(report_data, lead_dict)
        logger.info(f"[Step 3] PDF created at {pdf_path}")
    except Exception as exc:
        pipeline_error("pdf_creator", exc, lead_data.email)
        # IMPORTANT: Hard stop if PDF generation fails, as email requires an attachment
        logger.error("[Step 3] PDF creation failed – aborting pipeline.")
        return

    # ── Step 4: Gmail SMTP Outreach (SMTP connection over TLS) ──────────────────────
    report_status = "ok"
    email_success = False
    try:
        email_success = email_sender.send_email(lead_dict.get("email"), lead_dict.get("full_name"), pdf_path)
        if not email_success:
            logger.warning("[Step 4] First email attempt returned False – retrying …")
            # RETRY: Retry delivery if first SMTP attempt reports failure
            email_success = email_sender.send_email(lead_dict.get("email"), lead_dict.get("full_name"), pdf_path)
    except Exception as exc:
        pipeline_error("email_sender (attempt 1)", exc, lead_data.email)
        logger.warning("[Step 4] Email raised exception – retrying …")
        try:
            email_success = email_sender.send_email(lead_dict.get("email"), lead_dict.get("full_name"), pdf_path)
        except Exception as exc2:
            pipeline_error("email_sender (attempt 2)", exc2, lead_data.email)

    if email_success:
        logger.info("[Step 4] Email sent successfully.")
    else:
        logger.error("[Step 4] Email failed after all attempts – continuing.")
        report_status = "email_failed"

    # ── Step 5: Google Sheets Sync (Appends dynamic row to tracking CRM) ───────────
    sheets_success = False
    try:
        sheets_success = google_sync.log_to_sheets(lead_dict, report_status)
    except Exception as exc:
        pipeline_error("google_sync.log_to_sheets", exc, lead_data.email)
    
    if sheets_success:
        logger.info("[Step 5] Logged to Google Sheets.")
    else:
        logger.warning("[Step 5] Sheets logging failed – logged locally only.")

    # ── Step 6: Google Drive Upload (Saves compiled PDF to archival folder) ─────────
    drive_url = None
    try:
        drive_url = google_sync.upload_to_drive(pdf_path)
    except Exception as exc:
        pipeline_error("google_sync.upload_to_drive", exc, lead_data.email)
        
    if drive_url:
        logger.info(f"[Step 6] PDF uploaded to Google Drive. Share link: {drive_url}")
    else:
        logger.warning("[Step 6] Drive upload failed – PDF remains locally.")

    logger.info(f"Pipeline complete for {lead_data.email} (status={report_status})")


# ─── Endpoint Routing ─────────────────────────────────────────────────────────
@app.post("/submit-lead", status_code=200)
async def submit_lead(lead: LeadForm, background_tasks: BackgroundTasks):
    """
    Accepts lead form submissions and kicks off the background intelligence pipeline.

    Returns an immediate HTTP 200 acknowledgement response while processing
    heavy enrichment, Gemini narrative, PDF renders, and SMTP tasks in a background thread.

    Args:
        lead (LeadForm): Validated input parameters.
        background_tasks (BackgroundTasks): FastAPI manager to queue tasks.

    Returns:
        dict: Ingestion status and feedback message.
    """
    logger.info(f"Lead received: {lead.email} ({lead.company_name})")
    background_tasks.add_task(run_pipeline, lead)
    return {
        "status": "processing",
        "message": "Your report is being generated",
    }


@app.get("/health")
async def health_check():
    """
    Exposes a simple liveness probe endpoint for server status validation.

    Args:
        None

    Returns:
        dict: Liveness confirmation status.
    """
    return {"status": "ok"}
