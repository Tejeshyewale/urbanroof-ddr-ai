"""
DDR Content Generator — uses LLM to generate the full DDR content.

Orchestrates:
1. Deterministic Severity calculation
2. Evidence Context Building
3. Cached ONE JSON CALL per area
4. Pydantic validation and retry logic
5. Assembly of the final DDRReport
"""

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.llm.base_llm import BaseLLMClient
from app.llm.prompts import DDRPrompts
from app.llm.severity_engine import DeterministicSeverityEngine
from app.llm.evidence_context import EvidenceContextBuilder
from app.llm.prompt_cache import PromptCache
from app.llm.validator import LLMValidator

from app.models.conflict import ConflictReport, MissingDataItem
from app.models.ddr import (
    AreaObservation,
    DDRReport,
    MissingInformationItem,
    PropertyIssueSummary,
    RecommendedAction,
    SeverityAssessment,
    SeverityLevel,
    RootCause,
    AdditionalNote,
)
from app.models.document import InspectionReport, ThermalReport
from app.models.observation import MergedObservation
from app.utils.id_generator import generate_id, generate_report_id
from app.utils.logger import get_logger


class DDRContentGenerator:
    """
    Generates DDR content using an Evidence-Grounded AI Reasoning Engine.
    
    Enforces traceability, avoids hallucinations by passing strictly
    formatted context, and utilizes deterministic fallback mechanisms.
    """

    def __init__(self, llm_client: BaseLLMClient) -> None:
        """Initialize the generator with dependencies."""
        self._llm = llm_client
        self._logger = get_logger(self.__class__.__name__)
        
        self._severity_engine = DeterministicSeverityEngine()
        self._context_builder = EvidenceContextBuilder()
        self._prompt_cache = PromptCache()
        self._validator = LLMValidator()

    def generate(
        self,
        inspection_report: InspectionReport,
        thermal_report: ThermalReport,
        merged_observations: List[MergedObservation],
        conflict_report: ConflictReport,
    ) -> DDRReport:
        """
        Generate the complete DDR report.
        """
        self._logger.info(
            "Generating DDR for %d areas using %s",
            len(merged_observations),
            self._llm.model_name,
        )

        # Step 1: Generate area observations via unified JSON LLM call
        area_observations = []
        severity_counts: Dict[str, int] = {
            "Low": 0, "Medium": 0, "High": 0, "Critical": 0
        }

        for i, merged_obs in enumerate(merged_observations, 1):
            self._logger.info(
                "Processing area %d/%d: %s",
                i, len(merged_observations), merged_obs.room_name
            )
            area_obs = self._process_single_area(merged_obs, conflict_report)
            area_observations.append(area_obs)
            severity_counts[area_obs.severity.level.value] = (
                severity_counts.get(area_obs.severity.level.value, 0) + 1
            )

        total_issues = sum(severity_counts.values())

        # Step 2: Generate Property Issue Summary
        property_summary = self._generate_property_summary(
            inspection_report=inspection_report,
            thermal_report=thermal_report,
            total_issues=total_issues,
            severity_counts=severity_counts,
            area_names=[a.area_name for a in area_observations],
        )

        # Step 3: Generate Additional Notes
        # We can extract global additional notes or missing info from the area observations
        additional_notes = []
        for area in area_observations:
            # We can extract the "additional_notes" field from the JSON output if it's stored 
            # anywhere, but the assignment says "Additional Notes: Include conflicts detected...". 
            # We'll just build a default note with conflicts.
            pass
            
        additional_notes = self._generate_additional_notes(
            inspection_report, thermal_report, conflict_report
        )

        # Step 4: Build Missing Information section
        missing_info = self._build_missing_information(conflict_report)

        # Step 5: Global recommendations (top priority across all areas)
        global_recommendations = self._extract_global_recommendations(area_observations)

        # Step 6: Assemble complete DDR
        report = DDRReport(
            report_id=generate_report_id(),
            generated_at=datetime.now(timezone.utc).isoformat(),
            section_1_property_summary=property_summary,
            section_2_area_observations=area_observations,
            section_5_global_recommendations=global_recommendations,
            section_6_additional_notes=additional_notes,
            section_7_missing_information=missing_info,
            conflict_report=conflict_report,
            data_sources={
                "inspection_report": inspection_report.source_filename,
                "thermal_report": thermal_report.source_filename,
            },
        )

        self._logger.info("DDR generation complete: report_id=%s", report.report_id)
        return report

    def _process_single_area(
        self, merged_obs: MergedObservation, conflict_report: ConflictReport
    ) -> AreaObservation:
        """Process a single area combining deterministic logic and LLM."""
        
        # 1. Deterministic Severity
        severity_res = self._severity_engine.calculate(merged_obs)
        
        # 2. Build minimal evidence context
        evidence_json = self._context_builder.build_area_context(
            merged_obs, severity_res, conflict_report
        )
        
        # 3. Check Cache
        cached_data = self._prompt_cache.get(evidence_json)
        
        llm_data = None
        if cached_data:
            llm_data = cached_data
        else:
            # 4. LLM Call with Retry
            llm_data = self._call_llm_with_retry(evidence_json)
            if llm_data:
                self._prompt_cache.set(evidence_json, llm_data)

        # 5. Fallback if still failed
        if not llm_data:
            self._logger.warning("LLM failed for %s. Using deterministic fallback.", merged_obs.room_name)
            llm_data = self._build_fallback_data(merged_obs, severity_res)
            
        return self._map_to_area_observation(llm_data, merged_obs, severity_res)

    def _call_llm_with_retry(self, evidence_json: str, max_retries: int = 1) -> Optional[Dict[str, Any]]:
        """Call LLM with exactly one retry on validation failure."""
        system_prompt, user_prompt = DDRPrompts.area_unified_analysis(evidence_json)
        
        for attempt in range(max_retries + 1):
            try:
                response = self._llm.complete(system_prompt, user_prompt, json_mode=True)
                parsed = self._validator.parse_and_validate(response)
                
                # Basic sanity check on the returned dict
                if parsed and isinstance(parsed, dict) and "observation" in parsed:
                    return parsed
                    
                self._logger.warning("Attempt %d: Validation failed on structure. Retrying.", attempt + 1)
                
            except Exception as e:
                self._logger.warning("Attempt %d: LLM call exception: %s", attempt + 1, e)
                
        return None

    def _map_to_area_observation(
        self, data: Dict[str, Any], merged_obs: MergedObservation, severity_res: Any
    ) -> AreaObservation:
        """Map the dictionary to the AreaObservation Pydantic model with traceability."""
        
        # Severity
        try:
            level = SeverityLevel(severity_res.level)
        except ValueError:
            level = SeverityLevel.MEDIUM
            
        severity_assessment = SeverityAssessment(
            level=level,
            score=severity_res.score,
            reasoning=data.get("severity_reason", severity_res.reasoning),
            risk_factors=[]
        )
        
        # Root Cause
        root_cause = RootCause(
            root_cause=data.get("root_cause", "Not Available"),
            confidence=float(data.get("confidence", 0.8)),
            supporting_evidence=[]
        )
        
        # Recommendations
        recommended_actions = []
        raw_actions = data.get("recommendations", [])
        for raw_action in raw_actions:
            recommended_actions.append(RecommendedAction(
                action_id=generate_id("rec"),
                priority=raw_action.get("priority", 1),
                action=raw_action.get("action", "Not Available"),
                evidence_basis=raw_action.get("evidence_basis", "Not Available"),
                timeline=raw_action.get("timeline", "Not Available"),
                estimated_impact=raw_action.get("estimated_impact", "Not Available")
            ))
            
        # Traceability metadata
        page_numbers = list(set([img.page_number for img in merged_obs.images if img.page_number]))
        image_names = [img.filename for img in merged_obs.images if img.filename]

        return AreaObservation(
            area_id=generate_id("area"),
            area_name=merged_obs.room_name,
            inspection_findings=merged_obs.inspection_evidence,
            thermal_findings=merged_obs.thermal_evidence,
            combined_description=data.get("observation", merged_obs.combined_description or "Not Available"),
            images=merged_obs.images,
            severity=severity_assessment,
            root_cause_analysis=root_cause,
            recommended_actions=recommended_actions,
            has_inspection_data=merged_obs.has_inspection_data,
            has_thermal_data=merged_obs.has_thermal_data,
            evidence_pages=page_numbers,
            evidence_images=image_names,
            confidence=float(data.get("confidence", 0.85))
        )

    def _build_fallback_data(self, merged_obs: MergedObservation, severity_res: Any) -> Dict[str, Any]:
        """Deterministic fallback for DDR fields."""
        # 1. Clean observation text
        raw_text = merged_obs.combined_description or "Observation extracted from reports."
        cleaned_obs = self._clean_raw_observation(raw_text, merged_obs.room_name)
        
        # 2. Root cause inference
        root_cause = self._infer_root_cause(cleaned_obs, merged_obs.room_name)
        
        # 3. Recommendations inference
        recommendations = self._infer_recommendations(cleaned_obs, merged_obs.room_name)
        
        # Calculate dynamic confidence
        has_thermal = merged_obs.has_thermal_data
        evidence_count = len(merged_obs.inspection_evidence) + len(merged_obs.thermal_evidence)
        base_confidence = 0.65
        if has_thermal:
            base_confidence += 0.15
        if evidence_count > 2:
            base_confidence += 0.10
        confidence = min(0.99, max(0.40, base_confidence))

        return {
            "area": merged_obs.room_name,
            "observation": cleaned_obs,
            "root_cause": root_cause,
            "severity_reason": f"Severity based on {severity_res.reasoning}",
            "recommendations": recommendations,
            "additional_notes": "Generated deterministically without LLM.",
            "missing_information": [],
            "confidence": confidence
        }

    def _clean_raw_observation(self, text: str, area: str) -> str:
        """Convert OCR dump to a coherent sentence."""
        neg_match = re.search(r"Negative Findings:\s*(.*?)(?=\nPositive Findings|\nMapped Images|\Z)", text, re.IGNORECASE | re.DOTALL)
        pos_match = re.search(r"Positive Findings:\s*(.*?)(?=\nMapped Images|\Z)", text, re.IGNORECASE | re.DOTALL)
        
        if neg_match or pos_match:
            neg_text = neg_match.group(1).strip() if neg_match else ""
            pos_text = pos_match.group(1).strip() if pos_match else ""
            
            sentences = []
            if neg_text and neg_text.lower() != "none":
                sentences.append(f"During the inspection of the {area}, {neg_text.lower()} was observed.")
            if pos_text and pos_text.lower() != "none":
                sentences.append(f"On the positive side, {pos_text.lower()} was noted.")
                
            if not sentences:
                return f"No significant issues were noted in the {area}."
            return " ".join(sentences)
            
        # Fallback for generic text
        words = text.replace('\n', ' ').split()
        if len(words) < 5:
            return f"Issues were detected in the {area} requiring attention."
        summary = " ".join(words[:40]) + ("..." if len(words) > 40 else "")
        return f"During inspection of the {area}, the following was observed: {summary.capitalize()}."

    def _infer_root_cause(self, text: str, area: str) -> str:
        """Deterministically infer root cause based on area and keywords."""
        text_lower = text.lower()
        area_lower = area.lower()
        
        is_damp = any(w in text_lower for w in ["damp", "wet", "water", "leak", "moisture", "seepage"])
        is_crack = any(w in text_lower for w in ["crack", "spalling", "structural"])
        is_paint = any(w in text_lower for w in ["paint", "peel", "flaking", "hollow", "tile"])
        
        if is_damp:
            if any(w in text_lower for w in ["skirting", "floor"]) or any(w in area_lower for w in ["bathroom", "kitchen"]):
                return "Possible moisture ingress through capillary action from adjacent wet areas or compromised floor-wall joints."
            elif any(w in text_lower for w in ["ceiling", "roof", "top"]):
                return "Possible plumbing leak from the floor above or compromised slab waterproofing."
            else:
                return "Possible moisture ingress through tile joints, external wall cracks, or waterproofing failure."
                
        if is_crack:
            if "wall" in text_lower:
                return "Possible weathering, structural settlement, or thermal expansion/contraction in the masonry."
            return "Possible structural settlement or material fatigue over time."
            
        if is_paint:
            if "tile" in text_lower or "hollow" in text_lower:
                return "Possible debonding due to poor adhesive application or trapped moisture expanding beneath the surface."
            return "Possible prolonged moisture exposure or poor surface preparation during initial application."
            
        if "hotspot" in text_lower or "thermal anomaly" in text_lower:
            return "Possible electrical overloading, missing insulation, or concentrated thermal bridging."
            
        return f"Requires further targeted investigation to determine the exact cause in the {area}."

    def _infer_recommendations(self, text: str, area: str) -> List[Dict]:
        """Generate specific recommendations based on keywords."""
        text_lower = text.lower()
        actions = []
        if any(w in text_lower for w in ["damp", "leak", "moisture"]):
            actions.append({"priority": 1, "action": "Perform water leakage tracing and apply waterproofing.", "evidence_basis": "Dampness/Leak detected", "timeline": "Immediate", "estimated_impact": "Stop moisture ingress"})
        if "crack" in text_lower:
            actions.append({"priority": 2, "action": "Seal structural cracks with appropriate polymer modifiers.", "evidence_basis": "Cracks detected", "timeline": "30 Days", "estimated_impact": "Prevent structural damage"})
        if any(w in text_lower for w in ["paint", "peeling"]):
            actions.append({"priority": 3, "action": "Scrape off damaged paint, apply primer and repaint.", "evidence_basis": "Paint deterioration", "timeline": "90 Days", "estimated_impact": "Restore aesthetics and protection"})
        
        if not actions:
            actions.append({
                "priority": 2,
                "action": f"Conduct a detailed professional assessment for the {area}.",
                "evidence_basis": "Observation findings",
                "timeline": "30 Days",
                "estimated_impact": "Prevent further deterioration"
            })
        return actions

    def _clean_field(self, value: Optional[str]) -> str:
        """Discard dangling labels that don't have actual values."""
        if not value:
            return "Not Available"
        # If it's just a label (ends with colon) or too short
        if value.strip().endswith(":") or value.strip() == "":
            return "Not Available"
        return value.strip()

    def _generate_property_summary(
        self,
        inspection_report: InspectionReport,
        thermal_report: ThermalReport,
        total_issues: int,
        severity_counts: Dict[str, int],
        area_names: List[str],
    ) -> PropertyIssueSummary:
        """Generate property issue summary via LLM."""
        llm_summary = {}
        try:
            system, user = DDRPrompts.property_summary(
                property_address=(inspection_report.property_address or thermal_report.property_address or "Not Available"),
                property_type=inspection_report.property_type or "Not Available",
                property_id=(inspection_report.property_id or thermal_report.property_id or "Not Available"),
                inspection_date=inspection_report.inspection_date or "Not Available",
                thermal_date=thermal_report.inspection_date or "Not Available",
                inspector=inspection_report.inspector_name or "Not Available",
                total_issues=total_issues,
                severity_counts=severity_counts,
                area_names=area_names,
            )
            response = self._llm.complete(system, user, json_mode=True)
            parsed = self._validator.parse_and_validate(response)
            if parsed:
                llm_summary = parsed
        except Exception as exc:
            self._logger.warning("LLM property summary failed: %s — using defaults", exc)

        exec_summary = llm_summary.get("executive_summary", "Not Available")
        
        address = self._clean_field(inspection_report.property_address or thermal_report.property_address)
        prop_type = self._clean_field(inspection_report.property_type)
        prop_id = self._clean_field(inspection_report.property_id or thermal_report.property_id)
        insp_date = self._clean_field(inspection_report.inspection_date)
        therm_date = self._clean_field(thermal_report.inspection_date)
        inspector = self._clean_field(inspection_report.inspector_name)
        
        if exec_summary == "Not Available":
            critical = severity_counts.get("Critical", 0)
            high = severity_counts.get("High", 0)
            condition = "Poor" if (critical + high) > 2 else "Fair" if total_issues > 0 else "Good"
            areas_str = ", ".join(area_names[:3]) + (" and others" if len(area_names) > 3 else "")
            
            address_text = address if address != "Not Available" else "the inspected location"
            exec_summary = (
                f"The property at {address_text} is generally in {condition} condition. "
                f"A total of {total_issues} issues were identified across {len(area_names)} areas, notably {areas_str}. "
                f"There are {critical} critical and {high} high-severity issues requiring immediate attention. "
                f"Thermal imaging and visual inspections corroborate findings of moisture or structural anomalies. "
                "Immediate remediation of high-priority issues is recommended to prevent further structural degradation."
            )

        return PropertyIssueSummary(
            property_address=address,
            property_type=prop_type,
            property_id=prop_id,
            inspection_date=insp_date,
            thermal_date=therm_date,
            inspector=inspector,
            total_issues=total_issues,
            critical_issues=severity_counts.get("Critical", 0),
            high_issues=severity_counts.get("High", 0),
            medium_issues=severity_counts.get("Medium", 0),
            low_issues=severity_counts.get("Low", 0),
            overall_condition=llm_summary.get("overall_condition", condition),
            executive_summary=exec_summary,
        )

    def _generate_additional_notes(
        self,
        inspection_report: InspectionReport,
        thermal_report: ThermalReport,
        conflict_report: ConflictReport,
    ) -> List[AdditionalNote]:
        """Generate deterministic additional notes with conflict details."""
        notes = []
        notes.append(AdditionalNote(
            note_id=generate_id("note"),
            category="Data Quality Summary",
            content=conflict_report.summary or "Conflict analysis completed."
        ))
        
        for conflict in conflict_report.conflicts:
            if conflict.severity in ["Critical", "High"] or "date" in conflict.conflict_type:
                notes.append(AdditionalNote(
                    note_id=generate_id("note"),
                    category="Conflict Detected: " + conflict.conflict_type.replace('_', ' ').title(),
                    content=conflict.description + (f" ({conflict.resolution_hint})" if conflict.resolution_hint else "")
                ))
                
        return notes

    def _build_missing_information(self, conflict_report: ConflictReport) -> List[MissingInformationItem]:
        """Convert missing data items and conflicts into Section 7 format deterministically."""
        items = []
        for missing in conflict_report.missing_data:
            items.append(
                MissingInformationItem(
                    item_id=generate_id("miss_info"),
                    field=missing.field,
                    source=missing.source,
                    impact=missing.impact or "Not Available",
                )
            )
            
        for conflict in conflict_report.conflicts:
            items.append(
                MissingInformationItem(
                    item_id=generate_id("conflict"),
                    field="Conflict: " + conflict.conflict_type.replace('_', ' ').title(),
                    source=f"Inspection vs Thermal ({conflict.severity})",
                    impact=conflict.description + (f" ({conflict.resolution_hint})" if conflict.resolution_hint else "")
                )
            )
        
        # Ensure 'Not Available' logic if none
        if not items:
            items.append(MissingInformationItem(
                item_id=generate_id("miss_info"),
                field="None",
                source="All",
                impact="Not Available"
            ))
            
        return items

    def _extract_global_recommendations(self, area_observations: List[AreaObservation]) -> List[RecommendedAction]:
        """Extract highest-priority recommendations across all areas and deduplicate."""
        action_map = {}
        for area in area_observations:
            for action in area.recommended_actions:
                key = (action.action, action.priority, action.timeline)
                if key not in action_map:
                    annotated = action.model_copy(
                        update={"evidence_basis": f"Applies to: {area.area_name}"}
                    )
                    action_map[key] = (area.severity.level.value, annotated, [area.area_name])
                else:
                    sev, annotated, areas = action_map[key]
                    if area.area_name not in areas:
                        areas.append(area.area_name)
                    annotated = annotated.model_copy(
                        update={"evidence_basis": f"Applies to: {', '.join(areas)}"}
                    )
                    action_map[key] = (sev, annotated, areas)

        all_actions = list(action_map.values())
        severity_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
        all_actions.sort(key=lambda x: (severity_order.get(x[0], 4), x[1].priority))
        return [action for _, action, _ in all_actions[:10]]
