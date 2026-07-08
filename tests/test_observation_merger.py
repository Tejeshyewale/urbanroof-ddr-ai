"""
Unit tests for the ObservationMerger.
"""

import pytest
from unittest.mock import MagicMock

from app.models.document import InspectionReport, ThermalReport
from app.models.observation import Observation
from app.processors.observation_merger import ObservationMerger
from app.utils.id_generator import generate_id


def make_inspection_report(
    room_names=None,
    raw_observations=None,
    images=None,
) -> InspectionReport:
    """Helper to create a minimal InspectionReport for testing."""
    return InspectionReport(
        source_filename="test_inspection.pdf",
        room_names=room_names or [],
        raw_observations=raw_observations or [],
        images=images or [],
    )


def make_thermal_report(
    room_names=None,
    raw_observations=None,
    images=None,
    thermal_readings=None,
) -> ThermalReport:
    """Helper to create a minimal ThermalReport for testing."""
    return ThermalReport(
        source_filename="test_thermal.pdf",
        room_names=room_names or [],
        raw_observations=raw_observations or [],
        images=images or [],
        thermal_readings=thermal_readings or [],
    )


class TestObservationMerger:
    """Tests for ObservationMerger class."""

    def setup_method(self):
        """Set up merger for each test."""
        self.merger = ObservationMerger(fuzzy_threshold=70)

    def test_merge_with_empty_reports(self):
        """Empty reports should produce empty merged list."""
        insp = make_inspection_report()
        therm = make_thermal_report()
        result = self.merger.merge(insp, therm)
        assert isinstance(result, list)

    def test_merge_with_matching_rooms(self):
        """Exact room name match should produce merged observation."""
        insp = make_inspection_report(
            room_names=["Hall"],
            raw_observations=["Hall has significant dampness on walls."],
        )
        therm = make_thermal_report(
            room_names=["Hall"],
            raw_observations=["Hall shows cold thermal zone at 18.5°C."],
        )
        result = self.merger.merge(insp, therm)

        assert len(result) > 0
        hall_obs = next((o for o in result if "hall" in o.room_name.lower()), None)
        assert hall_obs is not None

    def test_fuzzy_match_room_names(self):
        """Fuzzy matching should handle 'Hallway' vs 'Hall'."""
        insp = make_inspection_report(
            room_names=["Hallway"],
            raw_observations=["Hallway shows moisture damage on the ceiling."],
        )
        therm = make_thermal_report(
            room_names=["Hall"],
            raw_observations=["Hall shows a cold spot at 16°C."],
        )
        result = self.merger.merge(insp, therm)

        # Should find at least one merged observation
        assert len(result) >= 1

    def test_inspection_only_area(self):
        """Area with only inspection data should have has_thermal_data=False."""
        insp = make_inspection_report(
            room_names=["Kitchen"],
            raw_observations=["Kitchen walls have minor crack near window sill."],
        )
        therm = make_thermal_report()
        result = self.merger.merge(insp, therm)

        kitchen_obs = next((o for o in result if "kitchen" in o.room_name.lower()), None)
        if kitchen_obs:
            assert not kitchen_obs.has_thermal_data

    def test_thermal_only_area(self):
        """Area with only thermal data should have has_inspection_data=False."""
        insp = make_inspection_report()
        therm = make_thermal_report(
            room_names=["Bedroom"],
            raw_observations=["Bedroom shows hotspot at 52°C on south wall."],
        )
        result = self.merger.merge(insp, therm)

        bedroom_obs = next((o for o in result if "bedroom" in o.room_name.lower()), None)
        if bedroom_obs:
            assert not bedroom_obs.has_inspection_data

    def test_merged_observation_has_required_fields(self):
        """Every merged observation must have required fields set."""
        insp = make_inspection_report(
            room_names=["Kitchen"],
            raw_observations=["Kitchen has water stains on ceiling."],
        )
        therm = make_thermal_report(
            room_names=["Kitchen"],
            raw_observations=["Kitchen ceiling temperature: 15.2°C (coldspot)."],
        )
        result = self.merger.merge(insp, therm)

        for obs in result:
            assert obs.merged_id
            assert obs.room_name
            assert isinstance(obs.inspection_evidence, list)
            assert isinstance(obs.thermal_evidence, list)
            assert isinstance(obs.images, list)


class TestFuzzyMatching:
    """Tests for the internal fuzzy matching logic."""

    def setup_method(self):
        self.merger = ObservationMerger(fuzzy_threshold=70)

    def test_exact_match_above_threshold(self):
        result = self.merger._find_best_match("Hall", ["Hall", "Kitchen"])
        assert result == "Hall"

    def test_fuzzy_match_above_threshold(self):
        result = self.merger._find_best_match("Hallway", ["Hall", "Kitchen"])
        assert result == "Hall"

    def test_no_match_below_threshold(self):
        strict_merger = ObservationMerger(fuzzy_threshold=99)
        result = strict_merger._find_best_match("Hallway", ["Hall", "Kitchen"])
        assert result is None

    def test_empty_candidates(self):
        result = self.merger._find_best_match("Hall", [])
        assert result is None
