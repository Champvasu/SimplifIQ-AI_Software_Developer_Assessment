import asyncio
import os
import sys
from pathlib import Path

# Add backend to path
sys.path.append(str(Path(__file__).parent))

import enrichment

async def main():
    lead_data = {
        "full_name": "Tanishq Farkya",
        "email": "tanishqfarkya66@gmail.com",
        "company_name": "Google",
        "company_website": "https://google.com",
        "industry": "Tech",
        "role": "Software Engineer"
    }

    print("Running asynchronous company enrichment test for Google...")
    enriched = await enrichment.enrich_company(lead_data)

    print("\n--- ENRICHMENT RESULT ---")
    print(f"Status: {enriched.get('enrichment_status')}")
    print(f"Website Title: {enriched.get('website_title')}")
    print(f"Meta Description: {enriched.get('meta_description')}")
    print(f"Website Content (first 200 chars): {str(enriched.get('website_content'))[:200]}...")
    print(f"Keywords Headings Found: {enriched.get('headings')}")
    print(f"Social Links Found: {enriched.get('social_links')}")
    print(f"Company Overview Snippets (count): {len(enriched.get('company_overview_snippets', []))}")
    print(f"Recent News Snippets (count): {len(enriched.get('recent_news_snippets', []))}")
    print("-------------------------\n")

    # Assert correct structure
    required_keys = [
        "website_title", "meta_description", "website_content", "headings",
        "social_links", "company_overview_snippets", "recent_news_snippets", "enrichment_status"
    ]
    missing = [k for k in required_keys if k not in enriched]
    if missing:
        print(f"FAIL: Missing keys in result: {missing}")
        sys.exit(1)
    else:
        print("PASS: Enriched dictionary contains all required keys with correct structure.")
        sys.exit(0)

if __name__ == "__main__":
    asyncio.run(main())
