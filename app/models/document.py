"""
Pydantic models for inspection and thermal report documents.
"""

from datetime import date
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from .image import ExtractedImage


class RawPage(BaseModel):
    """
    Raw extracted content from a single PDF page.
    
    Attributes:
        page_number: 1-indexed page number.
        text: Full text extracted from this page.
        tables: List of tables found on this page.
        images: Images found on this page.
    """

    page_number: int = Field(..., description="1-indexed page number")
    text: str = Field(default="", description="Full page text")
    tables: List[List[List[Optional[str]]]] = Field(
        default_factory=list, description="Tables as nested lists"
    )
    images: List[ExtractedImage] = Field(
        default_factory=list, description="Images on this page"
    )


class DeviceMetadata(BaseModel):
    """
    Camera or device metadata embedded in inspection/thermal reports.
    
    Attributes:
        device_name: Name of inspection/thermal camera device.
        model: Device model number.
        serial_number: Device serial number.
        calibration_date: Last calibration date.
        operator: Name of person who performed inspection.
        firmware_version: Device firmware version.
        extra: Any other device fields found.
    """

    device_name: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)
    serial_number: Optional[str] = Field(default=None)
    calibration_date: Optional[str] = Field(default=None)
    operator: Optional[str] = Field(default=None)
    firmware_version: Optional[str] = Field(default=None)
    extra: Dict[str, Any] = Field(
        default_factory=dict, description="Additional device fields"
    )


class InspectionReport(BaseModel):
    """
    Structured representation of a parsed Inspection Report PDF.
    
    Attributes:
        source_filename: Original PDF filename.
        property_id: Property identifier, if found.
        property_address: Full property address string.
        property_type: Type of property (Apartment, Villa, etc.).
        inspection_date: Date of inspection.
        inspector_name: Name of inspector.
        pages: All extracted pages with text, tables, images.
        raw_observations: List of raw observation text blocks.
        room_names: Distinct room/area names found.
        images: All images extracted from this report.
        device_metadata: Any device information found.
        extra_metadata: Other key-value pairs from the report header.
    """

    source_filename: str = Field(..., description="PDF filename")
    property_id: Optional[str] = Field(default=None)
    property_address: Optional[str] = Field(default=None)
    property_type: Optional[str] = Field(default=None)
    inspection_date: Optional[str] = Field(default=None)
    inspector_name: Optional[str] = Field(default=None)
    pages: List[RawPage] = Field(default_factory=list)
    raw_observations: List[str] = Field(
        default_factory=list, description="Raw observation text blocks"
    )
    room_names: List[str] = Field(
        default_factory=list, description="All room/area names"
    )
    images: List[ExtractedImage] = Field(default_factory=list)
    device_metadata: Optional[DeviceMetadata] = Field(default=None)
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)


class ThermalReading(BaseModel):
    """
    A single thermal measurement data point.
    
    Attributes:
        location: Where this reading was taken.
        temperature_celsius: Temperature in Celsius.
        temperature_unit: Unit of temperature (C or F).
        hotspot: Whether this is identified as a hotspot.
        coldspot: Whether this is identified as a coldspot.
        emissivity: Emissivity value if available.
        context: Any additional context text.
    """

    location: Optional[str] = Field(default=None)
    temperature_celsius: Optional[float] = Field(default=None)
    temperature_unit: str = Field(default="C")
    hotspot: bool = Field(default=False)
    coldspot: bool = Field(default=False)
    emissivity: Optional[float] = Field(default=None)
    context: Optional[str] = Field(default=None)


class ThermalReport(BaseModel):
    """
    Structured representation of a parsed Thermal Report PDF.
    
    Attributes:
        source_filename: Original PDF filename.
        property_id: Property identifier, if found.
        property_address: Full property address.
        inspection_date: Date of thermal inspection.
        operator_name: Thermal inspector name.
        pages: All extracted pages.
        raw_observations: Raw thermal observation text blocks.
        room_names: Distinct rooms/areas mentioned.
        thermal_readings: Parsed temperature measurements.
        images: All extracted thermal images.
        device_metadata: Thermal camera metadata.
        extra_metadata: Other metadata from the report header.
    """

    source_filename: str = Field(..., description="PDF filename")
    property_id: Optional[str] = Field(default=None)
    property_address: Optional[str] = Field(default=None)
    inspection_date: Optional[str] = Field(default=None)
    operator_name: Optional[str] = Field(default=None)
    pages: List[RawPage] = Field(default_factory=list)
    raw_observations: List[str] = Field(default_factory=list)
    room_names: List[str] = Field(default_factory=list)
    thermal_readings: List[ThermalReading] = Field(default_factory=list)
    images: List[ExtractedImage] = Field(default_factory=list)
    device_metadata: Optional[DeviceMetadata] = Field(default=None)
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)
