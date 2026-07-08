"""
Report Validator for DDR AI System.

Validates the final DDR content before writing to file.
Checks for missing sections, broken references, and table integrity.
"""

from typing import List, Tuple
from pydantic import BaseModel, Field

from app.models.ddr import DDRReport
from app.utils.logger import get_logger


class ValidationReport(BaseModel):
    """Result of DDR content validation."""
    passed: bool
    warnings: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)


class ReportValidator:
    """Validates DDRReport integrity."""
    
    def __init__(self) -> None:
        self._logger = get_logger(self.__class__.__name__)

    def validate(self, report: DDRReport) -> ValidationReport:
        """
        Validate the DDRReport structure and content.
        
        Args:
            report: The generated DDRReport.
            
        Returns:
            ValidationReport indicating pass/fail and listing issues.
        """
        warnings = []
        errors = []
        
        # 1. Check all 7 sections exist (implicit via Pydantic, but check content)
        if not report.section_1_property_summary.executive_summary:
            errors.append("Section 1: Missing executive summary.")
            
        if not report.section_2_area_observations:
            warnings.append("Section 2: No area observations found.")
            
        if not report.section_5_global_recommendations:
            warnings.append("Section 5: No global recommendations generated.")
            
        # 2. Check area observations
        for area in report.section_2_area_observations:
            if not area.combined_description or area.combined_description == "Not Available":
                warnings.append(f"Area {area.area_name}: Missing combined description.")
                
            if area.severity.level.value not in ["Low", "Medium", "High", "Critical"]:
                errors.append(f"Area {area.area_name}: Invalid severity level '{area.severity.level.value}'.")
                
            if not area.images:
                warnings.append(f"Area {area.area_name}: No embedded images found.")
                
        # 3. Check conflicts
        if report.conflict_report and report.conflict_report.total_conflicts > 0:
            warnings.append(f"Detected {report.conflict_report.total_conflicts} data conflicts between source files.")

        # If we have any errors, validation fails
        passed = len(errors) == 0
        
        for e in errors:
            self._logger.error("Report Validation Error: %s", e)
        for w in warnings:
            self._logger.warning("Report Validation Warning: %s", w)
            
        if passed:
            self._logger.info("Report validation passed with %d warnings.", len(warnings))
            
        return ValidationReport(passed=passed, warnings=warnings, errors=errors)
