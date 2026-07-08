"""
Unit tests for Report Validator.
"""
from app.generators.report_validator import ReportValidator
from app.models.ddr import DDRReport, PropertyIssueSummary, AreaObservation, SeverityAssessment, SeverityLevel, RootCause

def test_missing_sections():
    validator = ReportValidator()
    
    report = DDRReport(
        report_id="123",
        section_1_property_summary=PropertyIssueSummary(executive_summary=""), # Missing
        section_2_area_observations=[], # Missing
        section_5_global_recommendations=[],
        section_6_additional_notes=[],
        section_7_missing_information=[]
    )
    
    result = validator.validate(report)
    assert not result.passed
    assert any("Missing executive summary" in e for e in result.errors)
    assert any("No area observations" in w for w in result.warnings)

def test_valid_report():
    validator = ReportValidator()
    
    area = AreaObservation(
        area_id="a1",
        area_name="Hall",
        combined_description="Test",
        severity=SeverityAssessment(level=SeverityLevel.LOW, score=10),
        root_cause_analysis=RootCause(root_cause="Test", confidence=1.0)
    )
    
    report = DDRReport(
        report_id="123",
        section_1_property_summary=PropertyIssueSummary(executive_summary="Good"),
        section_2_area_observations=[area],
        section_5_global_recommendations=[],
        section_6_additional_notes=[],
        section_7_missing_information=[]
    )
    
    result = validator.validate(report)
    assert result.passed
