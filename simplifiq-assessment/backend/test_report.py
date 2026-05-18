import asyncio
import os
import sys
import json
from pathlib import Path

# Add backend to path
sys.path.append(str(Path(__file__).parent))

import report_generator

def main():
    lead_data = {
        "full_name": "Tanishq Farkya",
        "email": "tanishqfarkya66@gmail.com",
        "company_name": "Google",
        "company_website": "https://google.com",
        "industry": "Tech",
        "role": "Software Engineer",
        "company_size": "200+",
        "message": "Looking to automate our internal customer intake flow and integrate with Google sheets."
    }

    # Simulated enriched data from Phase 2
    enriched_data = {
        "website_title": "Google",
        "meta_description": "Search the world's information, including webpages, images, videos and more.",
        "website_content": "Google search provides direct answers to queries. Google also offers workspace services like Sheets and Drive.",
        "headings": ["Google Workspace Services", "About Google Search", "Our Products"],
        "social_links": {"linkedin": "https://linkedin.com/company/google"},
        "company_overview_snippets": [
            "Google LLC is an American multinational technology company.",
            "Google specializes in online advertising technologies, search engine, cloud computing, and software."
        ],
        "recent_news_snippets": [
            "Google announces new AI features for Android at I/O 2024.",
            "Google Workspace launches Gemini integration for sheets."
        ],
        "enrichment_status": "full"
    }

    print("Running Google Gemini Report Generation Test...")
    report = report_generator.generate_report(lead_data, enriched_data)

    print("\n--- REPORT GENERATED SUCCESSFULLY ---")
    print(f"Fallback State: {report.get('fallback')}")
    print(f"Generated At  : {report.get('generated_at')}")
    print(f"Personalized Opening:\n{report.get('personalized_opening')}\n")
    print(f"Executive Summary:\n{report.get('executive_summary')}\n")
    print("Company Snapshot:")
    print(json.dumps(report.get("company_snapshot"), indent=2))
    print(f"\nChallenges count (expected 3): {len(report.get('industry_challenges', []))}")
    print(f"Opportunities count (expected 3): {len(report.get('opportunity_analysis', []))}")
    print(f"Recommendations count (expected 4): {len(report.get('recommendations', []))}")
    print(f"Next Steps count (expected 3): {len(report.get('next_steps', []))}")
    print(f"Metrics count (expected 3): {len(report.get('key_metrics', []))}")
    print("-------------------------------------\n")

    # Assert correct structure
    required_keys = [
        "company_snapshot", "industry_challenges", "opportunity_analysis",
        "recommendations", "next_steps", "key_metrics",
        "personalized_opening", "executive_summary", "generated_at", "fallback"
    ]
    missing = [k for k in required_keys if k not in report]
    if missing:
        print(f"FAIL: Missing keys in report: {missing}")
        sys.exit(1)
    
    # Assert item counts
    if len(report.get("industry_challenges", [])) != 3:
        print("FAIL: industry_challenges length is not exactly 3")
        sys.exit(1)
    if len(report.get("opportunity_analysis", [])) != 3:
        print("FAIL: opportunity_analysis length is not exactly 3")
        sys.exit(1)
    if len(report.get("recommendations", [])) != 4:
        print("FAIL: recommendations length is not exactly 4")
        sys.exit(1)
    if len(report.get("next_steps", [])) != 3:
        print("FAIL: next_steps length is not exactly 3")
        sys.exit(1)
    if len(report.get("key_metrics", [])) != 3:
        print("FAIL: key_metrics length is not exactly 3")
        sys.exit(1)

    print("PASS: Report matches the complete required schema perfectly with all required lengths and keys.")
    sys.exit(0)

if __name__ == "__main__":
    main()
