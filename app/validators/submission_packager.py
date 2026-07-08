"""
Submission Packager.

Packages the required submission files.
"""

import os
import json
import shutil
from pathlib import Path
from app.utils.logger import get_logger

class SubmissionPackager:
    """Creates the final Submission package directory."""
    
    def __init__(self, workspace_root: str):
        self.root = Path(workspace_root)
        self.sub_dir = self.root / "Submission"
        self._logger = get_logger(self.__class__.__name__)
        
    def package(self, docx_path: str, pdf_path: str, metadata_path: str, val_json: dict) -> str:
        """Create the submission folder structure."""
        self.sub_dir.mkdir(exist_ok=True)
        (self.sub_dir / "Screenshots").mkdir(exist_ok=True)
        
        # Copy core files
        for f in ["README.md", "requirements.txt", "Loom_Script.md"]:
            src = self.root / f
            if src.exists():
                shutil.copy2(src, self.sub_dir / f)
                
        # Copy generated reports
        for f in [docx_path, pdf_path, metadata_path]:
            if f and Path(f).exists():
                shutil.copy2(f, self.sub_dir / Path(f).name)
                
        # Write validation JSON
        with open(self.sub_dir / "assignment_validation.json", "w", encoding="utf-8") as f:
            json.dump(val_json, f, indent=2)
            
        self._logger.info("Submission package created at: %s", self.sub_dir)
        return str(self.sub_dir)
