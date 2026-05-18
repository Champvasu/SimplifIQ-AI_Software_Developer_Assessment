"""
backend/report_generator.py – Asynchronous Company Report Generation Engine.

This module leverages the Google Gemini AI 1.5 Flash models to construct deeply personalized
corporate audit reports matching a strict JSON schema. Implements self-healing retry strategies,
stricter formatting bounds, clean-up extractors, programmatic list structures, and datetime timestamps.
"""

import json
import logging
import os
from datetime import datetime
from typing import Any, Dict
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("simplifiq.report_generator")

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")

# RETRY: Choose two standard aliases to guard against regional Google Cloud endpoint mismatches
PRIMARY_MODEL = "gemini-2.5-flash"
FALLBACK_MODEL = "gemini-flash-latest"

GENERATION_CONFIG = {
    "temperature": 0.7,
    "max_output_tokens": 8192,
    "response_mime_type": "application/json"  # Enforces pure JSON output structurally
}


# ─── Prompt Builder Helper ────────────────────────────────────────────────────
def _build_prompt(lead_data: dict, enriched_data: dict) -> str:
    """
    Assembles lead demographics and scraped internet intelligence into a detailed prompt.

    Aggregates profile fields, homepage text extractions, social anchors, heading contexts,
    and recent SerpAPI search results into a professional consultant instruction.

    Args:
        lead_data (dict): Validated lead form dictionary.
        enriched_data (dict): Captured web scraper and SerpAPI snippets.

    Returns:
        str: Fully formatted text prompt ready to be sent to Gemini.
    """
    company_name = lead_data.get("company_name", "Unknown Company")
    website = str(lead_data.get("company_website", "N/A"))
    industry = lead_data.get("industry", "Unknown Industry")
    size = lead_data.get("company_size", "N/A")
    full_name = lead_data.get("full_name", "Lead")
    role = lead_data.get("role", "N/A")
    message = lead_data.get("message", "None provided.")

    web_title = enriched_data.get("website_title", "N/A")
    meta_desc = enriched_data.get("meta_description", "N/A")
    web_content = enriched_data.get("website_content", "N/A")
    headings = ", ".join(enriched_data.get("headings", [])) or "None found."
    socials = str(enriched_data.get("social_links", {}))
    enrichment_status = enriched_data.get("enrichment_status", "failed")

    overview_snippets = "\n".join(
        [f"- {s}" for s in enriched_data.get("company_overview_snippets", [])]
    ) or "No search overview snippets available."
    
    news_snippets = "\n".join(
        [f"- {s}" for s in enriched_data.get("recent_news_snippets", [])]
    ) or "No search news snippets available."

    return f"""
You are a senior business consultant. Generate a deeply personalized audit report for {company_name} based on the following inbound lead details and captured web intelligence.

## Lead Information:
- Contact Name: {full_name}
- Job Title / Role: {role}
- Company Name: {company_name}
- Website URL: {website}
- Industry: {industry}
- Company Size: {size}
- Inbound Message / Needs: {message}

## Scraped Website Intelligence:
- Homepage Title: {web_title}
- Homepage Meta Description: {meta_desc}
- Heading Context (Product/Service matching): {headings}
- Social Media Links found: {socials}
- Home Page text content (first 2,000 chars):
{web_content}

## External Intelligence Search Results (SerpAPI):
- Status of enrichment: {enrichment_status}
- Company Overview snippets:
{overview_snippets}
- Recent news snippets (2024 context):
{news_snippets}

## Guidelines for Report:
- Act as a senior business consultant.
- Analyze the information carefully to identify actual business goals, products, and target audience.
- Generate a deeply personalized audit report tailored to {company_name}.
- Highlight practical opportunities for workflow automation, AI solutions, customer outreach, and operational performance.

## Output Format:
You MUST return ONLY valid JSON matching the exact schema below. Do not wrap the output in markdown codeblocks (like ```json ... ```), do not use backticks, do not write comments, and do not write any preamble or postamble. The response must start with {{ and end with }}.

Schema:
{{
  "company_snapshot": {{
    "what_they_do": "Detailed, highly specific explanation of what the company does based on their site and snippets",
    "market_position": "Analysis of where they sit in their market (market leader, niche player, high growth)",
    "target_audience": "Who they sell to and serve (e.g., enterprise B2B, local businesses, direct consumer)"
  }},
  "industry_challenges": [
    {{"challenge": "Specific, practical challenge 1", "impact": "Impact of this challenge"}},
    {{"challenge": "Specific, practical challenge 2", "impact": "Impact of this challenge"}},
    {{"challenge": "Specific, practical challenge 3", "impact": "Impact of this challenge"}}
  ], 
  "opportunity_analysis": [
    {{"opportunity": "Specific growth/automation opportunity 1", "potential_impact": "Impact of capturing this"}},
    {{"opportunity": "Specific growth/automation opportunity 2", "potential_impact": "Impact of capturing this"}},
    {{"opportunity": "Specific growth/automation opportunity 3", "potential_impact": "Impact of capturing this"}}
  ],  
  "recommendations": [
    {{"title": "Recommendation 1", "description": "What to do and why", "priority": "High"}},
    {{"title": "Recommendation 2", "description": "What to do and why", "priority": "Medium"}},
    {{"title": "Recommendation 3", "description": "What to do and why", "priority": "Low"}},
    {{"title": "Recommendation 4", "description": "What to do and why", "priority": "High"}}
  ], 
  "next_steps": [
    {{"step": "Actionable step 1", "timeline": "Immediate (1-2 weeks)"}},
    {{"step": "Actionable step 2", "timeline": "Short-term (30 days)"}},
    {{"step": "Actionable step 3", "timeline": "Mid-term (60-90 days)"}}
  ], 
  "key_metrics": [
    {{"metric": "Metric 1", "why_it_matters": "Why they should track this"}},
    {{"metric": "Metric 2", "why_it_matters": "Why they should track this"}},
    {{"metric": "Metric 3", "why_it_matters": "Why they should track this"}}
  ],  
  "personalized_opening": "A warm, professional 2-3 sentence greeting addressing {full_name} by name, referencing {company_name} and their role, and noting their specific interest or message.",
  "executive_summary": "A 3-4 sentence comprehensive, high-level summary of the entire audit and strategic growth roadmap."
}}
"""


# ─── Cleaning & Sanitization ──────────────────────────────────────────────────
def _clean_json_response(text: str) -> str:
    """
    Strips raw codeblock fences, pulls pure JSON from enclosing braces,
    and sanitizes trailing commas to ensure robust decoding.

    Removes any surrounding markdown backticks (```json) that the model might
    appended, and isolates the core character sequence between outer braces.

    Args:
        text (str): The raw output string returned by Gemini.

    Returns:
        str: Cleansed JSON string structure.
    """
    text = text.strip()
    
    # NOTE: Manually slice away trailing/leading markdown fences if present
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    # Find matching brace boundaries to guarantee valid parsing bounds
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1:
        text = text[first_brace:last_brace + 1]

    # Robustly strip trailing commas from arrays and objects
    import re
    text = re.sub(r',\s*([\]}])', r'\1', text)
    return text


# ─── Schema Validation ────────────────────────────────────────────────────────
def _validate_and_fill_defaults(data: dict, lead_data: dict) -> dict:
    """
    Validates generated JSON values and guarantees strict list lengths.

    Compares the generated dictionary against exact item expectations (e.g. 3 challenges,
    4 recommendations, 3 next steps) and populates sensible fallbacks if missing.

    Args:
        data (dict): The parsed response dictionary from Gemini.
        lead_data (dict): Input parameters to personalize dynamic defaults.

    Returns:
        dict: The verified, fully populated report dictionary.
    """
    if not isinstance(data, dict):
        data = {}

    # Verify and safeguard company snapshot structure
    if "company_snapshot" not in data or not isinstance(data["company_snapshot"], dict):
        data["company_snapshot"] = {}
    snap = data["company_snapshot"]
    snap.setdefault("what_they_do", f"{lead_data.get('company_name')} is an active company operating in the {lead_data.get('industry')} sector.")
    snap.setdefault("market_position", "Growing competitor capturing digital market share.")
    snap.setdefault("target_audience", "B2B and B2C clients looking for specialized services.")

    # List validation helper to enforce exact array item counts
    def validate_list_length(key: str, length: int, default_item: Dict[str, str]):
        if key not in data or not isinstance(data[key], list):
            data[key] = []
        for i in range(len(data[key])):
            if not isinstance(data[key][i], dict):
                data[key][i] = default_item
        # Pad with default items if generated list falls short
        while len(data[key]) < length:
            data[key].append(default_item)
        # Truncate to exact length expectation to prevent layout overflow
        data[key] = data[key][:length]

    validate_list_length(
        "industry_challenges", 3,
        {"challenge": "Increasing digital competition", "impact": "Higher acquisition costs and lower organic engagement."}
    )
    validate_list_length(
        "opportunity_analysis", 3,
        {"opportunity": "Process automation & integration", "potential_impact": "Enhanced lead conversion and reduced sales response time."}
    )
    validate_list_length(
        "recommendations", 4,
        {"title": "Automate sales response workflows", "description": "Revamp lead capture forms and follow-ups.", "priority": "High"}
    )
    validate_list_length(
        "next_steps", 3,
        {"step": "Schedule strategy call with team", "timeline": "Next 1-2 weeks"}
    )
    validate_list_length(
        "key_metrics", 3,
        {"metric": "Response time (Speed to Lead)", "why_it_matters": "Direct driver of conversion rates and satisfaction."}
    )

    full_name = lead_data.get("full_name", "there")
    company_name = lead_data.get("company_name", "your company")
    industry = lead_data.get("industry", "your sector")

    # Enforce basic fallback copy for open text values
    data.setdefault(
        "personalized_opening",
        f"Hi {full_name}, thank you for connecting with us! We have completed a comprehensive digital audit "
        f"for {company_name} to help you identify key process and workflow bottlenecks."
    )
    data.setdefault(
        "executive_summary",
        f"This strategic analysis reviews {company_name}'s digital positioning within the {industry} industry. "
        f"By addressing immediate operational challenges and deploying targeted solutions, you can drive better conversions "
        f"and streamline internal processes."
    )

    return data


# ─── Fallback Generative Logic ────────────────────────────────────────────────
def basic_fallback_report(lead_data: dict) -> dict:
    """
    Assembles a completely structured fallback report when Gemini is unreachable.

    Uses dynamic client mappings to create a readable assessment database locally.

    Args:
        lead_data (dict): The inbound form dictionary.

    Returns:
        dict: Standardized compliant fallback assessment.
    """
    logger.warning("Generating basic fallback report due to Gemini service interruption.")
    fallback = basic_fallback_report_structure(lead_data)
    fallback["fallback"] = True
    return fallback


def basic_fallback_report_structure(lead_data: dict) -> dict:
    """
    Defines the structural blueprint for fallback reports.

    Args:
        lead_data (dict): Form details.

    Returns:
        dict: Blueprint data mapping.
    """
    full_name = lead_data.get("full_name", "there")
    company_name = lead_data.get("company_name", "your company")
    industry = lead_data.get("industry", "your sector")
    role = lead_data.get("role", "your role")

    return {
        "company_snapshot": {
            "what_they_do": f"An active enterprise operating within the {industry} sector.",
            "market_position": "Growing competitor leveraging digital channels to acquire customers.",
            "target_audience": "B2B/B2C demographics searching for specialized industry solutions."
        },
        "industry_challenges": [
            {"challenge": "Increasing digital competition", "impact": "Higher customer acquisition costs and reduced customer loyalty."},
            {"challenge": "Rising operational complexity", "impact": "Inefficiencies in service delivery and slower response times."},
            {"challenge": "Rapidly shifting customer expectations", "impact": "Difficulty in maintaining consistent customer satisfaction levels."}
        ],
        "opportunity_analysis": [
            {"opportunity": "Process automation & AI integration", "potential_impact": "Significant reduction in operational overhead and faster execution."},
            {"opportunity": "Targeted personalized outreach", "potential_impact": "Enhanced conversion rates and higher customer lifetime value."},
            {"opportunity": "Data-driven performance tracking", "potential_impact": "Better allocation of marketing resources and higher ROI."}
        ],
        "recommendations": [
            {"title": "Automate Core Workflow processes", "description": "Integrate software to streamline customer interactions and follow-ups.", "priority": "High"},
            {"title": "Revamp online messaging & positioning", "description": "Highlight unique value propositions clearly on your homepage.", "priority": "High"},
            {"title": "Implement customer feedback loops", "description": "Regularly collect and act on feedback to improve customer retention.", "priority": "Medium"},
            {"title": "Upgrade tracking & analytics", "description": "Monitor critical KPIs daily to steer operational choices.", "priority": "Medium"}
        ],
        "next_steps": [
            {"step": "Schedule a detailed strategy call", "timeline": "Next 1-2 weeks"},
            {"step": "Audit internal lead response times", "timeline": "Next 30 days"},
            {"step": "Formulate a concrete process roadmap", "timeline": "Next 60 days"}
        ],
        "key_metrics": [
            {"metric": "Response Time / Speed to Lead", "why_it_matters": "Faster follow-ups directly correlate with higher conversions."},
            {"metric": "Customer Acquisition Cost (CAC)", "why_it_matters": "Determines the financial efficiency of expansion efforts."},
            {"metric": "Customer Retention Rate", "why_it_matters": "Sustains long-term growth and reduces reliance on paid ads."}
        ],
        "personalized_opening": f"Hi {full_name}, thank you for reaching out. As the {role} at {company_name}, we understand your goals and have designed this tailored audit of {company_name} in the {industry} sector to highlight your primary growth paths.",
        "executive_summary": f"This business intelligence report outlines a comprehensive audit of {company_name} in the {industry} space. By identifying key challenges and growth opportunities, we have structured actionable recommendations to scale your operations efficiently."
    }


# ─── LLM Driver Call ──────────────────────────────────────────────────────────
def _call_gemini_with_model(model_name: str, prompt: str) -> str:
    """
    Executes raw Generative Model calls to Google's Gemini endpoint.

    Args:
        model_name (str): The specific engine model to target.
        prompt (str): Prompt text payload.

    Returns:
        str: Raw output string.

    Raises:
        ValueError: If Gemini returns an empty response body.
    """
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name=model_name,
        generation_config=GENERATION_CONFIG
    )
    response = model.generate_content(prompt)
    if not response.text:
        raise ValueError("Gemini returned empty response body.")
    return response.text


# ─── Public Generator Interface ───────────────────────────────────────────────
def generate_report(lead_data: dict, enriched_data: dict) -> dict:
    """
    Main entry point. Assembles prompt, invokes Gemini, handles validation,
    retries, and fallback states.

    Attempts to call gemini-1.5-flash first. If a connection/model 404 error occurs,
    automatically retries on gemini-flash-latest with a strict JSON format reminder.

    Args:
        lead_data (dict): Lead form demographics.
        enriched_data (dict): Scraping intelligence.

    Returns:
        dict: Standardized report dictionary populated with generated or fallback text.
    """
    # FALLBACK: Use basic template if no Gemini key is provided
    if not GEMINI_API_KEY:
        logger.error("GEMINI_API_KEY not configured. Falling back.")
        fallback = basic_fallback_report(lead_data)
        fallback["generated_at"] = datetime.utcnow().isoformat() + "Z"
        return fallback

    prompt = _build_prompt(lead_data, enriched_data)
    
    # ── Attempt 1 (Primary Model Execution) ──
    try:
        logger.info(f"Attempting report generation using model: {PRIMARY_MODEL}")
        raw_resp = _call_gemini_with_model(PRIMARY_MODEL, prompt)
        clean_resp = _clean_json_response(raw_resp)
        data = json.loads(clean_resp, strict=False)
        validated = _validate_and_fill_defaults(data, lead_data)
        validated["fallback"] = False
        # Inject standard ISO UTC timestamp
        validated["generated_at"] = datetime.utcnow().isoformat() + "Z"
        logger.info("Successfully generated and validated report on Attempt 1.")
        return validated
    except Exception as exc:
        logger.warning(f"Attempt 1 with {PRIMARY_MODEL} failed: {exc}. Retrying with fallback model or stricter prompt...")

    # ── Attempt 2 (RETRY: Stricter Prompt + Fallback Model) ──
    strict_prompt = prompt + "\n\nCRITICAL REMINDER: You MUST return ONLY raw JSON starting with '{' and ending with '}'. Do not include any other characters."
    try:
        logger.info(f"Attempting report generation retry using model: {FALLBACK_MODEL}")
        raw_resp = _call_gemini_with_model(FALLBACK_MODEL, strict_prompt)
        clean_resp = _clean_json_response(raw_resp)
        data = json.loads(clean_resp, strict=False)
        validated = _validate_and_fill_defaults(data, lead_data)
        validated["fallback"] = False
        validated["generated_at"] = datetime.utcnow().isoformat() + "Z"
        logger.info("Successfully generated and validated report on Attempt 2 (Retry).")
        return validated
    except Exception as exc2:
        logger.error(f"Attempt 2 (Retry) failed: {exc2}. Proceeding with basic fallback report.")

    # ── Final Fallback Execution ──
    fallback = basic_fallback_report(lead_data)
    fallback["generated_at"] = datetime.utcnow().isoformat() + "Z"
    return fallback
