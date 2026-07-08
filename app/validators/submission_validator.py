"""
Submission Validator.

Verifies the repository structure for submission readiness.
"""

import os
from pathlib import Path
from typing import Dict, Any

class SubmissionValidator:
    """Verifies repository structure and output files."""
    
    def validate(self, workspace_path: str, docx_path: str, pdf_path: str, metadata_path: str) -> Dict[str, Any]:
        """
        Check that all required submission artifacts exist.
        """
        root = Path(workspace_path)
        
        checks = [
            ("README.md exists", (root / "README.md").exists()),
            ("requirements.txt exists", (root / "requirements.txt").exists()),
            ("main.py exists", (root / "main.py").exists()),
            ("tests exist", (root / "tests").exists() and len(list((root / "tests").glob("*.py"))) > 0),
            ("Generated DOCX exists", Path(docx_path).exists() if docx_path else False),
            ("Generated PDF exists", Path(pdf_path).exists() if pdf_path else False),
            ("report_metadata.json exists", Path(metadata_path).exists() if metadata_path else False),
        ]
        
        passed_all = all(c[1] for c in checks)
        
        return {
            "passed": passed_all,
            "checks": [{"name": name, "passed": passed} for name, passed in checks]
        }
