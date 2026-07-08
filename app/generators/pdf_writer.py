"""
PDF Writer for DDR System.

Converts DOCX to PDF using LibreOffice as primary engine.
Uses ReportLab as a graceful fallback if LibreOffice is unavailable.
"""

import os
import subprocess
from pathlib import Path
from typing import Optional

from app.models.ddr import DDRReport
from app.utils.logger import get_logger


class PdfWriter:
    """Handles DOCX to PDF conversion with fallbacks."""
    
    def __init__(self) -> None:
        self._logger = get_logger(self.__class__.__name__)
        
    def write(self, docx_path: str, report: Optional[DDRReport] = None) -> Optional[str]:
        """
        Convert DOCX to PDF.
        
        Args:
            docx_path: Path to the generated DOCX file.
            report: The DDRReport object (required for ReportLab fallback).
            
        Returns:
            str: Path to the generated PDF file, or None if failed.
        """
        docx_file = Path(docx_path)
        pdf_file = docx_file.with_suffix(".pdf")
        
        if not docx_file.exists():
            self._logger.error("DOCX file not found: %s", docx_path)
            return None
            
        # Attempt 1: LibreOffice
        self._logger.info("Attempting LibreOffice PDF conversion...")
        if self._convert_via_libreoffice(docx_file, pdf_file.parent):
            if pdf_file.exists():
                self._logger.info("Successfully converted PDF via LibreOffice: %s", pdf_file)
                return str(pdf_file)
                
        # Attempt 2: ReportLab Fallback
        self._logger.warning("LibreOffice conversion failed. Falling back to ReportLab...")
        if report:
            fallback_pdf = self._convert_via_reportlab(report, str(pdf_file))
            if fallback_pdf:
                self._logger.info("Successfully generated PDF via ReportLab fallback: %s", fallback_pdf)
                return fallback_pdf
                
        self._logger.error("All PDF generation methods failed.")
        return None

    def _convert_via_libreoffice(self, docx_path: Path, output_dir: Path) -> bool:
        """Call soffice CLI to convert docx to pdf."""
        # Detect OS and set common soffice paths
        soffice_path = "soffice"
        if os.name == 'nt':  # Windows
            paths = [
                r"C:\Program Files\LibreOffice\program\soffice.exe",
                r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"
            ]
            for p in paths:
                if os.path.exists(p):
                    soffice_path = p
                    break
        
        try:
            cmd = [
                soffice_path,
                "--headless",
                "--convert-to", "pdf",
                "--outdir", str(output_dir),
                str(docx_path)
            ]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            if result.returncode == 0:
                return True
            else:
                self._logger.warning("LibreOffice error: %s", result.stderr.decode('utf-8', errors='ignore'))
                return False
        except Exception as e:
            self._logger.warning("LibreOffice not found or failed to execute: %s", e)
            return False

    def _convert_via_reportlab(self, report: DDRReport, output_path: str) -> Optional[str]:
        """Generate PDF using ReportLab as a fallback."""
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage, Table, TableStyle
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib import colors
            from app.utils.image_formatter import ImageFormatter
        except ImportError as e:
            self._logger.error("ReportLab not installed. Cannot use fallback: %s", e)
            return None
            
        try:
            doc = SimpleDocTemplate(output_path, pagesize=letter)
            styles = getSampleStyleSheet()
            h1 = styles['Heading1']
            h2 = styles['Heading2']
            normal = styles['Normal']
            
            formatter = ImageFormatter(max_width=500)  # Smaller for PDF
            
            story = []
            
            # Title
            story.append(Paragraph("Detailed Diagnostic Report", styles['Title']))
            story.append(Spacer(1, 12))
            story.append(Paragraph(f"Property ID: {report.section_1_property_summary.property_id}", normal))
            story.append(Paragraph("AI Generated Report (Fallback PDF Renderer)", normal))
            story.append(Spacer(1, 24))
            
            # Observations
            story.append(Paragraph("Area Observations", h1))
            for area in report.section_2_area_observations:
                story.append(Paragraph(area.area_name, h2))
                story.append(Paragraph(area.combined_description, normal))
                story.append(Spacer(1, 12))
                
                # Try to embed one image per area
                for img in area.images:
                    fmt_path = formatter.validate_and_format(img.filepath)
                    if fmt_path:
                        try:
                            rl_img = RLImage(fmt_path, width=400, height=300, preserveAspectRatio=True)
                            story.append(rl_img)
                            story.append(Spacer(1, 12))
                        except Exception as img_ex:
                            self._logger.warning("ReportLab failed to embed image %s: %s", fmt_path, img_ex)
                
            doc.build(story)
            return output_path
        except Exception as e:
            self._logger.error("ReportLab generation failed: %s", e)
            return None
