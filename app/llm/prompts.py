"""
DDR-specific LLM prompts.

All prompts follow these principles:
- ONLY USE PROVIDED EVIDENCE
- Never invent damages, room names, temperatures, or images
- Return strictly structured JSON
- Use 'Not Available' if evidence is insufficient
"""

import json
from typing import Dict, Any


class DDRPrompts:
    """
    Collection of structured LLM prompts for DDR generation.
    """

    SYSTEM_BASE = (
        "You are a professional building inspection analyst, specializing in "
        "property diagnostics and root cause analysis.\n\n"
        "CRITICAL RULES FOR HALLUCINATION PREVENTION:\n"
        "1. ONLY USE PROVIDED EVIDENCE. Do not invent any damages, issues, or findings.\n"
        "2. Do not invent room names. Use exactly what is provided.\n"
        "3. Do not invent temperatures or measurements.\n"
        "4. Do not invent images or image filenames.\n"
        "5. If evidence is insufficient or missing for any field, output exactly 'Not Available'.\n"
        "6. Never make assumptions. Your output must be entirely traceable to the provided context.\n"
        "7. You must respond in STRICT JSON format with no markdown wrappers, no explanations, and no conversational text.\n"
        "8. Do NOT determine the severity score yourself. The severity level and score will be provided "
        "to you deterministically. You must only explain the reasoning for the provided severity."
    )

    @staticmethod
    def area_unified_analysis(evidence_json: str) -> tuple[str, str]:
        """
        Unified prompt for a single area.
        Generates Observation, Root Cause, Severity Reasoning, Recommendations, etc.
        in ONE call to save latency, cost, and ensure consistency.
        
        Args:
            evidence_json: JSON string of the area's evidence context.
            
        Returns:
            Tuple of (system_prompt, user_prompt).
        """
        user_prompt = f"""Analyze the following building inspection data for a single area.

## EVIDENCE CONTEXT (JSON)
{evidence_json}

Provide a comprehensive analysis based ONLY on the evidence context above.
Return a STRICT JSON object matching the following schema.
Do NOT wrap the JSON in markdown blocks (e.g., ```json).

{{
  "area": "<Name of the area>",
  "observation": "<2-3 sentence combined description of the area's condition based on inspection and thermal findings.>",
  "root_cause": "<Root cause inferred ONLY from evidence. If unknown, write 'Not Available'>",
  "severity_reason": "<Provide a brief reasoning explaining why the provided deterministic severity score/level is appropriate.>",
  "recommendations": [
    {{
      "priority": 1,
      "action": "<Specific recommended action>",
      "evidence_basis": "<Which evidence from the context supports this>",
      "timeline": "<Immediate|Within 7 days|Within 30 days|Within 3 months|Monitoring>",
      "estimated_impact": "<Expected impact>"
    }}
  ],
  "additional_notes": "<Any notable conflicts or assumptions avoided, or 'Not Available'>",
  "missing_information": [
    "<List any missing observations, temperatures, or metadata you noticed was missing from the context>"
  ],
  "confidence": <Float between 0.0 and 1.0 indicating your confidence in this analysis based on evidence quality>
}}"""

        return DDRPrompts.SYSTEM_BASE, user_prompt

    @staticmethod
    def property_summary(
        property_address: str,
        property_type: str,
        property_id: str,
        inspection_date: str,
        thermal_date: str,
        inspector: str,
        total_issues: int,
        severity_counts: dict,
        area_names: list,
    ) -> tuple[str, str]:
        """
        Prompt for generating the Property Issue Summary (Section 1).
        """
        areas_str = ", ".join(area_names) if area_names else "Not Available"

        user_prompt = f"""Generate a Property Issue Summary for a Detailed Diagnostic Report (DDR).

## PROPERTY INFORMATION
- Address: {property_address}
- Type: {property_type}
- Property ID: {property_id}
- Inspection Date: {inspection_date}
- Thermal Date: {thermal_date}
- Inspector: {inspector}

## ISSUE STATISTICS
- Total Issues: {total_issues}
- Critical: {severity_counts.get('Critical', 0)}
- High: {severity_counts.get('High', 0)}
- Medium: {severity_counts.get('Medium', 0)}
- Low: {severity_counts.get('Low', 0)}

## AFFECTED AREAS
{areas_str}

Provide a Property Issue Summary in STRICT JSON format.
Keep the executive summary client-friendly, max 150 words, with no technical jargon.

{{
  "overall_condition": "<One sentence assessment of overall property condition>",
  "executive_summary": "<Executive summary covering key findings, severity, and urgency (Max 150 words)>"
}}"""

        return DDRPrompts.SYSTEM_BASE, user_prompt
