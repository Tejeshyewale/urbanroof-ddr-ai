"""
Tests for JSONSaver utility.
"""

import json
from pathlib import Path

import pytest

from app.utils.json_saver import JSONSaver
from app.models.document import InspectionReport, ThermalReport, ThermalReading


class TestJSONSaverInit:
    """Tests for JSONSaver initialization."""

    def test_creates_output_dir(self, tmp_path):
        """JSONSaver should create output directory if it doesn't exist."""
        target = tmp_path / "debug_output"
        assert not target.exists()
        saver = JSONSaver(output_dir=str(target))
        assert target.is_dir()


class TestJSONSaverSaveRaw:
    """Tests for _save_raw method."""

    def test_saves_dict(self, tmp_path):
        """Should save a dict as valid JSON."""
        saver = JSONSaver(output_dir=str(tmp_path))
        data = {"key": "value", "number": 42, "list": [1, 2, 3]}
        path = saver._save_raw(data, "test_dict.json")

        assert Path(path).exists()
        with open(path, "r") as f:
            loaded = json.load(f)
        assert loaded == data

    def test_saves_list(self, tmp_path):
        """Should save a list as valid JSON."""
        saver = JSONSaver(output_dir=str(tmp_path))
        data = [{"a": 1}, {"b": 2}]
        path = saver._save_raw(data, "test_list.json")

        with open(path, "r") as f:
            loaded = json.load(f)
        assert loaded == data

    def test_saves_with_unicode(self, tmp_path):
        """Should handle unicode characters correctly."""
        saver = JSONSaver(output_dir=str(tmp_path))
        data = {"message": "हिन्दी में टेक्स्ट"}  # Hindi text
        path = saver._save_raw(data, "unicode_test.json")

        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        assert loaded["message"] == data["message"]

    def test_returns_absolute_path(self, tmp_path):
        """Should return an absolute path string."""
        saver = JSONSaver(output_dir=str(tmp_path))
        path = saver._save_raw({}, "empty.json")
        assert Path(path).is_absolute()
        assert Path(path).exists()


class TestJSONSaverSaveModels:
    """Tests for model-specific save methods."""

    def test_save_inspection(self, tmp_path):
        """save_inspection should create inspection.json."""
        saver = JSONSaver(output_dir=str(tmp_path))
        report = InspectionReport(
            source_filename="test_inspection.pdf",
            property_id="PROP001",
            inspection_date="01/06/2024",
            room_names=["Hall", "Kitchen"],
        )
        path = saver.save_inspection(report)
        assert Path(path).exists()

        with open(path, "r") as f:
            data = json.load(f)
        assert data["source_filename"] == "test_inspection.pdf"
        assert data["property_id"] == "PROP001"
        assert "Hall" in data["room_names"]

    def test_save_thermal(self, tmp_path):
        """save_thermal should create thermal.json."""
        saver = JSONSaver(output_dir=str(tmp_path))
        report = ThermalReport(
            source_filename="test_thermal.pdf",
            inspection_date="01/06/2024",
            thermal_readings=[
                ThermalReading(location="Hall", temperature_celsius=45.6, hotspot=True)
            ],
        )
        path = saver.save_thermal(report)
        assert Path(path).exists()

        with open(path, "r") as f:
            data = json.load(f)
        assert data["source_filename"] == "test_thermal.pdf"
        assert len(data["thermal_readings"]) == 1
        assert data["thermal_readings"][0]["hotspot"] is True

    def test_save_merged_list(self, tmp_path):
        """save_merged should save a list of merged observations."""
        from app.models.observation import MergedObservation
        from app.utils.id_generator import generate_id

        saver = JSONSaver(output_dir=str(tmp_path))
        merged = [
            MergedObservation(
                merged_id=generate_id("merged"),
                room_name="Hall",
                combined_description="Hall has dampness",
                has_inspection_data=True,
                has_thermal_data=True,
            )
        ]
        path = saver.save_merged(merged)
        assert Path(path).exists()

        with open(path, "r") as f:
            data = json.load(f)
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["room_name"] == "Hall"

    def test_save_images_empty_list(self, tmp_path):
        """save_images with empty list should create valid JSON file."""
        saver = JSONSaver(output_dir=str(tmp_path))
        path = saver.save_images([])
        assert Path(path).exists()
        with open(path, "r") as f:
            data = json.load(f)
        assert data == []

    def test_save_pipeline_summary(self, tmp_path):
        """save_pipeline_summary should create valid summary JSON."""
        saver = JSONSaver(output_dir=str(tmp_path))
        import time

        start = time.perf_counter()
        path = saver.save_pipeline_summary(
            inspection_pdf="inspection.pdf",
            thermal_pdf="thermal.pdf",
            start_time=start,
            end_time=start + 5.0,
            success=True,
            output_path="/output/DDR.docx",
        )
        assert Path(path).exists()
        with open(path, "r") as f:
            data = json.load(f)
        assert data["success"] is True
        assert data["inputs"]["inspection_pdf"] == "inspection.pdf"
        assert data["duration_seconds"] == pytest.approx(5.0, abs=0.1)
