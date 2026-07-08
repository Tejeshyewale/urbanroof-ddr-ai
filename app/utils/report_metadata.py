"""
Report Metadata Generator for DDR AI System.

Generates `report_metadata.json` containing pipeline execution stats,
LLM configuration, quality scores, and file paths.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

from pydantic import BaseModel, Field

from app.models.ddr import DDRReport
from app.utils.logger import get_logger


class ReportMetadata(BaseModel):
    """Execution and quality metadata for a single report run."""
    
    execution_time_seconds: float
    llm_provider: str
    llm_model: str
    pipeline_version: str = "1.0.0"
    timestamp: str
    
    # Content Stats
    total_areas: int
    images_used: int
    images_missing: int
    conflicts_detected: int
    warnings: List[str]
    
    # Quality
    quality_score: float = Field(description="0-100 overall report quality score")
    
    # Outputs
    output_files: Dict[str, str]


class MetadataGenerator:
    """Calculates and writes report metadata."""
    
    def __init__(self, output_dir: str):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._logger = get_logger(self.__class__.__name__)
        
    def _calculate_quality_score(self, report: DDRReport, images_missing: int) -> float:
        """Calculate a 0-100 quality score for the DDR report."""
        score = 100.0
        
        # Deduct for missing information
        score -= (len(report.section_7_missing_information) * 5.0)
        
        # Deduct for missing images
        score -= (images_missing * 2.0)
        
        # Deduct based on conflict severity
        if report.conflict_report:
            score -= (report.conflict_report.total_conflicts * 3.0)
            
        return max(0.0, min(100.0, score))

    def generate(
        self, 
        report: DDRReport, 
        execution_time: float, 
        llm_provider: str, 
        llm_model: str,
        output_files: Dict[str, str],
        images_missing: int = 0,
        warnings: List[str] = None
    ) -> str:
        """
        Generate and save metadata JSON.
        
        Returns:
            str: Path to the generated metadata file.
        """
        warnings = warnings or []
        
        # Count total images used
        images_used = sum(len(area.images) for area in report.section_2_area_observations)
        
        quality_score = self._calculate_quality_score(report, images_missing)
        
        metadata = ReportMetadata(
            execution_time_seconds=round(execution_time, 2),
            llm_provider=llm_provider,
            llm_model=llm_model,
            timestamp=datetime.now(timezone.utc).isoformat(),
            total_areas=len(report.section_2_area_observations),
            images_used=images_used,
            images_missing=images_missing,
            conflicts_detected=report.conflict_report.total_conflicts if report.conflict_report else 0,
            warnings=warnings,
            quality_score=round(quality_score, 1),
            output_files=output_files
        )
        
        metadata_path = self._output_dir / "report_metadata.json"
        try:
            with open(metadata_path, "w", encoding="utf-8") as f:
                f.write(metadata.model_dump_json(indent=2))
            self._logger.info("Saved report metadata to %s", metadata_path)
            return str(metadata_path)
        except Exception as e:
            self._logger.error("Failed to write report metadata: %s", e)
            return ""
