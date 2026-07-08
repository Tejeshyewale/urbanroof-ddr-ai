"""
Unit tests for Docx Writer.
"""
from app.generators.docx_writer import DocxWriter

def test_docx_writer_init():
    writer = DocxWriter(company_name="Test Company")
    assert writer._company_name == "Test Company"
    assert writer._img_formatter is not None
