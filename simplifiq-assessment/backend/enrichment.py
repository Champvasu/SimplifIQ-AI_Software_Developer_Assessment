"""
backend/enrichment.py – Asynchronous Lead Enrichment Engine.

This module crawls company websites concurrently and queries Google Search via SerpAPI
to extract online meta structures, keywords in headings, social anchors, overview snippets,
and recent corporate news updates. Runs concurrently via asyncio task groupings.
"""

import asyncio
import logging
import os
from typing import Any, Dict, List
import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("simplifiq.enrichment")

SERPAPI_KEY: str = os.getenv("SERPAPI_KEY", "")
SERPAPI_BASE = "https://serpapi.com/search"

# NOTE: Spoof standard Chrome headers to bypass basic Cloudflare/anti-scraping rules
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


# ─── Web Scraper Helper (BS4 + httpx) ─────────────────────────────────────────
async def _scrape_website(url: str) -> Dict[str, Any]:
    """
    Asynchronously crawls and scrapes homepage headers, anchors, and body text.

    Establishes a temporary connection, downloads the raw index document,
    and uses BeautifulSoup to extract the page title, meta description, paragraphs,
    industry headings, and social networking anchors.

    Args:
        url (str): The target company website URL.

    Returns:
        Dict[str, Any]: Dictionary containing title, meta, text block, headings,
                        and social link paths. Returns empty dict on failure.
    """
    logger.info(f"Starting website scraping for URL: {url}")
    try:
        # Establish connection using structured async client with strict timeouts
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=HEADERS) as client:
            response = await client.get(url)
            
            if response.status_code != 200:
                logger.warning(f"Failed to scrape website {url} - Status Code: {response.status_code}")
                return {}

        soup = BeautifulSoup(response.text, "html.parser")
        
        # 1. Page Title
        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        
        # 2. Meta Description (check standard tag and OpenGraph properties)
        meta_desc = ""
        meta_tag = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
        if meta_tag and meta_tag.get("content"):
            meta_desc = str(meta_tag.get("content")).strip()

        # 3. All Paragraph text (restricted to first 2000 chars for prompt brevity)
        paragraphs = [p.get_text(strip=True) for p in soup.find_all("p")]
        full_text = " ".join(paragraphs)
        website_content = full_text[:2000].strip()

        # 4. About/Services/Product keywords found in headings (h1, h2, h3)
        headings_keywords = ["about", "service", "product", "pricing", "feature", "solution", "what we do", "who we are", "contact"]
        headings_found = []
        for level in ["h1", "h2", "h3"]:
            for tag in soup.find_all(level):
                tag_text = tag.get_text(strip=True)
                # Check if heading contains any product/service keyword
                if tag_text and any(kw in tag_text.lower() for kw in headings_keywords):
                    headings_found.append(tag_text)

        # 5. Social media links (extract standard LinkedIn and Twitter/X URLs)
        social_links = {}
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if "linkedin.com" in href.lower() and "linkedin" not in social_links:
                social_links["linkedin"] = href
            elif ("twitter.com" in href.lower() or "x.com" in href.lower()) and "twitter" not in social_links:
                social_links["twitter"] = href

        logger.info(f"Successfully scraped website {url}. Character count: {len(website_content)}")
        return {
            "website_title": title,
            "meta_description": meta_desc,
            "website_content": website_content,
            "headings": headings_found,
            "social_links": social_links
        }

    except httpx.TimeoutException:
        logger.warning(f"Timeout occurred while scraping website: {url}")
        return {}
    except Exception as exc:
        logger.warning(f"Error occurred while scraping website {url}: {exc}")
        return {}


# ─── SerpAPI Search Helper ────────────────────────────────────────────────────
async def _serpapi_search(query: str, is_news: bool = False) -> List[str]:
    """
    Queries Google via SerpAPI asynchronously and retrieves organic snippets.

    Flashes parameter configurations, connects to the search endpoint,
    resolves search payloads, and returns a short list of top organic results.

    Args:
        query (str): The search string (e.g. "{Company} latest news").
        is_news (bool): Flag indicating if we prioritize Google News results.

    Returns:
        List[str]: Clean list of text snippets. Returns empty list on failure.
    """
    if not SERPAPI_KEY:
        logger.warning("SerpAPI key not configured in .env. Skipping SerpAPI enrichment step.")
        return []

    logger.info(f"Starting SerpAPI search for query: '{query}'")
    try:
        params = {
            "q": query,
            "api_key": SERPAPI_KEY,
            "engine": "google"
        }
        
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(SERPAPI_BASE, params=params)
            
            if response.status_code != 200:
                logger.warning(f"SerpAPI query '{query}' failed with status: {response.status_code}")
                return []
                
            data = response.json()
            
            # Check for API errors returned in successful HTTP responses
            if "error" in data:
                logger.warning(f"SerpAPI returned error for query '{query}': {data['error']}")
                return []

            snippets = []
            
            if is_news:
                # RETRY/FALLBACK: Grab Google News snippets first, fall back to organic search
                news_results = data.get("news_results", [])
                if news_results:
                    for news in news_results:
                        snippet = news.get("snippet", "")
                        if snippet:
                            snippets.append(snippet)
                            if len(snippets) == 2:
                                break
                
                # FALLBACK: Query standard search results if news snippets are insufficient
                if len(snippets) < 2:
                    organic_results = data.get("organic_results", [])
                    for result in organic_results:
                        snippet = result.get("snippet", "")
                        if snippet and snippet not in snippets:
                            snippets.append(snippet)
                            if len(snippets) == 2:
                                break
            else:
                # Grab the top 3 standard organic search result snippets
                organic_results = data.get("organic_results", [])
                for result in organic_results:
                    snippet = result.get("snippet", "")
                    if snippet:
                        snippets.append(snippet)
                        if len(snippets) == 3:
                            break

            logger.info(f"SerpAPI search for '{query}' successful. Found {len(snippets)} snippets.")
            return snippets

    except Exception as exc:
        logger.warning(f"Error occurred during SerpAPI search for query '{query}': {exc}")
        return []


# ─── Public Enrichment Coordinator ───────────────────────────────────────────
async def enrich_company(lead_data: dict) -> dict:
    """
    Enriches company data using website scraping and SerpAPI search.

    Attempts to scrape the company website and fetch search snippets concurrently.
    Both steps fail gracefully — pipeline continues even if enrichment fails.

    Args:
        lead_data (dict): Validated lead form data containing company_website
                          and company_name fields.

    Returns:
        dict: Enriched data containing website content, meta description,
              search snippets, and enrichment_status ("full"/"partial"/"failed").

    Note:
        Never raises exceptions — all failures are caught and logged internally.
    """
    url = str(lead_data.get("company_website", "")).strip()
    company_name = lead_data.get("company_name", "").strip()

    logger.info(f"Starting full company enrichment pipeline for '{company_name}' ({url})")

    # Group all scraper and search futures to run concurrently
    scrape_task = _scrape_website(url)
    overview_task = _serpapi_search(f"{company_name} company overview", is_news=False)
    news_task = _serpapi_search(f"{company_name} latest news 2024", is_news=True)

    scrape_result, overview_snippets, news_snippets = await asyncio.gather(
        scrape_task, overview_task, news_task
    )

    # Assess execution success status for both subsystems
    website_success = bool(scrape_result)
    serpapi_success = bool(overview_snippets or news_snippets)

    # Establish descriptive overall pipeline status
    if website_success and serpapi_success:
        enrichment_status = "full"
    elif website_success or serpapi_success:
        enrichment_status = "partial"
    else:
        enrichment_status = "failed"

    logger.info(
        f"Enrichment completed for '{company_name}'. Status: {enrichment_status} "
        f"(Website: {'Success' if website_success else 'Fail'}, "
        f"SerpAPI: {'Success' if serpapi_success else 'Fail'})"
    )

    return {
        "website_title": scrape_result.get("website_title", ""),
        "meta_description": scrape_result.get("meta_description", ""),
        "website_content": scrape_result.get("website_content", ""),
        "headings": scrape_result.get("headings", []),
        "social_links": scrape_result.get("social_links", {}),
        "company_overview_snippets": overview_snippets,
        "recent_news_snippets": news_snippets,
        "enrichment_status": enrichment_status
    }
