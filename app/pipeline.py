"""
DDR Pipeline — production-grade orchestrator with JSON debug outputs,
timing, file logging, and --no-llm support.

Pipeline steps:
1. Parse Inspection Report PDF → InspectionReport
2. Parse Thermal Report PDF → ThermalReport
3. Merge observations → List[MergedObservation]
4. Detect conflicts → ConflictReport
5. (Optional) Save intermediate JSONs
6. Generate DDR content via LLM (or rule-based if --no-llm)
7. Write output .docx report
8. Save pipeline summary JSON
"""

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from config.settings import Settings
from app.extractors import InspectionReportParser, ThermalReportParser
from app.generators import DDRContentGenerator, DocxWriter, PdfWriter, ReportValidator
from app.llm import LLMFactory
from app.models.ddr import DDRReport
from app.models.document import InspectionReport, ThermalReport
from app.models.observation import MergedObservation
from app.processors import ConflictDetector, ObservationMerger
from app.utils.logger import get_logger, configure_root_logger
from app.utils.json_saver import JSONSaver
from app.utils.report_metadata import MetadataGenerator


@dataclass
class PipelineResult:
    """
    Result of a DDR pipeline run.

    Attributes:
        ddr_report: Generated DDR report model.
        output_path: Path to saved output document.
        inspection_report: Parsed inspection report.
        thermal_report: Parsed thermal report.
        merged_observations: Merged area observations.
        success: Whether pipeline succeeded.
        error_message: Error description on failure.
        duration_seconds: Total pipeline execution time.
        intermediate_json_paths: Paths to saved debug JSON files.
    """

    ddr_report: Optional[DDRReport]
    output_path: Optional[str]
    inspection_report: Optional[InspectionReport]
    thermal_report: Optional[ThermalReport]
    pdf_path: Optional[str] = None
    merged_observations: List[MergedObservation] = field(default_factory=list)
    success: bool = True
    error_message: Optional[str] = None
    duration_seconds: float = 0.0
    intermediate_json_paths: dict = field(default_factory=dict)
    metadata_path: Optional[str] = None


class NoLLMClient:
    """
    Drop-in LLM client replacement that uses rule-based logic only.

    Used when --no-llm flag is passed to avoid any API calls.
    """

    @property
    def model_name(self) -> str:
        return "rule-based (no LLM)"

    def complete(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        """Return empty string — content generator handles fallback."""
        return ""


class DDRPipeline:
    """
    Production DDR generation pipeline.

    Supports:
    - JSON debug output for each stage
    - File + console logging
    - --no-llm mode (rule-based fallback only)
    - Full timing and metrics
    - Graceful error handling per step
    """

    def __init__(
        self,
        settings: Settings,
        save_json: bool = False,
        no_llm: bool = False,
    ) -> None:
        """
        Initialize the pipeline.

        Args:
            settings: Application settings.
            save_json: If True, save intermediate JSONs to output/debug/.
            no_llm: If True, skip LLM calls and use rule-based fallback.
        """
        self._settings = settings
        self._save_json = save_json
        self._no_llm = no_llm

        configure_root_logger(
            level=settings.log_level,
            log_file=settings.log_file,
        )
        self._logger = get_logger(self.__class__.__name__)
        settings.ensure_directories()

        # Create debug JSON output dir
        debug_dir = Path(settings.output_dir) / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        self._json_saver = JSONSaver(output_dir=str(debug_dir))

        # Initialize sub-components
        self._inspection_parser = InspectionReportParser(
            images_output_dir=str(settings.images_output_dir),
            min_image_width=settings.image_min_width,
            min_image_height=settings.image_min_height,
            image_format=settings.image_format,
        )
        self._thermal_parser = ThermalReportParser(
            images_output_dir=str(settings.images_output_dir),
            min_image_width=settings.image_min_width,
            min_image_height=settings.image_min_height,
            image_format=settings.image_format,
        )
        self._merger = ObservationMerger(
            fuzzy_threshold=settings.fuzzy_match_threshold
        )
        self._conflict_detector = ConflictDetector()

        # LLM client (real or no-op)
        if no_llm:
            self._llm_client = NoLLMClient()
            self._logger.info("Pipeline: LLM disabled — using rule-based fallback")
        else:
            self._llm_client = LLMFactory.create(settings)

        self._content_generator = DDRContentGenerator(
            llm_client=self._llm_client
        )
        self._docx_writer = DocxWriter(
            company_name=settings.company_name
        )
        self._pdf_writer = PdfWriter()
        self._validator = ReportValidator()
        self._metadata_gen = MetadataGenerator(output_dir=settings.output_dir)

        self._logger.info(
            "DDRPipeline initialized | LLM=%s | JSON=%s | Format=%s",
            self._llm_client.model_name,
            save_json,
            settings.report_format,
        )

    def run(
        self,
        inspection_pdf: str,
        thermal_pdf: str,
        output_filename: Optional[str] = None,
        generate_pdf: bool = False,
        quality_report: bool = False,
        appendix_only: bool = False,
        no_images: bool = False,
    ) -> PipelineResult:
        """
        Execute the full DDR generation pipeline.

        Args:
            inspection_pdf: Path to inspection report PDF.
            thermal_pdf: Path to thermal report PDF.
            output_filename: Custom output filename (no extension).

        Returns:
            PipelineResult: Complete result with all outputs.
        """
        pipeline_start = time.perf_counter()
        json_paths: dict = {}

        self._logger.info("=" * 70)
        self._logger.info("DDR PIPELINE STARTED")
        self._logger.info("  Inspection: %s", inspection_pdf)
        self._logger.info("  Thermal:    %s", thermal_pdf)
        self._logger.info("=" * 70)

        try:
            # ── Step 1: Parse Inspection Report ────────────────────────────
            t = time.perf_counter()
            self._logger.info("[1/6] Parsing inspection report...")
            inspection_report = self._inspection_parser.extract(inspection_pdf)
            self._logger.info(
                "  - Inspection parsed in %.2fs — %d rooms, %d images, %d obs",
                time.perf_counter() - t,
                len(inspection_report.room_names),
                len(inspection_report.images),
                len(inspection_report.raw_observations),
            )
            if self._save_json:
                json_paths["inspection"] = self._json_saver.save_inspection(
                    inspection_report
                )

            # ── Step 2: Parse Thermal Report ────────────────────────────────
            t = time.perf_counter()
            self._logger.info("[2/6] Parsing thermal report...")
            thermal_report = self._thermal_parser.extract(thermal_pdf)
            self._logger.info(
                "  - Thermal parsed in %.2fs — %d rooms, %d images, %d readings",
                time.perf_counter() - t,
                len(thermal_report.room_names),
                len(thermal_report.images),
                len(thermal_report.thermal_readings),
            )
            if self._save_json:
                json_paths["thermal"] = self._json_saver.save_thermal(thermal_report)
                # Save all images metadata
                all_images = inspection_report.images + thermal_report.images
                json_paths["images"] = self._json_saver.save_images(all_images)

            # ── Step 3: Merge Observations ──────────────────────────────────
            t = time.perf_counter()
            self._logger.info("[3/6] Merging observations...")
            merged_observations = self._merger.merge(
                inspection_report=inspection_report,
                thermal_report=thermal_report,
            )
            self._logger.info(
                "  - Merged in %.2fs — %d combined observations",
                time.perf_counter() - t,
                len(merged_observations),
            )
            if self._save_json:
                json_paths["merged"] = self._json_saver.save_merged(
                    merged_observations
                )

            # ── Step 4: Detect Conflicts ────────────────────────────────────
            t = time.perf_counter()
            self._logger.info("[4/6] Detecting conflicts...")
            conflict_report = self._conflict_detector.detect(
                inspection_report=inspection_report,
                thermal_report=thermal_report,
                merged_observations=merged_observations,
            )
            self._logger.info(
                "  - Conflict detection in %.2fs — %d conflicts, quality=%.1f/100",
                time.perf_counter() - t,
                conflict_report.total_conflicts,
                conflict_report.data_quality_score,
            )
            if self._save_json:
                json_paths["conflicts"] = self._json_saver.save_conflicts(
                    conflict_report
                )

            # ── Step 5: Generate DDR Content ────────────────────────────────
            t = time.perf_counter()
            self._logger.info(
                "[5/6] Generating DDR content (LLM=%s)...",
                self._llm_client.model_name,
            )
            ddr_report = self._content_generator.generate(
                inspection_report=inspection_report,
                thermal_report=thermal_report,
                merged_observations=merged_observations,
                conflict_report=conflict_report,
            )
            self._logger.info(
                "  - DDR content generated in %.2fs — report_id=%s",
                time.perf_counter() - t,
                ddr_report.report_id,
            )
            if self._save_json:
                json_paths["ddr"] = self._json_saver.save_ddr(ddr_report)

            # ── Step 6: Validate DDR Content ─────────────────────────────────
            t = time.perf_counter()
            self._logger.info("[6/7] Validating report...")
            val_report = self._validator.validate(ddr_report)
            if not val_report.passed:
                self._logger.warning("Report validation failed! See logs.")

            # ── Step 7: Write Output Document(s) ─────────────────────────────
            t = time.perf_counter()
            self._logger.info("[7/7] Writing output document(s)...")
            
            output_path = self._write_output(
                ddr_report, 
                output_filename, 
                include_images=not no_images, 
                appendix_only=appendix_only
            )
            
            pdf_path = None
            if generate_pdf:
                self._logger.info("Generating PDF...")
                pdf_path = self._pdf_writer.write(output_path, report=ddr_report)
                
            self._logger.info(
                "  - Document(s) written in %.2fs",
                time.perf_counter() - t
            )

            # Pipeline summary
            total_time = time.perf_counter() - pipeline_start
            
            # Generate Metadata
            metadata_path = None
            if quality_report:
                images_missing = sum(1 for area in ddr_report.section_2_area_observations for img in area.images if not img.is_available)
                outputs = {"docx": output_path}
                if pdf_path: outputs["pdf"] = pdf_path
                
                metadata_path = self._metadata_gen.generate(
                    report=ddr_report,
                    execution_time=total_time,
                    llm_provider=self._settings.llm_provider,
                    llm_model=self._llm_client.model_name,
                    output_files=outputs,
                    images_missing=images_missing,
                    warnings=val_report.warnings
                )

            self._json_saver.save_pipeline_summary(
                inspection_pdf=inspection_pdf,
                thermal_pdf=thermal_pdf,
                start_time=pipeline_start,
                end_time=pipeline_start + total_time,
                success=True,
                output_path=output_path,
            )

            self._logger.info("=" * 70)
            self._logger.info("DDR PIPELINE COMPLETE in %.2fs", total_time)
            self._logger.info("Output: %s", output_path)
            if pdf_path: self._logger.info("PDF: %s", pdf_path)
            if metadata_path: self._logger.info("Metadata: %s", metadata_path)
            self._logger.info("=" * 70)

            return PipelineResult(
                ddr_report=ddr_report,
                output_path=output_path,
                pdf_path=pdf_path,
                inspection_report=inspection_report,
                thermal_report=thermal_report,
                merged_observations=merged_observations,
                success=True,
                duration_seconds=round(total_time, 3),
                intermediate_json_paths=json_paths,
                metadata_path=metadata_path,
            )

        except Exception as exc:
            total_time = time.perf_counter() - pipeline_start
            self._logger.error(
                "DDR Pipeline FAILED after %.2fs: %s",
                total_time,
                exc,
                exc_info=True,
            )
            self._json_saver.save_pipeline_summary(
                inspection_pdf=inspection_pdf,
                thermal_pdf=thermal_pdf,
                start_time=pipeline_start,
                end_time=pipeline_start + total_time,
                success=False,
                output_path="",
            )
            return PipelineResult(
                ddr_report=None,
                output_path=None,
                inspection_report=None,
                thermal_report=None,
                success=False,
                error_message=str(exc),
                duration_seconds=round(total_time, 3),
                intermediate_json_paths=json_paths,
            )

    def _write_output(
        self,
        ddr_report: DDRReport,
        output_filename: Optional[str],
        include_images: bool = True,
        appendix_only: bool = False
    ) -> str:
        """
        Write DDR report to the configured output format.

        Args:
            ddr_report: Generated DDR report model.
            output_filename: Optional custom filename without extension.
            include_images: Whether to embed images.
            appendix_only: If True, only generates the appendix section.

        Returns:
            str: Absolute path to written file.
        """
        from datetime import datetime

        if not output_filename:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_filename = f"DDR_{ts}"

        fmt = self._settings.report_format.lower()

        if fmt == "docx":
            output_path = (
                Path(self._settings.reports_output_dir)
                / f"{output_filename}.docx"
            )
            return self._docx_writer.write(
                report=ddr_report,
                output_path=str(output_path),
                include_images=include_images,
                appendix_only=appendix_only
            )
        else:
            raise ValueError(
                f"Unsupported report format: '{fmt}'. Supported: 'docx'"
            )
