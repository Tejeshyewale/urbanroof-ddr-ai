"""
Pydantic models for individual and merged observations.
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from .image import ExtractedImage


class Observation(BaseModel):
    """
    A single observation extracted from one report (inspection or thermal).
    
    Attributes:
        observation_id: Unique ID for this observation.
        source: 'inspection' or 'thermal'.
        room_name: Room or area this observation belongs to.
        description: Full text description of the observation.
        issue_type: Categorized issue type (e.g., 'dampness', 'hotspot').
        severity_hint: Raw severity hint from source text.
        images: Images associated with this observation.
        page_number: Page where this observation was found.
        raw_text: Original unprocessed text.
    """

    observation_id: str = Field(..., description="Unique observation identifier")
    source: str = Field(..., description="'inspection' or 'thermal'")
    room_name: Optional[str] = Field(
        default=None, description="Room or area name"
    )
    description: str = Field(default="", description="Observation description")
    issue_type: Optional[str] = Field(
        default=None, description="Categorized issue type"
    )
    severity_hint: Optional[str] = Field(
        default=None, description="Raw severity from source"
    )
    images: List[ExtractedImage] = Field(
        default_factory=list, description="Associated images"
    )
    page_number: Optional[int] = Field(
        default=None, description="Source page number"
    )
    raw_text: str = Field(default="", description="Raw unprocessed text")


class MergedObservation(BaseModel):
    """
    Combined observation merging inspection + thermal evidence for one area.
    
    Attributes:
        merged_id: Unique ID for this merged observation.
        room_name: Room or area name.
        inspection_observation: Linked inspection observation, if any.
        thermal_observation: Linked thermal observation, if any.
        combined_description: AI-generated combined description.
        inspection_evidence: Key inspection evidence points.
        thermal_evidence: Key thermal evidence points.
        reasoning: Why these two observations were merged.
        images: All images (inspection + thermal) for this area.
        has_inspection_data: Whether inspection data exists.
        has_thermal_data: Whether thermal data exists.
    """

    merged_id: str = Field(..., description="Unique merged observation ID")
    room_name: str = Field(..., description="Room or area name")
    inspection_observation: Optional[Observation] = Field(default=None)
    thermal_observation: Optional[Observation] = Field(default=None)
    combined_description: str = Field(
        default="", description="Combined description"
    )
    inspection_evidence: List[str] = Field(
        default_factory=list, description="Key inspection evidence"
    )
    thermal_evidence: List[str] = Field(
        default_factory=list, description="Key thermal evidence"
    )
    reasoning: str = Field(
        default="", description="Reasoning for merge"
    )
    images: List[ExtractedImage] = Field(
        default_factory=list, description="All related images"
    )
    has_inspection_data: bool = Field(default=False)
    has_thermal_data: bool = Field(default=False)
