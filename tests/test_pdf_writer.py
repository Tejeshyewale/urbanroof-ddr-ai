"""
Unit tests for Pdf Writer.
"""
from app.generators.pdf_writer import PdfWriter

def test_pdf_writer_init():
    writer = PdfWriter()
    assert writer is not None
