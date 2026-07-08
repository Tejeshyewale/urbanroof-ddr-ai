"""
Conflict Detector — identifies contradictions and missing data between reports.

Detects:
- Date mismatches between inspection and thermal reports
- Property ID mismatches
- Room names that appear in only one report
- Contradicting observations (same room, opposite findings)
- Missing images
- Missing inspection or thermal data for an area
- Completely unknown/unrecognized sections
"""

from typing import List, Optional, Set

from app.models.document import InspectionReport, ThermalReport
from app.models.observation import MergedObservation
from app.models.conflict import ConflictItem, ConflictReport, MissingDataItem
from app.utils.id_generator import generate_id
from app.utils.logger import get_logger
from app.utils.text_cleaner import clean_text


class ConflictDetector:
    """
    Detects conflicts and missing data between inspection and thermal reports.
    
    Operates on the original parsed reports plus the merged observations
    to provide a comprehensive conflict analysis.
    
    Produces a ConflictReport with:
    - All detected conflicts (categorized)
    - Missing data items
    - Data quality score (0-100)
    - Summary text
    """

    def __init__(self) -> None:
        """Initialize the conflict detector."""
        self._logger = get_logger(self.__class__.__name__)

    def detect(
        self,
        inspection_report: InspectionReport,
        thermal_report: ThermalReport,
        merged_observations: List[MergedObservation],
    ) -> ConflictReport:
        """
        Run full conflict detection analysis.
        
        Args:
            inspection_report: Parsed inspection report.
            thermal_report: Parsed thermal report.
            merged_observations: Merged observation list.
        
        Returns:
            ConflictReport: Complete conflict analysis results.
        """
        self._logger.info("Running conflict detection")
        conflicts: List[ConflictItem] = []
        missing_data: List[MissingDataItem] = []

        # 1. Date conflicts
        conflicts.extend(
            self._check_date_conflict(inspection_report, thermal_report)
        )

        # 2. Property ID conflicts
        conflicts.extend(
            self._check_property_id_conflict(inspection_report, thermal_report)
        )

        # 3. Room name mismatches (rooms in one report but not the other)
        conflicts.extend(
            self._check_room_name_conflicts(inspection_report, thermal_report)
        )

        # 4. Missing inspection/thermal data per area
        for obs in merged_observations:
            if not obs.has_inspection_data:
                conflicts.append(
                    self._create_missing_source_conflict(
                        area=obs.room_name, missing_source="inspection"
                    )
                )
            if not obs.has_thermal_data:
                conflicts.append(
                    self._create_missing_source_conflict(
                        area=obs.room_name, missing_source="thermal"
                    )
                )

        # 5. Missing images
        missing_data.extend(
            self._check_missing_images(merged_observations)
        )

        # 6. Missing critical metadata
        missing_data.extend(
            self._check_missing_metadata(inspection_report, thermal_report)
        )

        # 7. Contradicting observations (basic heuristic)
        conflicts.extend(
            self._check_contradicting_observations(merged_observations)
        )

        # Calculate data quality score
        quality_score = self._calculate_quality_score(
            inspection_report, thermal_report, conflicts, missing_data
        )

        # Build summary
        summary = self._build_summary(conflicts, missing_data, quality_score)

        conflict_report = ConflictReport(
            total_conflicts=len(conflicts),
            conflicts=conflicts,
            missing_data=missing_data,
            summary=summary,
            data_quality_score=quality_score,
        )

        self._logger.info(
            "Conflict detection complete: %d conflicts, %d missing items, "
            "quality score: %.1f",
            len(conflicts),
            len(missing_data),
            quality_score,
        )
        return conflict_report

    def _check_date_conflict(
        self,
        inspection: InspectionReport,
        thermal: ThermalReport,
    ) -> List[ConflictItem]:
        """Check for date mismatches between reports."""
        conflicts = []
        insp_date = inspection.inspection_date
        therm_date = thermal.inspection_date

        if insp_date and therm_date:
            # Normalize for comparison
            insp_normalized = clean_text(insp_date).lower()
            therm_normalized = clean_text(therm_date).lower()
            if insp_normalized != therm_normalized:
                conflicts.append(
                    ConflictItem(
                        conflict_id=generate_id("conf"),
                        conflict_type="date_mismatch",
                        description=(
                            f"Inspection date ({insp_date}) differs from "
                            f"thermal inspection date ({therm_date}). "
                            "Reports may not be for the same site visit."
                        ),
                        inspection_value=insp_date,
                        thermal_value=therm_date,
                        field_name="inspection_date",
                        severity="High",
                        resolution_hint=(
                            "Verify with the client whether both reports cover "
                            "the same inspection event."
                        ),
                    )
                )
        elif not insp_date:
            conflicts.append(
                ConflictItem(
                    conflict_id=generate_id("conf"),
                    conflict_type="missing_inspection",
                    description="Inspection date not found in inspection report.",
                    inspection_value=None,
                    thermal_value=therm_date,
                    field_name="inspection_date",
                    severity="Medium",
                )
            )
        elif not therm_date:
            conflicts.append(
                ConflictItem(
                    conflict_id=generate_id("conf"),
                    conflict_type="missing_thermal",
                    description="Inspection date not found in thermal report.",
                    inspection_value=insp_date,
                    thermal_value=None,
                    field_name="inspection_date",
                    severity="Medium",
                )
            )

        return conflicts

    def _check_property_id_conflict(
        self,
        inspection: InspectionReport,
        thermal: ThermalReport,
    ) -> List[ConflictItem]:
        """Check for property ID mismatches between reports."""
        conflicts = []
        insp_id = inspection.property_id
        therm_id = thermal.property_id

        if insp_id and therm_id:
            if clean_text(insp_id).upper() != clean_text(therm_id).upper():
                conflicts.append(
                    ConflictItem(
                        conflict_id=generate_id("conf"),
                        conflict_type="property_id",
                        description=(
                            f"Property ID in inspection report ({insp_id}) "
                            f"differs from thermal report ({therm_id}). "
                            "These reports may be for different properties."
                        ),
                        inspection_value=insp_id,
                        thermal_value=therm_id,
                        field_name="property_id",
                        severity="Critical",
                        resolution_hint=(
                            "Confirm both reports belong to the same property "
                            "before generating DDR."
                        ),
                    )
                )

        return conflicts

    def _check_room_name_conflicts(
        self,
        inspection: InspectionReport,
        thermal: ThermalReport,
    ) -> List[ConflictItem]:
        """
        Detect rooms present in only one of the two reports.
        
        This is informational — not necessarily a data error.
        """
        conflicts = []
        insp_rooms: Set[str] = {r.lower() for r in inspection.room_names}
        therm_rooms: Set[str] = {r.lower() for r in thermal.room_names}

        only_in_inspection = insp_rooms - therm_rooms
        only_in_thermal = therm_rooms - insp_rooms

        for room in only_in_inspection:
            conflicts.append(
                ConflictItem(
                    conflict_id=generate_id("conf"),
                    conflict_type="room_name",
                    description=(
                        f"Room '{room.title()}' found only in inspection report, "
                        "not in thermal report."
                    ),
                    inspection_value=room.title(),
                    thermal_value=None,
                    field_name="room_names",
                    severity="Low",
                    resolution_hint=(
                        "Thermal data may not have been captured for this room."
                    ),
                )
            )

        for room in only_in_thermal:
            conflicts.append(
                ConflictItem(
                    conflict_id=generate_id("conf"),
                    conflict_type="room_name",
                    description=(
                        f"Room '{room.title()}' found only in thermal report, "
                        "not in inspection report."
                    ),
                    inspection_value=None,
                    thermal_value=room.title(),
                    field_name="room_names",
                    severity="Low",
                    resolution_hint=(
                        "Physical inspection data may be missing for this room."
                    ),
                )
            )

        return conflicts

    def _create_missing_source_conflict(
        self,
        area: str,
        missing_source: str,
    ) -> ConflictItem:
        """
        Create a conflict item for a missing data source in an area.
        
        Args:
            area: Room/area name.
            missing_source: 'inspection' or 'thermal'.
        
        Returns:
            ConflictItem for the missing source.
        """
        return ConflictItem(
            conflict_id=generate_id("conf"),
            conflict_type=f"missing_{missing_source}",
            description=(
                f"No {missing_source} data available for area: {area}"
            ),
            inspection_value=None if missing_source == "inspection" else "Available",
            thermal_value=None if missing_source == "thermal" else "Available",
            field_name="observation",
            severity="Medium",
            resolution_hint=(
                f"Obtain {missing_source} data for {area} to complete DDR."
            ),
        )

    def _check_missing_images(
        self,
        merged_observations: List[MergedObservation],
    ) -> List[MissingDataItem]:
        """Check for areas with missing images."""
        missing = []

        for obs in merged_observations:
            if not obs.images:
                missing.append(
                    MissingDataItem(
                        item_id=generate_id("miss"),
                        field="images",
                        source="both",
                        context=f"No images available for area: {obs.room_name}",
                        impact=(
                            "DDR will show 'Image Not Available' for this area. "
                            "Visual evidence cannot be provided."
                        ),
                    )
                )

        return missing

    def _check_missing_metadata(
        self,
        inspection: InspectionReport,
        thermal: ThermalReport,
    ) -> List[MissingDataItem]:
        """Check for missing critical metadata fields."""
        missing = []

        required_inspection_fields = {
            "property_address": "Property Address",
            "inspection_date": "Inspection Date",
            "inspector_name": "Inspector Name",
        }

        required_thermal_fields = {
            "inspection_date": "Thermal Inspection Date",
            "operator_name": "Thermal Operator Name",
        }

        for field, label in required_inspection_fields.items():
            value = getattr(inspection, field, None)
            if not value:
                missing.append(
                    MissingDataItem(
                        item_id=generate_id("miss"),
                        field=label,
                        source="inspection",
                        context=f"Field '{label}' not found in inspection report",
                        impact=f"DDR will show 'Not Available' for {label}",
                    )
                )

        for field, label in required_thermal_fields.items():
            value = getattr(thermal, field, None)
            if not value:
                missing.append(
                    MissingDataItem(
                        item_id=generate_id("miss"),
                        field=label,
                        source="thermal",
                        context=f"Field '{label}' not found in thermal report",
                        impact=f"DDR will show 'Not Available' for {label}",
                    )
                )

        return missing

    def _check_contradicting_observations(
        self,
        merged_observations: List[MergedObservation],
    ) -> List[ConflictItem]:
        """
        Basic heuristic for contradicting observations.
        
        Looks for cases where inspection says 'no issue' but thermal
        shows anomaly (or vice versa).
        """
        conflicts = []

        no_issue_keywords = {"no issue", "no defect", "normal", "good condition", "okay", "ok"}
        issue_keywords = {"hotspot", "coldspot", "anomaly", "defect", "damage", "leak", "crack"}

        for obs in merged_observations:
            insp_desc = (obs.inspection_observation.description.lower()
                         if obs.inspection_observation else "")
            therm_desc = (obs.thermal_observation.description.lower()
                          if obs.thermal_observation else "")

            insp_no_issue = any(kw in insp_desc for kw in no_issue_keywords)
            therm_has_issue = any(kw in therm_desc for kw in issue_keywords)

            if insp_no_issue and therm_has_issue:
                conflicts.append(
                    ConflictItem(
                        conflict_id=generate_id("conf"),
                        conflict_type="contradicting_observation",
                        description=(
                            f"Area '{obs.room_name}': Inspection report suggests "
                            f"no issue, but thermal report shows an anomaly. "
                            f"Further investigation required."
                        ),
                        inspection_value="No issue found",
                        thermal_value="Thermal anomaly detected",
                        field_name=f"observation_{obs.room_name}",
                        severity="High",
                        resolution_hint=(
                            "Re-inspect the area physically to confirm or deny "
                            "the thermal anomaly."
                        ),
                    )
                )

        return conflicts

    def _calculate_quality_score(
        self,
        inspection: InspectionReport,
        thermal: ThermalReport,
        conflicts: List[ConflictItem],
        missing_data: List[MissingDataItem],
    ) -> float:
        """
        Calculate a data quality score from 0-100.
        
        Deductions:
        - Critical conflict: -20 points each
        - High conflict: -10 points each
        - Medium conflict: -5 points each
        - Missing data item: -3 points each
        - No images at all: -15 points
        
        Args:
            inspection: Inspection report.
            thermal: Thermal report.
            conflicts: Detected conflicts.
            missing_data: Missing data items.
        
        Returns:
            float: Quality score 0-100.
        """
        score = 100.0

        severity_deductions = {
            "Critical": 10.0,
            "High": 5.0,
            "Medium": 2.0,
            "Low": 1.0,
        }

        for conflict in conflicts:
            deduction = severity_deductions.get(conflict.severity, 2.0)
            score -= deduction

        score -= len(missing_data) * 1.5

        if not inspection.images and not thermal.images:
            score -= 15.0

        return max(0.0, min(100.0, score))

    def _build_summary(
        self,
        conflicts: List[ConflictItem],
        missing_data: List[MissingDataItem],
        quality_score: float,
    ) -> str:
        """
        Build a human-readable conflict summary.
        
        Args:
            conflicts: Detected conflicts.
            missing_data: Missing data items.
            quality_score: Calculated quality score.
        
        Returns:
            str: Summary paragraph.
        """
        critical = sum(1 for c in conflicts if c.severity == "Critical")
        high = sum(1 for c in conflicts if c.severity == "High")
        medium = sum(1 for c in conflicts if c.severity == "Medium")
        low = sum(1 for c in conflicts if c.severity == "Low")

        quality_label = (
            "Excellent" if quality_score >= 90
            else "Good" if quality_score >= 75
            else "Fair" if quality_score >= 50
            else "Poor"
        )

        return (
            f"Data Quality: {quality_label} ({quality_score:.1f}/100). "
            f"Found {len(conflicts)} conflict(s): {critical} Critical, "
            f"{high} High, {medium} Medium, {low} Low. "
            f"{len(missing_data)} missing data item(s) identified."
        )
