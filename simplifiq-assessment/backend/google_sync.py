"""
backend/google_sync.py – Google Sheets logging and Google Drive PDF upload.

This module logs inbound leads into a central Google Sheets tracker, verifying sheet 
headers dynamically, and archives compiled PDF audits inside a shared Google Drive folder.
Uses secure OAuth2 credentials parsed from local files or inline environment JSON blocks.
"""

import json
import logging
import os
import traceback
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

load_dotenv()

logger = logging.getLogger("simplifiq.google_sync")

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/drive.file"
]

GOOGLE_SERVICE_ACCOUNT_JSON: str = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
GOOGLE_SHEET_ID: str = os.getenv("GOOGLE_SHEET_ID", "")
GOOGLE_DRIVE_FOLDER_ID: str = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")


# ─── Service Account Authenticator ───────────────────────────────────────────
def _get_credentials():
    """
    Retrieves and parses the Google Service Account credentials block.

    Supports dynamic credential resolution with the following fallback sequence:
    1. Check for a local file relative to the backend/ folder.
    2. Check for an absolute path matching local filesystem configurations.
    3. Fallback to parsing the string value directly as an inline JSON document.

    Returns:
        service_account.Credentials: Authenticated Google credentials object.

    Raises:
        RuntimeError: If the configured credential path or string is missing or invalid.
    """
    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON variable is not configured in .env.")

    # 1. Check relative to the backend/ parent folder
    backend_dir = Path(__file__).parent
    relative_path = backend_dir / GOOGLE_SERVICE_ACCOUNT_JSON
    if relative_path.exists():
        logger.info(f"Loading service account from relative path: {relative_path}")
        return service_account.Credentials.from_service_account_file(
            str(relative_path), scopes=SCOPES
        )

    # 2. Check as an absolute path matching local layouts
    absolute_path = Path(GOOGLE_SERVICE_ACCOUNT_JSON)
    if absolute_path.is_absolute() and absolute_path.exists():
        logger.info(f"Loading service account from absolute path: {absolute_path}")
        return service_account.Credentials.from_service_account_file(
            str(absolute_path), scopes=SCOPES
        )

    # 3. Fallback: Parse the environment string directly as inline JSON payload
    try:
        credentials_dict = json.loads(GOOGLE_SERVICE_ACCOUNT_JSON)
        logger.info("Loading service account credentials from inline JSON string.")
        return service_account.Credentials.from_service_account_info(
            credentials_dict, scopes=SCOPES
        )
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"GOOGLE_SERVICE_ACCOUNT_JSON is neither a valid file path nor a valid JSON string. "
            f"Evaluated candidates: {relative_path}, {absolute_path}. Error: {exc}"
        ) from exc


# ─── Public Sheets Logger ─────────────────────────────────────────────────────
def log_to_sheets(lead_data: dict, report_status: str) -> bool:
    """
    Logs lead demographics and audit results to your central tracking Google Sheet.

    Authenticates OAuth2, queries cell values, check headers dynamically, and
    appends formatted records to the bottom row on 'Sheet1'.

    Args:
        lead_data (dict): Lead form data records.
        report_status (str): Outcome execution status (e.g. "ok", "email_failed").

    Returns:
        bool: True if the row was successfully appended, False otherwise.

    Note:
        Never raises exceptions — always catches API errors internally and returns bool.
    """
    logger.info("Initiating Google Sheets synchronization...")

    if not GOOGLE_SHEET_ID:
        logger.warning("GOOGLE_SHEET_ID is not configured in .env. Skipping Sheets log.")
        return False

    try:
        creds = _get_credentials()
        service = build("sheets", "v4", credentials=creds)

        # 1. Check if the header row exists in the first row range 'Sheet1!A1:I1'
        logger.info("Checking if header row is present in the worksheet...")
        result = service.spreadsheets().values().get(
            spreadsheetId=GOOGLE_SHEET_ID,
            range="Sheet1!A1:I1"
        ).execute()

        header = [
            "Timestamp", "Full Name", "Email", "Company", "Website",
            "Industry", "Role", "Company Size", "Report Status"
        ]

        rows = result.get("values", [])
        # NOTE: Write the default column headers if Sheet is completely empty
        if not rows or len(rows[0]) == 0:
            logger.info("Sheet is empty. Writing default header row...")
            service.spreadsheets().values().update(
                spreadsheetId=GOOGLE_SHEET_ID,
                range="Sheet1!A1",
                valueInputOption="RAW",
                body={"values": [header]}
            ).execute()

        # 2. Append new lead row dynamically
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        new_row = [
            current_time,
            lead_data.get("full_name", ""),
            lead_data.get("email", ""),
            lead_data.get("company_name", ""),
            str(lead_data.get("company_website", "")),
            lead_data.get("industry", ""),
            lead_data.get("role", ""),
            lead_data.get("company_size", ""),
            report_status
        ]

        logger.info("Appending lead row data to Sheet1...")
        service.spreadsheets().values().append(
            spreadsheetId=GOOGLE_SHEET_ID,
            range="Sheet1!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [new_row]}
        ).execute()

        logger.info(f"Successfully logged lead for '{lead_data.get('company_name')}' to Google Sheets!")
        return True

    except Exception as exc:
        logger.warning(
            f"Google Sheets synchronization failed: {exc}\n"
            f"{traceback.format_exc()}"
        )
        return False


# ─── Public Drive Archiver ────────────────────────────────────────────────────
def upload_to_drive(pdf_path: str) -> str | None:
    """
    Archives a generated vector PDF report inside a shared Google Drive folder.

    Builds Drive services, formats media streams, executes upload queries, and
    retrieves public/shared viewer reference URLs.

    Args:
        pdf_path (str): Absolute local filesystem path to the compiled PDF file.

    Returns:
        str | None: Direct shareable link string on success, or None on failure.

    Note:
        Never raises exceptions — always catches API errors internally and returns None.
    """
    logger.info("Initiating Google Drive upload...")

    if not GOOGLE_DRIVE_FOLDER_ID:
        logger.warning("GOOGLE_DRIVE_FOLDER_ID is not configured in .env. Skipping Drive sync.")
        return None

    pdf_file = Path(pdf_path)
    if not pdf_file.exists():
        logger.warning(f"Google Drive upload aborted: File not found at path: {pdf_path}")
        return None

    try:
        creds = _get_credentials()
        service = build("drive", "v3", credentials=creds)

        file_metadata = {
            "name": pdf_file.name,
            "parents": [GOOGLE_DRIVE_FOLDER_ID]
        }
        
        media = MediaFileUpload(
            str(pdf_file),
            mimetype="application/pdf",
            resumable=False
        )

        logger.info(f"Uploading file '{pdf_file.name}' to Drive folder '{GOOGLE_DRIVE_FOLDER_ID}'...")
        uploaded_file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id, webViewLink"
        ).execute()

        file_id = uploaded_file.get("id")
        shareable_url = uploaded_file.get("webViewLink")

        # FALLBACK: Assemble manual shared parameter if GDrive strips out webViewLink
        if not shareable_url and file_id:
            shareable_url = f"https://drive.google.com/file/d/{file_id}/view?usp=drivesdk"

        logger.info(f"Successfully uploaded PDF to Drive. URL: {shareable_url}")
        return shareable_url

    except Exception as exc:
        logger.warning(
            f"Google Drive PDF upload failed: {exc}\n"
            f"{traceback.format_exc()}"
        )
        return None
