"""
Unit tests for Pydantic models.
"""

import pytest
from datetime import datetime

from app.models.image import ExtractedImage
from app.models.document import InspectionReport, ThermalReport, ThermalReading
from app.models.observation import Observation, MergedObservation
from app.models.conflict import ConflictItem, ConflictReport
from app.models.ddr import (
    DDRReport,
    PropertyIssueSummary,
    AreaObservation,
    SeverityAssessment,
    SeverityLevel,
)
from app.utils.id_generator import generate_id, generate_report_id


class TestExtractedImage:
    """Tests for ExtractedImage model."""

    def test_creates_with_required_fields(self):
        img = ExtractedImage(
            image_id="img_001",
            filename="test.png",
            filepath="/tmp/test.png",
            source_pdf="report.pdf",
            page_number=1,
        )
        assert img.image_id == "img_001"
        assert img.is_available is True

    def test_defaults_to_available(self):
        img = ExtractedImage(
            image_id="img_001",
            filename="test.png",
            filepath="/tmp/test.png",
            source_pdf="report.pdf",
            page_number=1,
        )
        assert img.is_available is True


class TestInspectionReport:
    """Tests for InspectionReport model."""

    def test_creates_minimal_report(self):
        report = InspectionReport(source_filename="test.pdf")
        assert report.source_filename == "test.pdf"
        assert report.room_names == []
        assert report.images == []

    def test_with_full_data(self):
        report = InspectionReport(
            source_filename="inspection.pdf",
            property_id="PROP001",
            property_address="123 Test Street",
            inspection_date="01/06/2024",
            inspector_name="John Inspector",
            room_names=["Hall", "Kitchen"],
        )
        assert report.property_id == "PROP001"
        assert len(report.room_names) == 2


class TestThermalReport:
    """Tests for ThermalReport model."""

    def test_creates_minimal_report(self):
        report = ThermalReport(source_filename="thermal.pdf")
        assert report.source_filename == "thermal.pdf"
        assert report.thermal_readings == []

    def test_with_thermal_readings(self):
        readings = [
            ThermalReading(
                location="Hall",
                temperature_celsius=45.6,
                hotspot=True,
            )
        ]
        report = ThermalReport(
            source_filename="thermal.pdf",
            thermal_readings=readings,
        )
        assert len(report.thermal_readings) == 1
        assert report.thermal_readings[0].hotspot is True


class TestDDRModels:
    """Tests for DDR report models."""

    def test_severity_level_enum(self):
        assert SeverityLevel.LOW.value == "Low"
        assert SeverityLevel.CRITICAL.value == "Critical"

    def test_severity_assessment_default(self):
        sa = SeverityAssessment()
        assert sa.level == SeverityLevel.MEDIUM

    def test_property_issue_summary_defaults(self):
        pis = PropertyIssueSummary()
        assert pis.property_address == "Not Available"
        assert pis.total_issues == 0

    def test_ddr_report_creation(self):
        report = DDRReport(
            report_id=generate_report_id(),
            generated_at=datetime.now().isoformat(),
        )
        assert report.report_id
        assert isinstance(report.section_2_area_observations, list)


class TestConflictModels:
    """Tests for conflict detection models."""

    def test_conflict_item_creation(self):
        conflict = ConflictItem(
            conflict_id=generate_id("conf"),
            conflict_type="date_mismatch",
            description="Dates differ between reports",
        )
        assert conflict.conflict_type == "date_mismatch"
        assert conflict.severity == "Medium"  # default

    def test_conflict_report_quality_score_default(self):
        report = ConflictReport()
        assert report.data_quality_score == 100.0
        assert report.total_conflicts == 0
