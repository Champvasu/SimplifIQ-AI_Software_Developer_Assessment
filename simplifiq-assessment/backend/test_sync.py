import sys
import os
from pathlib import Path

# Add backend/ to path
sys.path.append(str(Path(__file__).parent))

import google_sync
import email_sender

def main():
    lead_data = {
        "full_name": "Tanishq Farkya",
        "email": "tanishqfarkya66@gmail.com",
        "company_name": "SimplifIQ Sync Trial",
        "company_website": "https://simplifiq.ai",
        "industry": "Artificial Intelligence",
        "role": "Lead Architect",
        "company_size": "11-50"
    }

    # Locate the PDF we successfully generated in the previous step
    pdfs_dir = Path(__file__).parent.parent / "pdfs"
    pdf_files = list(pdfs_dir.glob("*.pdf"))
    if not pdf_files:
        print("FAIL: No PDF report found in pdfs/ folder to test sync/email.")
        sys.exit(1)
    
    test_pdf = str(pdf_files[0].resolve())
    print(f"Using generated test PDF for sync trials: {test_pdf}")

    print("\n--- 1. TESTING GOOGLE DRIVE UPLOAD ---")
    drive_url = google_sync.upload_to_drive(test_pdf)
    print(f"Drive Upload URL: {drive_url}")
    print(f"Drive Sync Result: {'SUCCESS' if drive_url else 'FAIL (Expected if folder not shared)'}")

    print("\n--- 2. TESTING GOOGLE SHEETS LOGGING ---")
    sheets_ok = google_sync.log_to_sheets(lead_data, "completed")
    print(f"Sheets Logging Result: {'SUCCESS' if sheets_ok else 'FAIL (Expected if sheet not shared)'}")

    print("\n--- 3. TESTING EMAIL SENDING VIA GMAIL SMTP ---")
    # We will send a test email to the user
    email_ok = email_sender.send_email(
        to_email=lead_data["email"],
        full_name=lead_data["full_name"],
        pdf_path=test_pdf
    )
    print(f"Email Sending Result: {'SUCCESS' if email_ok else 'FAIL'}")
    
    print("\n--- INTEGRATION SYNC TRIAL COMPLETED ---")
    if email_ok:
        print("PASS: Core outreach email sent successfully with attached business audit PDF!")
    else:
        print("FAIL: Email sending failed. Please check GMAIL_APP_PASSWORD and SMTP connection.")

if __name__ == "__main__":
    main()
