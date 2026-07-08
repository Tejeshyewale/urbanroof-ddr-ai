"""
Pydantic models for conflict detection results.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ConflictItem(BaseModel):
    """
    A single detected conflict between inspection and thermal reports.
    
    Attributes:
        conflict_id: Unique ID.
        conflict_type: Category of conflict.
        description: Human-readable conflict description.
        inspection_value: Value from inspection report.
        thermal_value: Value from thermal report.
        field_name: Which field caused the conflict.
        severity: How critical this conflict is.
        resolution_hint: Suggested resolution approach.
    """

    conflict_id: str = Field(..., description="Unique conflict identifier")
    conflict_type: str = Field(
        ...,
        description="Type: 'date_mismatch', 'room_name', 'property_id', "
                    "'missing_inspection', 'missing_thermal', 'missing_image', "
                    "'contradicting_observation', 'unknown_section'",
    )
    description: str = Field(..., description="Human-readable description")
    inspection_value: Optional[Any] = Field(
        default=None, description="Value from inspection report"
    )
    thermal_value: Optional[Any] = Field(
        default=None, description="Value from thermal report"
    )
    field_name: Optional[str] = Field(
        default=None, description="Which field caused conflict"
    )
    severity: str = Field(
        default="Medium",
        description="Conflict severity: Low, Medium, High, Critical",
    )
    resolution_hint: Optional[str] = Field(
        default=None, description="Suggested resolution"
    )


class MissingDataItem(BaseModel):
    """
    Represents a missing data point in either report.
    
    Attributes:
        item_id: Unique ID.
        field: Which field is missing.
        source: Which report is missing it.
        context: Where we expected this data.
        impact: How this affects the DDR.
    """

    item_id: str = Field(..., description="Unique missing data identifier")
    field: str = Field(..., description="Missing field name")
    source: str = Field(..., description="'inspection', 'thermal', or 'both'")
    context: Optional[str] = Field(
        default=None, description="Where we expected this"
    )
    impact: Optional[str] = Field(
        default=None, description="Impact on DDR quality"
    )


class ConflictReport(BaseModel):
    """
    Full conflict analysis between inspection and thermal reports.
    
    Attributes:
        total_conflicts: Total number of conflicts detected.
        conflicts: List of all detected conflicts.
        missing_data: List of missing data points.
        summary: Overall conflict summary.
        data_quality_score: 0-100 score of data quality.
    """

    total_conflicts: int = Field(default=0)
    conflicts: List[ConflictItem] = Field(default_factory=list)
    missing_data: List[MissingDataItem] = Field(default_factory=list)
    summary: str = Field(default="", description="Conflict summary")
    data_quality_score: float = Field(
        default=100.0, description="0-100 data quality score"
    )
