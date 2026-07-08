"""
Evidence Context Builder for DDR AI System.

Collects only relevant evidence for a specific area and builds
a structured JSON representation to pass to the LLM.

This enforces the "Never send complete PDFs" and "Token optimization" rules.
"""

import json
from typing import Dict, Any, List
from pydantic import BaseModel

from app.models.observation import MergedObservation
from app.models.conflict import ConflictReport
from app.llm.severity_engine import SeverityResult
from app.utils.logger import get_logger


class EvidenceContextBuilder:
    """
    Builds structured, minimal evidence context for the LLM.
    """

    def __init__(self) -> None:
        self._logger = get_logger(self.__class__.__name__)

    def build_area_context(
        self,
        merged_obs: MergedObservation,
        severity_result: SeverityResult,
        conflict_report: ConflictReport,
    ) -> str:
        """
        Builds the JSON evidence context for a single area.
        
        Args:
            merged_obs: The merged observation for this area.
            severity_result: The deterministic severity calculated beforehand.
            conflict_report: Full conflict report to extract area-specific conflicts.
            
        Returns:
            str: JSON string containing the context.
        """
        
        # Extract page numbers associated with this area's images
        page_numbers = list(set([img.page_number for img in merged_obs.images if img.page_number]))
        
        # Extract image filenames
        image_names = [img.filename for img in merged_obs.images if img.filename]
        
        # Find conflicts specifically related to this room name
        area_conflicts = []
        for conflict in conflict_report.conflicts:
            if merged_obs.room_name.lower() in conflict.description.lower() or \
               (conflict.inspection_value and merged_obs.room_name.lower() in str(conflict.inspection_value).lower()) or \
               (conflict.thermal_value and merged_obs.room_name.lower() in str(conflict.thermal_value).lower()):
                area_conflicts.append(conflict.description)

        context_dict = {
            "area": merged_obs.room_name,
            "inspection_findings": merged_obs.inspection_evidence,
            "thermal_findings": merged_obs.thermal_evidence,
            "images": image_names,
            "page_numbers": page_numbers,
            "deterministic_severity": {
                "level": severity_result.level,
                "score": severity_result.score,
                "reasoning": severity_result.reasoning
            },
            "conflicts": area_conflicts
        }
        
        # If there are thermal findings, we extract any temperature strings to explicitly list them
        # (Though thermal_findings should already contain them, the prompt asks for "temperatures": [...])
        temps = []
        import re
        for finding in merged_obs.thermal_evidence:
            matches = re.findall(r"-?\d{1,3}(?:\.\d{1,2})?\s*°?[CF]", finding)
            temps.extend(matches)
        
        context_dict["temperatures"] = list(set(temps))

        return json.dumps(context_dict, indent=2)
