"""
Unit tests for ConflictDetector.
"""

import pytest
from app.models.document import InspectionReport, ThermalReport
from app.models.observation import MergedObservation
from app.processors.conflict_detector import ConflictDetector


def make_inspection(**kwargs) -> InspectionReport:
    return InspectionReport(source_filename="insp.pdf", **kwargs)


def make_thermal(**kwargs) -> ThermalReport:
    return ThermalReport(source_filename="therm.pdf", **kwargs)


class TestConflictDetector:
    """Tests for the ConflictDetector class."""

    def setup_method(self):
        self.detector = ConflictDetector()

    def test_no_conflicts_with_matching_reports(self):
        """Matching reports should produce few or no conflicts."""
        insp = make_inspection(
            inspection_date="01/06/2024",
            property_id="PROP001",
            room_names=["Hall", "Kitchen"],
        )
        therm = make_thermal(
            inspection_date="01/06/2024",
            property_id="PROP001",
            room_names=["Hall", "Kitchen"],
        )
        result = self.detector.detect(insp, therm, [])
        # Should have no critical conflicts
        critical = [c for c in result.conflicts if c.severity == "Critical"]
        assert len(critical) == 0

    def test_detects_date_mismatch(self):
        """Different inspection dates should trigger a date conflict."""
        insp = make_inspection(inspection_date="01/06/2024")
        therm = make_thermal(inspection_date="15/07/2024")
        result = self.detector.detect(insp, therm, [])

        date_conflicts = [c for c in result.conflicts if c.conflict_type == "date_mismatch"]
        assert len(date_conflicts) == 1
        assert date_conflicts[0].severity == "High"

    def test_detects_property_id_mismatch(self):
        """Different property IDs should trigger a critical conflict."""
        insp = make_inspection(property_id="PROP001")
        therm = make_thermal(property_id="PROP999")
        result = self.detector.detect(insp, therm, [])

        id_conflicts = [c for c in result.conflicts if c.conflict_type == "property_id"]
        assert len(id_conflicts) == 1
        assert id_conflicts[0].severity == "Critical"

    def test_data_quality_score_decreases_with_conflicts(self):
        """More conflicts should lower the quality score."""
        insp = make_inspection(
            inspection_date="01/06/2024",
            property_id="PROP001",
        )
        therm = make_thermal(
            inspection_date="15/07/2024",  # mismatch
            property_id="PROP999",         # mismatch
        )
        result = self.detector.detect(insp, therm, [])
        assert result.data_quality_score < 100.0

    def test_quality_score_range(self):
        """Quality score should always be 0-100."""
        insp = make_inspection()
        therm = make_thermal()
        result = self.detector.detect(insp, therm, [])
        assert 0.0 <= result.data_quality_score <= 100.0

    def test_conflict_report_has_summary(self):
        """Conflict report should always have a non-empty summary."""
        insp = make_inspection()
        therm = make_thermal()
        result = self.detector.detect(insp, therm, [])
        assert result.summary
        assert len(result.summary) > 0

    def test_missing_dates_flagged(self):
        """Missing dates in reports should be flagged."""
        insp = make_inspection()  # No inspection_date
        therm = make_thermal(inspection_date="01/06/2024")
        result = self.detector.detect(insp, therm, [])

        missing_date_conflicts = [
            c for c in result.conflicts
            if c.field_name == "inspection_date"
        ]
        assert len(missing_date_conflicts) > 0
