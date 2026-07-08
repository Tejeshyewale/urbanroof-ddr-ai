"""
JSON Saver — saves intermediate pipeline outputs to disk.

Outputs saved:
- output/inspection.json    — parsed inspection report
- output/thermal.json       — parsed thermal report
- output/merged.json        — merged observations
- output/conflicts.json     — detected conflicts
- output/images.json        — all extracted images metadata

These help debugging and auditing the pipeline.
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.utils.logger import get_logger


class JSONSaver:
    """
    Saves pipeline intermediate outputs as JSON files.

    Uses Pydantic's model_dump() for serialization to ensure
    all nested models are converted correctly.

    Usage:
        saver = JSONSaver(output_dir="data/output")
        saver.save_inspection(inspection_report)
        saver.save_thermal(thermal_report)
        saver.save_merged(merged_observations)
        saver.save_conflicts(conflict_report)
        saver.save_images(all_images)
    """

    def __init__(self, output_dir: str) -> None:
        """
        Initialize JSONSaver.

        Args:
            output_dir: Directory where JSON files will be saved.
        """
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._logger = get_logger(self.__class__.__name__)

    def save_inspection(self, report: Any) -> str:
        """
        Save parsed InspectionReport as JSON.

        Args:
            report: InspectionReport Pydantic model.

        Returns:
            str: Path to saved file.
        """
        return self._save_model(report, "inspection.json")

    def save_thermal(self, report: Any) -> str:
        """
        Save parsed ThermalReport as JSON.

        Args:
            report: ThermalReport Pydantic model.

        Returns:
            str: Path to saved file.
        """
        return self._save_model(report, "thermal.json")

    def save_merged(self, merged_observations: list) -> str:
        """
        Save merged observations list as JSON.

        Args:
            merged_observations: List of MergedObservation objects.

        Returns:
            str: Path to saved file.
        """
        data = [
            obs.model_dump(mode="json") if hasattr(obs, "model_dump") else obs
            for obs in merged_observations
        ]
        return self._save_raw(data, "merged.json")

    def save_conflicts(self, conflict_report: Any) -> str:
        """
        Save ConflictReport as JSON.

        Args:
            conflict_report: ConflictReport Pydantic model.

        Returns:
            str: Path to saved file.
        """
        return self._save_model(conflict_report, "conflicts.json")

    def save_images(self, images: list) -> str:
        """
        Save all ExtractedImage metadata as JSON.

        Args:
            images: List of ExtractedImage objects.

        Returns:
            str: Path to saved file.
        """
        data = [
            img.model_dump(mode="json") if hasattr(img, "model_dump") else img
            for img in images
        ]
        return self._save_raw(data, "images.json")

    def save_ddr(self, ddr_report: Any) -> str:
        """
        Save full DDRReport as JSON.

        Args:
            ddr_report: DDRReport Pydantic model.

        Returns:
            str: Path to saved file.
        """
        return self._save_model(ddr_report, "ddr_report.json")

    def save_pipeline_summary(
        self,
        inspection_pdf: str,
        thermal_pdf: str,
        start_time: float,
        end_time: float,
        success: bool,
        output_path: str,
    ) -> str:
        """
        Save a pipeline run summary JSON.

        Args:
            inspection_pdf: Inspection PDF filename.
            thermal_pdf: Thermal PDF filename.
            start_time: Pipeline start timestamp (perf_counter).
            end_time: Pipeline end timestamp.
            success: Whether pipeline succeeded.
            output_path: Path to generated DDR.

        Returns:
            str: Path to saved summary.
        """
        summary = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "inputs": {
                "inspection_pdf": inspection_pdf,
                "thermal_pdf": thermal_pdf,
            },
            "output": output_path,
            "success": success,
            "duration_seconds": round(end_time - start_time, 3),
        }
        return self._save_raw(summary, "pipeline_summary.json")

    # ─── Internal helpers ─────────────────────────────────────────────────────

    def _save_model(self, model: Any, filename: str) -> str:
        """
        Serialize a Pydantic model and save as JSON.

        Args:
            model: Pydantic BaseModel instance.
            filename: Output filename.

        Returns:
            str: Absolute path to saved file.
        """
        try:
            data = model.model_dump(mode="json")
        except AttributeError:
            # Fallback for non-Pydantic objects
            data = str(model)

        return self._save_raw(data, filename)

    def _save_raw(self, data: Any, filename: str) -> str:
        """
        Save arbitrary JSON-serializable data to file.

        Args:
            data: JSON-serializable Python object.
            filename: Output filename.

        Returns:
            str: Absolute path to saved file.
        """
        filepath = self._output_dir / filename

        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False, default=str)

            self._logger.info("JSON saved: %s", filepath)
            return str(filepath.resolve())

        except Exception as exc:
            self._logger.error(
                "Failed to save JSON '%s': %s", filename, exc
            )
            raise
