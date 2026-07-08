"""
Unit tests for the LLM Reasoning Engine (Part 3).
"""

import json
from unittest.mock import MagicMock

import pytest

from app.llm.severity_engine import DeterministicSeverityEngine
from app.llm.evidence_context import EvidenceContextBuilder
from app.llm.prompt_cache import PromptCache
from app.llm.validator import LLMValidator
from app.llm.prompts import DDRPrompts
from app.models.observation import MergedObservation, Observation
from app.models.conflict import ConflictReport, ConflictItem
from app.models.ddr import SeverityLevel


class TestDeterministicSeverityEngine:
    """Tests for severity calculation before LLM calls."""

    def setup_method(self):
        self.engine = DeterministicSeverityEngine()

    def test_critical_keywords(self):
        """Should return CRITICAL if structural keywords exist."""
        obs = MergedObservation(
            merged_id="1",
            room_name="Hall",
            has_inspection_data=True,
            has_thermal_data=False,
            inspection_observation=Observation(
                observation_id="2",
                source="inspection",
                room_name="Hall",
                description="Severe structural crack in the wall.",
                images=[],
                page_number=1,
            )
        )
        result = self.engine.calculate(obs)
        assert result.level == SeverityLevel.CRITICAL
        assert result.score >= 50

    def test_thermal_delta_heuristic(self):
        """Should return HIGH or CRITICAL based on temperature delta."""
        obs = MergedObservation(
            merged_id="1",
            room_name="Kitchen",
            has_inspection_data=False,
            has_thermal_data=True,
            thermal_observation=Observation(
                observation_id="3",
                source="thermal",
                room_name="Kitchen",
                description="Temperatures found: 22.5°C and 30.1°C.",
                images=[],
                page_number=2,
            )
        )
        result = self.engine.calculate(obs)
        # Delta is > 5.0, so should be CRITICAL
        assert result.level == SeverityLevel.CRITICAL
        assert "Critical thermal delta" in result.reasoning


class TestEvidenceContextBuilder:
    """Tests for building structured JSON evidence payload."""

    def test_build_area_context(self):
        """Should construct correct JSON structure for LLM."""
        builder = EvidenceContextBuilder()
        
        obs = MergedObservation(
            merged_id="1",
            room_name="Bedroom",
            has_inspection_data=True,
            has_thermal_data=True,
            inspection_evidence=["Minor paint peeling"],
            thermal_evidence=["Cold spot at 18.5°C"]
        )
        
        from app.llm.severity_engine import SeverityResult
        severity = SeverityResult(level="Low", score=10, reasoning="Minor aesthetic")
        
        conflict_report = ConflictReport(conflicts=[
            ConflictItem(
                conflict_id="c1",
                conflict_type="room_name",
                description="Bedroom called Master Bed in thermal",
                severity="Low"
            )
        ])
        
        context_json = builder.build_area_context(obs, severity, conflict_report)
        data = json.loads(context_json)
        
        assert data["area"] == "Bedroom"
        assert "Minor paint peeling" in data["inspection_findings"]
        assert "Cold spot at 18.5°C" in data["thermal_findings"]
        assert data["deterministic_severity"]["level"] == "Low"
        assert len(data["conflicts"]) == 1


class TestPromptCache:
    """Tests for SHA256 prompt caching."""

    def test_cache_hit_and_miss(self, tmp_path):
        """Should save and retrieve JSON responses correctly."""
        cache = PromptCache(cache_dir=str(tmp_path))
        
        evidence = '{"area": "Test"}'
        response = {"observation": "Everything is fine."}
        
        # Miss
        assert cache.get(evidence) is None
        
        # Set
        cache.set(evidence, response)
        
        # Hit
        cached = cache.get(evidence)
        assert cached is not None
        assert cached["observation"] == "Everything is fine."


class TestLLMValidator:
    """Tests for validating LLM JSON output."""

    def setup_method(self):
        self.validator = LLMValidator()

    def test_valid_json(self):
        """Should parse valid JSON directly."""
        text = '{"area": "Hall", "confidence": 0.9}'
        result = self.validator.parse_and_validate(text)
        assert result["area"] == "Hall"

    def test_markdown_stripping(self):
        """Should strip markdown blocks and parse."""
        text = "```json\n{\"area\": \"Roof\"}\n```"
        result = self.validator.parse_and_validate(text)
        assert result["area"] == "Roof"

    def test_regex_fallback(self):
        """Should find JSON inside surrounding conversational text."""
        text = 'Here is the analysis:\n{"area": "Wall"}\nHope this helps!'
        result = self.validator.parse_and_validate(text)
        assert result["area"] == "Wall"


class TestDDRPrompts:
    """Tests for prompt text generation."""

    def test_hallucination_prevention_in_system(self):
        """SYSTEM base must explicitly forbid hallucination."""
        assert "ONLY USE PROVIDED EVIDENCE" in DDRPrompts.SYSTEM_BASE
        assert "Do not invent" in DDRPrompts.SYSTEM_BASE

    def test_area_unified_analysis(self):
        """Unified analysis prompt should contain schema instructions."""
        evidence = '{"test": 123}'
        system, user = DDRPrompts.area_unified_analysis(evidence)
        
        assert "STRICT JSON" in user
        assert '"severity_reason"' in user
        assert '"root_cause"' in user
        assert evidence in user
