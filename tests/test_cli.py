"""
Tests for CLI (main.py) argument parsing and invocation.
"""

import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


class TestCLIArguments:
    """Tests for CLI argument validation."""

    def _run_main(self, *args, **kwargs):
        """Helper to import and call main() directly."""
        import main as main_module
        return main_module

    def test_main_module_importable(self):
        """main.py should be importable without errors."""
        import importlib
        import sys

        if "main" in sys.modules:
            del sys.modules["main"]

        try:
            import main
            assert hasattr(main, "main")
            assert hasattr(main, "parse_args")
            assert hasattr(main, "validate_inputs")
        except ImportError as e:
            pytest.fail(f"Cannot import main.py: {e}")

    def test_validate_inputs_missing_inspection(self, tmp_path):
        """validate_inputs should fail when inspection PDF is missing."""
        import main as m

        inspection = tmp_path / "nonexistent.pdf"
        thermal = tmp_path / "thermal.pdf"
        thermal.write_bytes(b"%PDF-1.4")  # Create a dummy file

        result = m.validate_inputs(inspection, thermal)
        assert result is False

    def test_validate_inputs_missing_thermal(self, tmp_path):
        """validate_inputs should fail when thermal PDF is missing."""
        import main as m

        inspection = tmp_path / "inspection.pdf"
        inspection.write_bytes(b"%PDF-1.4")
        thermal = tmp_path / "nonexistent.pdf"

        result = m.validate_inputs(inspection, thermal)
        assert result is False

    def test_validate_inputs_wrong_extension(self, tmp_path):
        """validate_inputs should fail for non-.pdf files."""
        import main as m

        inspection = tmp_path / "report.docx"
        inspection.write_bytes(b"not a pdf")
        thermal = tmp_path / "thermal.docx"
        thermal.write_bytes(b"not a pdf")

        result = m.validate_inputs(inspection, thermal)
        assert result is False

    def test_validate_inputs_empty_file(self, tmp_path):
        """validate_inputs should fail for empty PDF files."""
        import main as m

        inspection = tmp_path / "empty.pdf"
        inspection.write_bytes(b"")
        thermal = tmp_path / "thermal.pdf"
        thermal.write_bytes(b"%PDF-1.4")

        result = m.validate_inputs(inspection, thermal)
        assert result is False

    def test_validate_inputs_both_valid(self, tmp_path):
        """validate_inputs should pass when both files are valid PDFs."""
        import main as m

        inspection = tmp_path / "inspection.pdf"
        inspection.write_bytes(b"%PDF-1.4 some content")
        thermal = tmp_path / "thermal.pdf"
        thermal.write_bytes(b"%PDF-1.4 some content")

        result = m.validate_inputs(inspection, thermal)
        assert result is True


class TestPrintResultSummary:
    """Tests for result summary printing."""

    def test_print_success_result(self, capsys):
        """Should print success summary without error."""
        import main as m

        mock_result = MagicMock()
        mock_result.success = True
        mock_result.output_path = "/tmp/report.docx"
        mock_result.duration_seconds = 5.5
        mock_result.intermediate_json_paths = {}
        mock_result.ddr_report.report_id = "DDR_001"
        mock_result.ddr_report.conflict_report.data_quality_score = 85.0
        mock_result.ddr_report.conflict_report.total_conflicts = 2
        mock_result.ddr_report.section_2_area_observations = ["a", "b"]

        m.print_result_summary(mock_result)
        captured = capsys.readouterr()
        assert "SUCCESSFUL" in captured.out
        assert "DDR_001" in captured.out
        assert "5.50s" in captured.out or "5.5" in captured.out

    def test_print_failed_result(self, capsys):
        """Should print failure summary without error."""
        import main as m

        mock_result = MagicMock()
        mock_result.success = False
        mock_result.error_message = "Test error occurred"
        mock_result.duration_seconds = 2.0

        m.print_result_summary(mock_result)
        captured = capsys.readouterr()
        assert "FAILED" in captured.out
        assert "Test error occurred" in captured.out

    def test_print_with_json_paths(self, capsys):
        """Should print JSON paths when save_json=True."""
        import main as m

        mock_result = MagicMock()
        mock_result.success = True
        mock_result.output_path = "/tmp/report.docx"
        mock_result.duration_seconds = 3.0
        mock_result.intermediate_json_paths = {
            "inspection": "/tmp/debug/inspection.json",
            "thermal": "/tmp/debug/thermal.json",
        }
        mock_result.ddr_report.report_id = "DDR_002"
        mock_result.ddr_report.conflict_report.data_quality_score = 90.0
        mock_result.ddr_report.conflict_report.total_conflicts = 0
        mock_result.ddr_report.section_2_area_observations = []

        m.print_result_summary(mock_result, show_json_paths=True)
        captured = capsys.readouterr()
        assert "inspection.json" in captured.out
        assert "thermal.json" in captured.out
