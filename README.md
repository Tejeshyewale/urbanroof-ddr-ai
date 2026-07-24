# UrbanRoof DDR AI System 


A production-quality, automated AI pipeline that processes Inspection and Thermal PDFs to generate a professional, client-ready Detailed Diagnostic Report (DDR).

---

## 🎯 Project Overview
This project strictly fulfills the requirements of the UrbanRoof Applied AI Builder assignment. It is designed as an **Applied AI workflow**, heavily prioritizing evidence-grounded reasoning, strict data validation (via Pydantic), and zero LLM hallucinations over basic API wrappers.

---

## 🏗️ Architecture & Pipeline

### Pipeline Flow
1. **Extraction**: PyMuPDF & pdfplumber pull text and images, preserving spatial layout and captions.
2. **Parsing**: Regex and heuristic algorithms parse tables and checklists into rigid Pydantic models.
3. **Merging**: A Token-Sort/WRatio Fuzzy Logic engine spatially merges inspection anomalies with corresponding thermal anomalies.
4. **Conflict Detection**: Flags missing images, missing dates, or severity mismatches.
5. **AI Reasoning Layer**: 
    - *Deterministic Severity Engine* pre-calculates severity without LLM intervention.
    - *Evidence Context Builder* creates token-optimized JSON payloads.
    - *Prompt Cache* (SHA-256) avoids redundant API calls.
    - *Single Unified JSON Call* per area generates Observation, Root Cause, and Recommendations simultaneously.
6. **Report Generation**: Outputs a fully formatted DOCX (10 sections) with intelligently resized, embedded images and auto-generated tables. Falls back to PDF generation via LibreOffice/ReportLab.

---

## 🚀 Quick Start

### 1. Install Dependencies
```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY or ANTHROPIC_API_KEY
```

### 3. Run the Pipeline
Place your `Sample Report.pdf` and `Thermal Images.pdf` in `data/input/`.
```bash
python main.py \
    --inspection "data/input/Sample Report.pdf" \
    --thermal "data/input/Thermal Images.pdf" \
    --docx \
    --pdf \
    --quality-report
```
*Outputs will be saved in `data/output/reports/`.*

---

## 📁 Folder Structure
```text
urbanroof-ddr-ai/
├── app/
│   ├── extractors/      # Spatial PDF parsing & Image extraction
│   ├── processors/      # Fuzzy observation merging & Conflict detection
│   ├── llm/             # Evidence-Grounded AI Reasoning Engine
│   ├── generators/      # DOCX & PDF Document Writers + Validators
│   ├── models/          # Strict Pydantic schemas (DDR, Inspection, Thermal)
│   ├── validators/      # Assignment compliance validators
│   └── utils/           # Image compression, Metadata, Logging
├── config/              # Environment settings (.env)
├── data/                # Input PDFs and Output Reports
├── tests/               # Pytest suite
├── Submission/          # Final output package
├── main.py              # CLI entrypoint
└── requirements.txt
```

---

## ✨ Key Features
- **Zero Hallucination Guarantee**: The LLM is forced via prompt architecture and strictly filtered JSON contexts to *only* use provided evidence. It never invents damages or temperatures.
- **Unified JSON Prompts**: Reduces latency by generating all area data in one API call.
- **Smart Image Embedding**: Images are inserted directly under their related observations (never dumped at the end), dynamically resized to max 6 inches, and captioned. "Image Not Available" placeholders appear gracefully when data is missing.
- **Deterministic Fallbacks**: If the LLM goes down, the system degrades gracefully to rule-based generation templates.

---

## ⚠️ Limitations
- **PDF Layout Dependence**: Highly complex nested tables or flattened PDF layers (where text is rasterized into an image) require OCR preprocessing, which is not currently implemented.
- **PDF Export Fidelity**: Perfect DOCX to PDF conversion requires a local installation of LibreOffice (`soffice`). The ReportLab fallback is functional but visually simpler.

---

## 🔮 Future Improvements
1. **Vision-Language Models (VLM)**: Integrate GPT-4V or Claude 3.5 Sonnet Vision to directly analyze the thermal anomalies inside extracted images, cross-referencing visual data with the parsed text.
2. **LangChain/LlamaIndex Integration**: For massive 500+ page reports, implementing a vector-store retrieval mechanism would optimize the merging process beyond basic fuzzy logic.

---

## 📋 Assignment Mapping
| Requirement | Addressed By |
|-------------|--------------|
| Parse Inspection & Thermal PDFs | `app/extractors/text_extractor.py`, `inspection_parser.py`, `thermal_parser.py` |
| Merge & Remove Duplicates | `app/processors/observation_merger.py` (Fuzzy logic) & SHA-256 hashing |
| Client-friendly language | `app/llm/prompts.py` (Unified JSON Prompt) |
| Missing info as "Not Available" | Handled natively across all Pydantic models & UI generators |
| Images under correct observations | `app/generators/docx_writer.py` (Inline embedding logic) |
| 7 DDR Sections | `app/generators/docx_writer.py` (Strict 10-section generation) |
| No Hallucinations | `app/llm/evidence_context.py` + `severity_engine.py` |
| Generalizable | Regex heuristics look for patterns, not hardcoded sample text. |
Star the repo !!!
