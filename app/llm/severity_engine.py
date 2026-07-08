"""
Deterministic Severity Engine for DDR AI System.

Calculates the severity of an area observation BEFORE calling the LLM.
This ensures the LLM never invents severity, it only explains it.
"""

from typing import List, Optional
from dataclasses import dataclass

from app.models.ddr import SeverityLevel
from app.models.observation import MergedObservation
from app.utils.logger import get_logger

@dataclass
class SeverityResult:
    """Result of deterministic severity calculation."""
    level: str
    score: int
    reasoning: str


class DeterministicSeverityEngine:
    """
    Calculates severity based on structured and unstructured evidence.
    """

    def __init__(self) -> None:
        self._logger = get_logger(self.__class__.__name__)
        
        # Keywords that indicate severe issues
        self._critical_keywords = {"structural", "crack", "collapse", "severe leak", "fire hazard", "urgent"}
        self._high_keywords = {"leak", "dampness", "seepage", "hotspot", "mold", "mould", "water ingress", "significant"}
        self._medium_keywords = {"stain", "peeling", "minor leak", "condensation", "moderate"}
        self._low_keywords = {"paint", "scratch", "dust", "dirty", "minor", "slight", "aesthetic"}

    def calculate(self, merged_obs: MergedObservation) -> SeverityResult:
        """
        Calculate severity for a merged observation.
        
        Args:
            merged_obs: The merged area observation.
            
        Returns:
            SeverityResult containing level, score, and reasoning.
        """
        score = 0
        reasons: List[str] = []
        
        insp_text = merged_obs.inspection_observation.description.lower() if merged_obs.inspection_observation else ""
        therm_text = merged_obs.thermal_observation.description.lower() if merged_obs.thermal_observation else ""
        combined_text = insp_text + " " + therm_text
        
        # Check thermal data if available
        has_critical_thermal = False
        has_high_thermal = False
        
        if merged_obs.thermal_observation:
            # Check for large temperature deltas or explicit hotspot detection
            if "hotspot detected" in therm_text or "coldspot detected" in therm_text:
                has_high_thermal = True
                score += 30
                reasons.append("Thermal anomaly detected")
                
            # Heuristic for temperature differences if parsable (naive check)
            import re
            temps = re.findall(r"(\d+\.\d+)°C", therm_text)
            if len(temps) >= 2:
                try:
                    t_vals = [float(t) for t in temps]
                    max_delta = max(t_vals) - min(t_vals)
                    if max_delta > 5.0:
                        has_critical_thermal = True
                        score += 50
                        reasons.append(f"Critical thermal delta ({max_delta:.1f}°C)")
                    elif max_delta > 2.0:
                        has_high_thermal = True
                        score += 30
                        reasons.append(f"Significant thermal delta ({max_delta:.1f}°C)")
                except ValueError:
                    pass

        # Keyword matching
        if any(kw in combined_text for kw in self._critical_keywords) or has_critical_thermal:
            score += 50
            reasons.append("Contains critical structural/safety indicators")
            
        if any(kw in combined_text for kw in self._high_keywords) or has_high_thermal or "yes" in combined_text.split():
            score += 30
            reasons.append("Contains high-severity indicators (dampness, leaks, or Checklist 'Yes')")
            
        if any(kw in combined_text for kw in self._medium_keywords) or "moderate" in combined_text.split():
            score += 15
            reasons.append("Contains moderate severity indicators (Checklist 'Moderate')")
            
        if any(kw in combined_text for kw in self._low_keywords) or "n/a" in combined_text.split():
            score += 5
            reasons.append("Contains minor aesthetic indicators or 'N/A'")

        # Determine level based on total score
        score = min(100, max(0, score))
        
        if score >= 80:
            level = SeverityLevel.CRITICAL
        elif score >= 60:
            level = SeverityLevel.HIGH
        elif score >= 30:
            level = SeverityLevel.MEDIUM
        elif score > 0:
            level = SeverityLevel.LOW
        else:
            # Default fallback if no keywords matched but there's an observation
            level = SeverityLevel.LOW
            score = 10
            reasons.append("Default severity for uncategorized observation")

        reasoning = "; ".join(reasons) if reasons else "No specific severity indicators found"
        
        self._logger.debug("Calculated severity for '%s': %s (Score: %d)", merged_obs.room_name, level.value, score)
        return SeverityResult(level=level.value, score=score, reasoning=reasoning)
