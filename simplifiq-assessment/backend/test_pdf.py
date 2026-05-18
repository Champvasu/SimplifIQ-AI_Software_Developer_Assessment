import os
import sys
from pathlib import Path

# Add backend to path
sys.path.append(str(Path(__file__).parent))

import pdf_creator

def main():
    lead_data = {
        "full_name": "Tanishq Farkya",
        "email": "tanishqfarkya66@gmail.com",
        "company_name": "SimplifIQ Technologies",
        "company_website": "https://simplifiq.ai",
        "industry": "Artificial Intelligence",
        "role": "Lead Architect",
        "company_size": "11-50",
        "message": "We need to scale our lead intake, scrape sites, run searches, and output clean formatted PDFs."
    }

    report_data = {
        "company_snapshot": {
            "what_they_do": "SimplifIQ Technologies builds cutting-edge lead automation platforms that enrich sales funnels with AI-powered business audits.",
            "market_position": "Highly innovative early-stage AI agent software leader in the SaaS CRM market segment.",
            "target_audience": "Enterprise sales leaders, customer success divisions, and digital consulting teams."
        },
        "industry_challenges": [
            {"challenge": "Manual CRM lead data entry", "impact": "High operational overhead and slow follow-up response times."},
            {"challenge": "Inconsistent lead intelligence", "impact": "Sales reps lack full background and context on inbound inquiries."},
            {"challenge": "Inefficient document generation", "impact": "Manually creating bespoke audits takes days instead of seconds."}
        ],
        "opportunity_analysis": [
            {"opportunity": "Deploy fully automated AI lead agents", "potential_impact": "Reduces speed-to-lead to seconds and boosts conversions by 35%."},
            {"opportunity": "Integrate Google Sheets database", "potential_impact": "Centralizes lead tracking across the entire firm effortlessly."},
            {"opportunity": "Embed SerpAPI organic intelligence", "potential_impact": "Keeps the sales team updated on company news instantly."}
        ],
        "recommendations": [
            {"title": "Automate intake with FastAPI", "description": "Deploy background tasks pipeline to parse forms.", "priority": "High"},
            {"title": "Set up Gmail SMTP triggers", "description": "Auto-email generated PDF reports to inbound prospects immediately.", "priority": "High"},
            {"title": "Enable Google Drive archival sync", "description": "Archive all generated reports to a collaborative drive folder.", "priority": "Medium"},
            {"title": "Monitor response latency KPIs", "description": "Keep intake-to-inbox process time under 30 seconds.", "priority": "Low"}
        ],
        "next_steps": [
            {"step": "Finalize FastAPI background tasks route", "timeline": "Next 1-2 weeks"},
            {"step": "Enable Sheets & Drive service accounts", "timeline": "Next 30 days"},
            {"step": "Run first live user-facing intake trial", "timeline": "Next 60 days"}
        ],
        "key_metrics": [
            {"metric": "Intake Response Time (Speed-to-Lead)", "why_it_matters": "Determines close rates and prospect interest retention."},
            {"metric": "CRM Enrichment Completeness Ratio", "why_it_matters": "Measures intelligence depth provided to outreach staff."},
            {"metric": "Pipeline Automation Reliability Ratio", "why_it_matters": "Tracks server uptime and successful document compilations."}
        ],
        "personalized_opening": "Hello Tanishq Farkya, thank you for reaching out to SimplifIQ! As Lead Architect at SimplifIQ Technologies, you understand the need for speed. We have compiled this premium audit for your AI scaling journey.",
        "executive_summary": "This business intelligence audit outlines a comprehensive plan for SimplifIQ Technologies to implement AI-driven inbound lead pipelines. By deploying automated scraping, LLM narratives, and Sheets sync, SimplifIQ can enhance CRM performance while driving close ratios upward.",
        "fallback": False
    }

    print("Running PDF Generation Test via WeasyPrint...")
    try:
        pdf_path = pdf_creator.create_pdf(report_data, lead_data)
        print("\n--- PDF GENERATION COMPLETED ---")
        print(f"File Path: {pdf_path}")
        print(f"File Exists: {os.path.exists(pdf_path)}")
        print(f"File Size  : {os.path.getsize(pdf_path)} bytes")
        print("--------------------------------\n")
        if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0:
            print("PASS: PDF compiled and written successfully to pdfs/ folder.")
            sys.exit(0)
        else:
            print("FAIL: Compiled PDF file is empty or missing.")
            sys.exit(1)
    except Exception as exc:
        print(f"FAIL: PDF generation raised exception: {exc}")
        sys.exit(1)

if __name__ == "__main__":
    main()
