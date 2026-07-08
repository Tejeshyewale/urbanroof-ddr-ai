"""
Pydantic models for the final DDR (Detailed Diagnostic Report).
"""

from typing import Dict, List, Optional
from enum import Enum
from pydantic import BaseModel, Field

from .image import ExtractedImage
from .conflict import ConflictReport


class SeverityLevel(str, Enum):
    """Severity classification levels."""

    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class PropertyIssueSummary(BaseModel):
    """
    Section 1: Executive summary of all property issues.
    """

    property_address: str = Field(default="Not Available")
    property_type: str = Field(default="Not Available")
    property_id: str = Field(default="Not Available")
    inspection_date: str = Field(default="Not Available")
    thermal_date: str = Field(default="Not Available")
    inspector: str = Field(default="Not Available")
    total_issues: int = Field(default=0)
    critical_issues: int = Field(default=0)
    high_issues: int = Field(default=0)
    medium_issues: int = Field(default=0)
    low_issues: int = Field(default=0)
    overall_condition: str = Field(default="Not Available")
    executive_summary: str = Field(default="Not Available")


class SeverityAssessment(BaseModel):
    """
    Severity assessment for a single area observation.
    """

    level: SeverityLevel = Field(default=SeverityLevel.MEDIUM)
    score: int = Field(default=50, description="0-100 severity score")
    reasoning: str = Field(default="")
    risk_factors: List[str] = Field(default_factory=list)


class RecommendedAction(BaseModel):
    """
    A single recommended action.
    """

    action_id: str = Field(..., description="Unique action ID")
    priority: int = Field(default=1, description="1=highest priority")
    action: str = Field(..., description="Recommended action")
    evidence_basis: str = Field(
        default="", description="Evidence supporting this recommendation"
    )
    timeline: str = Field(default="Not Available")
    estimated_impact: str = Field(default="Not Available")


class RootCause(BaseModel):
    """
    Root cause analysis for an area.
    """
    
    root_cause: str = Field(default="Not Available")
    confidence: float = Field(default=0.0)
    supporting_evidence: List[str] = Field(default_factory=list)


class AreaObservation(BaseModel):
    """
    Section 2: Area-wise observation for a single room/area.
    Now includes traceability (evidence pages, images, confidence).
    """

    area_id: str = Field(..., description="Unique area identifier")
    area_name: str = Field(..., description="Room or area name")
    inspection_findings: List[str] = Field(default_factory=list)
    thermal_findings: List[str] = Field(default_factory=list)
    combined_description: str = Field(default="Not Available")
    images: List[ExtractedImage] = Field(default_factory=list)
    
    # Nested analysis objects
    severity: SeverityAssessment = Field(default_factory=SeverityAssessment)
    root_cause_analysis: RootCause = Field(default_factory=RootCause)
    recommended_actions: List[RecommendedAction] = Field(default_factory=list)
    
    # Metadata
    has_inspection_data: bool = Field(default=False)
    has_thermal_data: bool = Field(default=False)
    
    # Traceability
    evidence_pages: List[int] = Field(default_factory=list)
    evidence_images: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, description="0.0 - 1.0 confidence score")


class AdditionalNote(BaseModel):
    """
    A single additional note for the DDR.
    """

    note_id: str = Field(..., description="Unique note ID")
    category: str = Field(default="General")
    content: str = Field(..., description="Note content")


class MissingInformationItem(BaseModel):
    """
    A single piece of missing information to flag in Section 7.
    """

    item_id: str = Field(..., description="Unique ID")
    field: str = Field(..., description="Missing information field")
    source: str = Field(default="Unknown")
    impact: str = Field(default="Not Available")


class DDRReport(BaseModel):
    """
    The complete generated DDR (Detailed Diagnostic Report).
    """

    report_id: str = Field(..., description="Unique report ID")
    generated_at: str = Field(..., description="ISO timestamp of generation")
    section_1_property_summary: PropertyIssueSummary = Field(
        default_factory=PropertyIssueSummary
    )
    section_2_area_observations: List[AreaObservation] = Field(
        default_factory=list
    )
    section_5_global_recommendations: List[RecommendedAction] = Field(
        default_factory=list
    )
    section_6_additional_notes: List[AdditionalNote] = Field(
        default_factory=list
    )
    section_7_missing_information: List[MissingInformationItem] = Field(
        default_factory=list
    )
    conflict_report: Optional[ConflictReport] = Field(default=None)
    data_sources: Dict[str, str] = Field(
        default_factory=dict,
        description="Source PDF filenames and metadata",
    )
