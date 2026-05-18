"""
backend/pdf_creator.py – Professional PDF Report Creator Engine.

This module renders templates/report.html via Jinja2 and compiles it into a beautiful vector
A4 PDF report stored inside the pdfs/ output directory. Leverages a resilient dual-mode compilation
strategy (Python weasyprint binding -> Standalone subprocess weasyprint.exe compile) to ensure 
absolute execution safety on Windows environments.
"""

import logging
import os
import re
import subprocess
import traceback
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader

load_dotenv()

logger = logging.getLogger("simplifiq.pdf_creator")

# ─── Directory Resolution ─────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
PDFS_DIR = BASE_DIR / "pdfs"

# Guarantee the output directory is available
PDFS_DIR.mkdir(parents=True, exist_ok=True)


# ─── Filename Sanitization Helper ──────────────────────────────────────────────
def _sanitize_filename(name: str) -> str:
    """
    Sanitizes raw string inputs to create safe, cross-platform filename slugs.

    Replaces standard spaces with underscores and strips away any non-alphanumeric,
    dash, or underscore characters using regular expressions.

    Args:
        name (str): The raw string parameter (e.g. company_name).

    Returns:
        str: Cleansed, lowercase-compatible safe filename slug.
    """
    # Swap whitespaces for clean directory underscores
    clean_name = name.strip().replace(" ", "_")
    # Strip any characters that are not alphanumeric, dash, or underscore
    return re.sub(r"[^a-zA-Z0-9_\-]", "", clean_name)


# ─── Public PDF Compiler Interface ────────────────────────────────────────────
def create_pdf(report_data: dict, lead_data: dict) -> str:
    """
    Renders the HTML report template and compiles it into a physical PDF file.

    Pulls report context, formats current time details, populates Jinja2 templates,
    and runs the WeasyPrint compiler. Implements double compile attempts (library first,
    then subprocess weasyprint.exe) to protect against local GTK runtime DLL issues.

    Args:
        report_data (dict): The generated Gemini intelligence dictionary.
        lead_data (dict): User demographics for header placement.

    Returns:
        str: The absolute path to the generated PDF document.

    Raises:
        Exception: If compilation fails across both library and standalone sub-compilers.
    """
    logger.info("Initializing PDF compilation workflow...")
    temp_html_path = None
    
    try:
        # 1. Initialize Jinja2 loading boundaries
        env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
        template = env.get_template("report.html")

        # 2. Format localized system date strings
        current_time = datetime.now()
        formatted_date = current_time.strftime("%d %B %Y")

        # 3. Context Variables mapping exactly to templates/report.html
        context = {
            "report": report_data,
            "lead": lead_data,
            "generated_date": formatted_date
        }

        # 4. Renders templated string in memory
        rendered_html = template.render(**context)
        logger.info("Jinja2 template successfully rendered to HTML string.")

        # 5. Build dynamic outputs
        company_slug = _sanitize_filename(lead_data.get("company_name", "unknown"))
        timestamp = current_time.strftime("%Y%m%d_%H%M%S")
        filename = f"{company_slug}_{timestamp}.pdf"
        output_path = PDFS_DIR / filename
        absolute_output_path = str(output_path.resolve())

        # 6. Save temporary HTML document for standalone compiler compatibility
        temp_html_path = BASE_DIR / f"temp_{company_slug}_{timestamp}.html"
        temp_html_path.write_text(rendered_html, encoding="utf-8")

        compiled = False

        # ── Mode A: Try Standard python-weasyprint Library Binding ─────────────────
        try:
            logger.info("Attempting compilation using python-weasyprint library...")
            from weasyprint import HTML
            html_engine = HTML(string=rendered_html, base_url=str(TEMPLATES_DIR))
            html_engine.write_pdf(absolute_output_path)
            # Verify file was written and contains active data
            if os.path.exists(absolute_output_path) and os.path.getsize(absolute_output_path) > 0:
                logger.info("Successfully compiled PDF using python-weasyprint library!")
                compiled = True
        except Exception as exc:
            # FALLBACK: Catch typical "libpango-1.0-0" DLL load exceptions on Windows
            logger.warning(
                f"Python weasyprint library failed (likely due to missing Pango/GTK DLLs): {exc}. "
                "Falling back to standalone weasyprint.exe..."
            )

        # ── Mode B: Standalone weasyprint.exe Fallback Subprocess ────────────────
        if not compiled:
            # Check in backend/weasyprint-windows (relative to parent or root)
            standalone_exe = BASE_DIR / "backend" / "weasyprint-windows" / "dist" / "weasyprint.exe"
            if not standalone_exe.exists():
                standalone_exe = BASE_DIR / "weasyprint-windows" / "dist" / "weasyprint.exe"

            if standalone_exe.exists():
                logger.info(f"Running standalone WeasyPrint compiler: {standalone_exe}")
                cmd = [str(standalone_exe), str(temp_html_path), absolute_output_path]
                
                # NOTE: Prevent standard CLI terminal flashing on Windows environments
                creationflags = 0
                if os.name == 'nt':
                    creationflags = 0x08000000  # CREATE_NO_WINDOW
                
                result = subprocess.run(
                    cmd, 
                    capture_output=True, 
                    text=True, 
                    creationflags=creationflags,
                    timeout=45.0
                )
                
                if os.path.exists(absolute_output_path) and os.path.getsize(absolute_output_path) > 0:
                    logger.info("Successfully compiled PDF using standalone weasyprint.exe!")
                    compiled = True
                else:
                    logger.error(f"Standalone weasyprint.exe failed to write PDF. Stderr: {result.stderr}")
            else:
                logger.error(f"Standalone weasyprint.exe was not found at expected path: {standalone_exe}")

        # Garbage collect temp html files from disk
        if temp_html_path and temp_html_path.exists():
            try:
                temp_html_path.unlink()
            except Exception:
                pass

        if not compiled:
            raise Exception("PDF compilation failed in both library mode and standalone fallback mode.")

        return absolute_output_path

    except Exception as exc:
        err_msg = f"Failed to generate PDF via compiled pipeline: {exc}"
        logger.error(f"{err_msg}\n{traceback.format_exc()}")
        
        # NOTE: Make sure garbage collection is executed even during fatal crashes
        if temp_html_path and temp_html_path.exists():
            try:
                temp_html_path.unlink()
            except Exception:
                pass
                
        raise Exception(err_msg) from exc
