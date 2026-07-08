# UrbanRoof DDR AI System — Video Walkthrough Script

## 1. Introduction (0:00 - 0:30)
- "Hi, I'm presenting the UrbanRoof Detailed Diagnostic Report (DDR) AI System."
- "This system is a production-grade Applied AI pipeline that automatically ingests Inspection and Thermal PDFs, processes the data, and generates a client-ready DDR report."
- "The focus of this implementation is reliability, accuracy, and absolute elimination of LLM hallucinations."

## 2. Architecture Overview (0:30 - 1:00)
- *Show Architecture Diagram (Screenshots/Architecture.png)*
- "The architecture follows a strict pipeline: Extraction → Parsing → Merging → Conflict Detection → AI Reasoning → Document Generation."
- "We use Pydantic for rigid data validation at every step. Nothing moves to the next layer unless it strictly conforms to the schema."

## 3. PDF Extraction Layer (1:00 - 1:30)
- *Show code: `app/extractors/text_extractor.py` and `image_extractor.py`*
- "We don't just dump text. The extractors preserve spatial layouts to understand context."
- "For images, we extract them at high DPI, capture their specific page locations, and use Y-coordinates to accurately map captions like 'Defect in Hallway' to the correct image."
- "Duplicate lines and images are filtered using SHA-256 hashing."

## 4. Merging and Conflict Detection (1:30 - 2:00)
- *Show code: `app/processors/observation_merger.py`*
- "A major challenge was mapping Inspection areas to Thermal areas since names don't always match perfectly (e.g., 'Master Bed' vs 'Bedroom 1')."
- "I implemented a weighted Fuzzy Logic engine (Token Sort + WRatio) to logically merge these observations."
- "The `ConflictDetector` cross-references dates, property IDs, and flags missing images or mismatched severities, generating a Data Quality Score."

## 5. Evidence-Grounded AI Reasoning (2:00 - 3:00)
- *Show code: `app/llm/severity_engine.py` and `evidence_context.py`*
- "To prevent hallucinations, the LLM is heavily restricted."
- "First, the LLM **does not** decide severity. A `DeterministicSeverityEngine` computes severity based on structural keywords and temperature deltas (e.g., >5°C difference is automatically Critical)."
- "Second, the `EvidenceContextBuilder` constructs a strict JSON payload. The LLM only sees the data for the specific area it is analyzing, optimizing tokens."
- "Finally, we use a single Unified JSON Prompt per area to generate Observation, Root Cause, and Recommendations simultaneously, drastically reducing latency."

## 6. Document Generation (3:00 - 3:45)
- *Show generated `DDR_Report.docx` and `DDR_Report.pdf`*
- "The `DocxWriter` generates exactly the 10 sections requested."
- "Images are perfectly embedded directly under their respective observations, automatically scaled to a 6-inch max width using Pillow, with aspect ratios preserved."
- "Missing data is handled gracefully with 'Not Available' text, and missing images display an 'Image Not Available' placeholder."
- "We also generate a fallback PDF using LibreOffice or ReportLab."

## 7. Generalization & Validation (3:45 - 4:15)
- "The system uses generic Regex patterns and layout heuristics, meaning it works on *any* similarly structured inspection report, not just the provided sample."
- "Before writing the file, a `ReportValidator` verifies that all 7 mandatory sections exist and severity levels are valid."
- "A `report_metadata.json` is generated with an overall quality score."

## 8. Limitations & Future Improvements (4:15 - 5:00)
- "Current limitations: Complex multi-page tables might require advanced OCR if PDF layers are flattened. The PDF generation depends on local LibreOffice installations for perfect fidelity."
- "Future improvements: Adding Vision-Language Models (VLMs) like GPT-4V to directly analyze the thermal anomalies in images, rather than just relying on the extracted text."
- "Thank you for watching."
