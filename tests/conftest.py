"""
Pytest conftest.py — shared fixtures for DDR AI System tests.
"""

import sys
from pathlib import Path

import pytest

# Add project root to Python path so imports work from tests/
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


@pytest.fixture
def sample_inspection_pdf(tmp_path):
    """
    Create a minimal sample PDF for inspection report testing.
    Returns path to the temporary PDF file.
    """
    try:
        import fitz  # PyMuPDF

        pdf_path = tmp_path / "sample_inspection.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (50, 100),
            (
                "Inspection Report\n"
                "Property Address: 123 Test Street, Mumbai\n"
                "Inspection Date: 01/06/2024\n"
                "Inspector: John Doe\n"
                "Property ID: PROP001\n\n"
                "Hall\n"
                "1. Significant dampness observed on the north wall.\n"
                "   Water stains visible near skirting board.\n\n"
                "Kitchen\n"
                "2. Minor crack observed near window sill.\n"
                "   No structural concern at this time.\n"
            ),
        )
        doc.save(str(pdf_path))
        doc.close()
        return str(pdf_path)
    except ImportError:
        pytest.skip("PyMuPDF not installed — skipping PDF fixture tests")


@pytest.fixture
def sample_thermal_pdf(tmp_path):
    """
    Create a minimal sample PDF for thermal report testing.
    Returns path to the temporary PDF file.
    """
    try:
        import fitz  # PyMuPDF

        pdf_path = tmp_path / "sample_thermal.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (50, 100),
            (
                "Thermal Inspection Report\n"
                "Property Address: 123 Test Street, Mumbai\n"
                "Survey Date: 01/06/2024\n"
                "Thermographer: Jane Smith\n"
                "Property ID: PROP001\n"
                "Camera: FLIR T530\n\n"
                "Hall\n"
                "Cold spot detected at 15.2°C on north wall.\n"
                "Emissivity: 0.95\n\n"
                "Kitchen\n"
                "Normal thermal signature. No anomaly detected.\n"
                "Temperature range: 24.0°C - 27.5°C\n"
            ),
        )
        doc.save(str(pdf_path))
        doc.close()
        return str(pdf_path)
    except ImportError:
        pytest.skip("PyMuPDF not installed — skipping PDF fixture tests")
