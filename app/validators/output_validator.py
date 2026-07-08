"""
Output Validator.

Analyzes the generated DOCX file for completeness and formatting.
"""

from typing import Dict, Any
from pathlib import Path
import os
try:
    from docx import Document
except ImportError:
    pass

class OutputValidator:
    """Verifies the generated DOCX."""
    
    def validate(self, docx_path: str) -> Dict[str, Any]:
        """Validate the DOCX file."""
        report = {
            "passed": False,
            "checks": [],
            "warnings": [],
            "errors": []
        }
        
        if not os.path.exists(docx_path):
            report["errors"].append("DOCX file does not exist.")
            return report
            
        try:
            doc = Document(docx_path)
            
            # Simple heuristic checks for headings
            text = "\n".join(p.text for p in doc.paragraphs)
            
            checks = [
                ("Cover Page Data", "Detailed Diagnostic Report" in text),
                ("Table of Contents", "Table of Contents" in text),
                ("Property Issue Summary", "3. Property Issue Summary" in text),
                ("Area-wise Observations", "4. Area-wise Observations" in text),
                ("Probable Root Cause", "5. Probable Root Cause" in text),
                ("Severity Assessment", "6. Severity Assessment" in text),
                ("Recommended Actions", "7. Recommended Actions" in text),
                ("Additional Notes", "8. Additional Notes" in text),
                ("Missing Information", "9. Missing or Unclear Information" in text),
                ("Appendix", "10. Appendix" in text),
            ]
            
            passed_all = True
            for name, is_present in checks:
                report["checks"].append({"name": name, "passed": is_present})
                if not is_present:
                    report["errors"].append(f"Missing section: {name}")
                    passed_all = False
                    
            report["passed"] = passed_all
            
        except Exception as e:
            report["errors"].append(f"Failed to read DOCX: {e}")
            
        return report
