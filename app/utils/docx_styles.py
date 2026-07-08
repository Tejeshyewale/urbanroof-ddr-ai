"""
DOCX Style Manager.

Creates reusable styles and consistent formatting across the DDR report.
Ensures headings, body text, and tables conform to the assignment requirements.
"""

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn

def initialize_styles(doc: Document) -> None:
    """
    Apply professional typography and spacing styles to the document.
    
    Args:
        doc: The docx Document instance to style.
    """
    
    # Base font family
    FONT_NAME = "Arial"
    
    # Modify default normal style
    normal_style = doc.styles['Normal']
    normal_font = normal_style.font
    normal_font.name = FONT_NAME
    normal_font.size = Pt(11)
    normal_style.paragraph_format.space_after = Pt(10)
    
    # Heading 1: 18 pt, Bold
    h1_style = doc.styles['Heading 1']
    h1_font = h1_style.font
    h1_font.name = FONT_NAME
    h1_font.size = Pt(18)
    h1_font.bold = True
    h1_font.color.rgb = RGBColor(0, 51, 102)  # Dark Blue
    h1_style.paragraph_format.space_before = Pt(24)
    h1_style.paragraph_format.space_after = Pt(12)
    h1_style.paragraph_format.keep_with_next = True
    
    # Heading 2: 15 pt, Bold
    h2_style = doc.styles['Heading 2']
    h2_font = h2_style.font
    h2_font.name = FONT_NAME
    h2_font.size = Pt(15)
    h2_font.bold = True
    h2_font.color.rgb = RGBColor(0, 0, 0)
    h2_style.paragraph_format.space_before = Pt(18)
    h2_style.paragraph_format.space_after = Pt(8)
    h2_style.paragraph_format.keep_with_next = True

    # Heading 3: 13 pt, Bold
    h3_style = doc.styles['Heading 3']
    h3_font = h3_style.font
    h3_font.name = FONT_NAME
    h3_font.size = Pt(13)
    h3_font.bold = True
    h3_font.color.rgb = RGBColor(64, 64, 64)
    h3_style.paragraph_format.space_before = Pt(12)
    h3_style.paragraph_format.space_after = Pt(6)
    h3_style.paragraph_format.keep_with_next = True

    # Caption: 9 pt, Italic, Centered
    caption_style = doc.styles.add_style('ImageCaption', WD_STYLE_TYPE.PARAGRAPH)
    caption_font = caption_style.font
    caption_font.name = FONT_NAME
    caption_font.size = Pt(9)
    caption_font.italic = True
    caption_font.color.rgb = RGBColor(100, 100, 100)
    caption_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_style.paragraph_format.space_after = Pt(12)
    
    # Cover Title
    cover_style = doc.styles.add_style('CoverTitle', WD_STYLE_TYPE.PARAGRAPH)
    cover_font = cover_style.font
    cover_font.name = FONT_NAME
    cover_font.size = Pt(28)
    cover_font.bold = True
    cover_font.color.rgb = RGBColor(0, 51, 102)
    cover_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover_style.paragraph_format.space_after = Pt(20)


def format_table(table) -> None:
    """Apply professional table formatting."""
    table.style = 'Table Grid'
    table.autofit = True
    
    # Bold headers and background shading
    for cell in table.rows[0].cells:
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.font.bold = True
                run.font.color.rgb = RGBColor(255, 255, 255)
        
        # Add shading (oxml hack for background color)
        tc = cell._tc
        tcPr = tc.get_or_add_tcPr()
        shd = tcPr.find(qn('w:shd'))
        if shd is None:
            shd = tcPr.makeelement(qn('w:shd'))
            tcPr.append(shd)
        shd.set(qn('w:fill'), '003366')  # Dark blue header
