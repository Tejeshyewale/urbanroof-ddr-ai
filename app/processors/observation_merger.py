"""
Production ObservationMerger with confidence scoring and deduplication.

Matching strategy (weighted score):
  - Token Sort Ratio (40%) — handles word reordering
  - Partial Ratio (30%)    — handles substring matches ('Hall' in 'Main Hall')
  - WRatio (30%)           — composite ratio for robustness

Deduplication strategy:
  - Within-source deduplication using sentence similarity
  - Cross-source duplicate detection after merge

Each MergedObservation has:
  - confidence_score: float 0-100 (how confident the room match was)
  - match_method: str ('exact', 'fuzzy', 'keyword', 'unmatched')
  - source_pages: which pages the data came from
"""

import re
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz, process

from app.models.document import InspectionReport, ThermalReport
from app.models.observation import Observation, MergedObservation
from app.models.image import ExtractedImage
from app.utils.id_generator import generate_id
from app.utils.logger import get_logger
from app.utils.text_cleaner import clean_text, is_meaningful_text, normalize_whitespace


# Weights for composite fuzzy matching score
_TOKEN_SORT_WEIGHT = 0.40
_PARTIAL_RATIO_WEIGHT = 0.30
_WRATIO_WEIGHT = 0.30

_ROOM_KEYWORDS = re.compile(
    r"\b(hall(?:way)?|bedroom|bathroom|toilet|washroom|kitchen|"
    r"living[\s_]room|dining[\s_]room|balcony|terrace|corridor|"
    r"lobby|staircase|basement|garage|store[\s_]room|study|office|"
    r"passage|entrance|drawing[\s_]room|master[\s_]bedroom|"
    r"common[\s_]area|reception|roof(?:[\s_]top)?|parking|"
    r"mechanical[\s_]room|electrical[\s_]room)\b",
    re.IGNORECASE,
)


class ObservationMerger:
    """
    Merges inspection and thermal observations by room/area using
    weighted fuzzy string matching.

    Matching pipeline per inspection room:
    1. Exact match (confidence = 100)
    2. Weighted fuzzy match (token_sort + partial + wratio)
    3. Keyword-based match using extracted room keywords
    4. No match → standalone observation

    After merging, applies deduplication to prevent duplicate
    observations for the same room.
    """

    def __init__(self, fuzzy_threshold: int = 70) -> None:
        """
        Initialize merger.

        Args:
            fuzzy_threshold: Minimum weighted fuzzy score (0-100) to
                             accept a room name match.
        """
        self._threshold = fuzzy_threshold
        self._logger = get_logger(self.__class__.__name__)

    def merge(
        self,
        inspection_report: InspectionReport,
        thermal_report: ThermalReport,
    ) -> List[MergedObservation]:
        """
        Merge inspection and thermal observations.

        Args:
            inspection_report: Parsed inspection report.
            thermal_report: Parsed thermal report.

        Returns:
            List[MergedObservation]: One per unique area.
        """
        self._logger.info("ObservationMerger: starting merge")

        # Build per-room observation maps
        inspection_obs = self._build_inspection_observations(inspection_report)
        thermal_obs = self._build_thermal_observations(thermal_report)

        self._logger.debug(
            "  Inspection rooms: %d, Thermal rooms: %d",
            len(inspection_obs),
            len(thermal_obs),
        )

        # Merge by fuzzy room matching
        merged = self._merge_by_room(inspection_obs, thermal_obs)

        # Apply deduplication
        merged = self._deduplicate_merged(merged)

        self._logger.info(
            "ObservationMerger: %d merged observations", len(merged)
        )
        return merged

    # ─── Observation building ─────────────────────────────────────────────────

    def _build_inspection_observations(
        self,
        report: InspectionReport,
    ) -> Dict[str, Observation]:
        """
        Build room → Observation map from inspection report.

        Groups raw observations by detected room name.
        Attaches room-specific images.

        Args:
            report: Parsed inspection report.

        Returns:
            Dict[str, Observation]: room_name → observation.
        """
        obs_map: Dict[str, Observation] = {}

        for i, raw_text in enumerate(report.raw_observations):
            room = self._extract_room_from_text(raw_text, report.room_names)
            room_key = room if room else f"Area {i + 1}"

            room_images = self._get_room_images(
                report.images, room_key
            )

            if room_key not in obs_map:
                obs_map[room_key] = Observation(
                    observation_id=generate_id("insp"),
                    source="inspection",
                    room_name=room_key,
                    description=raw_text,
                    raw_text=raw_text,
                    images=room_images,
                    page_number=None,
                )
            else:
                existing = obs_map[room_key]
                merged_desc = existing.description + "\n" + raw_text
                merged_images = self._merge_image_lists(
                    existing.images, room_images
                )
                obs_map[room_key] = existing.model_copy(update={
                    "description": merged_desc,
                    "raw_text": existing.raw_text + "\n" + raw_text,
                    "images": merged_images,
                })

        # If no observations structured, use full text as one block
        if not obs_map and report.raw_observations:
            full_text = "\n\n".join(report.raw_observations)
            obs_map["General"] = Observation(
                observation_id=generate_id("insp"),
                source="inspection",
                room_name="General",
                description=full_text,
                raw_text=full_text,
                images=report.images[:5],
            )

        # Positive/negative side data is now fully handled in InspectionReportParser
        # so we do not need to inject a mock "Positive Findings" room here.

        return obs_map

    def _build_thermal_observations(
        self,
        report: ThermalReport,
    ) -> Dict[str, Observation]:
        """
        Build room → Observation map from thermal report.

        Groups raw observations and thermal readings by room.

        Args:
            report: Parsed thermal report.

        Returns:
            Dict[str, Observation]: room_name → observation.
        """
        obs_map: Dict[str, Observation] = {}

        # Build from raw observations
        for i, raw_text in enumerate(report.raw_observations):
            room = self._extract_room_from_text(raw_text, report.room_names)
            room_key = room if room else f"Thermal Area {i + 1}"

            # Get thermal readings for this room
            room_readings = [
                r for r in report.thermal_readings
                if r.location and r.location.lower() == room_key.lower()
            ]
            thermal_context = self._format_thermal_readings(room_readings)

            full_desc = clean_text(raw_text)
            if thermal_context:
                full_desc = f"{full_desc}\n\nThermal Data: {thermal_context}"

            room_images = self._get_room_images(report.images, room_key)

            if room_key not in obs_map:
                obs_map[room_key] = Observation(
                    observation_id=generate_id("therm"),
                    source="thermal",
                    room_name=room_key,
                    description=full_desc,
                    raw_text=raw_text,
                    images=room_images,
                )
            else:
                existing = obs_map[room_key]
                obs_map[room_key] = existing.model_copy(update={
                    "description": existing.description + "\n" + full_desc,
                    "images": self._merge_image_lists(existing.images, room_images),
                })

        # Build from thermal readings grouped by location (fallback)
        if not obs_map and report.thermal_readings:
            location_groups: Dict[str, list] = {}
            for reading in report.thermal_readings:
                loc = reading.location or "Unknown Area"
                location_groups.setdefault(loc, []).append(reading)

            for loc, readings in location_groups.items():
                thermal_text = self._format_thermal_readings(readings)
                room_images = self._get_room_images(report.images, loc)
                obs_map[loc] = Observation(
                    observation_id=generate_id("therm"),
                    source="thermal",
                    room_name=loc,
                    description=thermal_text,
                    raw_text=thermal_text,
                    images=room_images,
                )

        # Fallback: use all images as general thermal
        if not obs_map and report.images:
            obs_map["General Thermal"] = Observation(
                observation_id=generate_id("therm"),
                source="thermal",
                room_name="General Thermal",
                description="Thermal imaging data available. See attached images.",
                raw_text="",
                images=report.images[:10],
            )

        return obs_map

    # ─── Merging ──────────────────────────────────────────────────────────────

    def _merge_by_room(
        self,
        inspection_obs: Dict[str, Observation],
        thermal_obs: Dict[str, Observation],
    ) -> List[MergedObservation]:
        """
        Merge inspection and thermal observations by sequential mapping and fuzzy room matching.
        """
        merged: List[MergedObservation] = []
        
        # Sort both by some order to align them sequentially
        insp_keys = list(inspection_obs.keys())
        therm_keys = list(thermal_obs.keys())
        
        # Use page-sequence correlation
        # We assume therm_keys (like Thermal Area 1, 2) can be mapped sequentially
        # to the insp_keys (Hall, Bedroom, etc.) if lengths are somewhat proportional
        # or we just map linearly.
        matched_thermal_keys = set()
        
        for i, insp_room in enumerate(insp_keys):
            insp_obs = inspection_obs[insp_room]
            
            # Try fuzzy match first, if it fails, fallback to sequence matching
            match_result = self._find_best_match(insp_room, therm_keys)
            
            # Sequence fallback: if we have 7 inspection rooms and roughly 7 thermal groups
            if not match_result and i < len(therm_keys):
                therm_room = therm_keys[i]
                if therm_room not in matched_thermal_keys:
                    match_result = (therm_room, 50.0, "page sequence")
                    
            if match_result and match_result[0] not in matched_thermal_keys:
                therm_room, confidence, method = match_result
                therm_obs = thermal_obs[therm_room]
                matched_thermal_keys.add(therm_room)

                all_images = self._merge_image_lists(
                    insp_obs.images, therm_obs.images
                )

                merged.append(MergedObservation(
                    merged_id=generate_id("merged"),
                    room_name=insp_room,
                    inspection_observation=insp_obs,
                    thermal_observation=therm_obs,
                    combined_description=self._combine_descriptions(
                        insp_obs.description, therm_obs.description
                    ),
                    inspection_evidence=self._extract_evidence(insp_obs.description),
                    thermal_evidence=self._extract_evidence(therm_obs.description),
                    reasoning=(
                        f"Matched '{insp_room}' (inspection) → "
                        f"'{therm_room}' (thermal) via {method} "
                        f"(confidence={confidence:.0f}/100)."
                    ),
                    images=all_images,
                    has_inspection_data=True,
                    has_thermal_data=True,
                ))
            else:
                # Inspection only
                merged.append(MergedObservation(
                    merged_id=generate_id("merged"),
                    room_name=insp_room,
                    inspection_observation=insp_obs,
                    thermal_observation=None,
                    combined_description=insp_obs.description or "Not Available",
                    inspection_evidence=self._extract_evidence(insp_obs.description),
                    thermal_evidence=[],
                    reasoning="No thermal observation matched for this area.",
                    images=insp_obs.images,
                    has_inspection_data=True,
                    has_thermal_data=False,
                ))

        # Add unmatched thermal observations under a general bucket
        unmatched_thermal = [
            therm_obs for k, therm_obs in thermal_obs.items()
            if k not in matched_thermal_keys
        ]
        
        if unmatched_thermal:
            combined_desc = "\n\n".join([o.description for o in unmatched_thermal if o.description])
            combined_imgs = []
            for o in unmatched_thermal:
                combined_imgs.extend(o.images)
                
            merged.append(MergedObservation(
                merged_id=generate_id("merged"),
                room_name="Additional Thermal Notes",
                inspection_observation=None,
                thermal_observation=unmatched_thermal[0],  # Mock
                combined_description=combined_desc or "Not Available",
                inspection_evidence=[],
                thermal_evidence=self._extract_evidence(combined_desc),
                reasoning="Thermal readings that could not be confidently mapped to a specific room.",
                images=self._merge_image_lists(combined_imgs, []),
                has_inspection_data=False,
                has_thermal_data=True,
            ))

        return merged

    def _find_best_match(
        self,
        query: str,
        candidates: List[str],
    ) -> Optional[Tuple[str, float, str]]:
        """
        Find best matching room name using weighted fuzzy scoring.

        Scoring = 0.40 * token_sort + 0.30 * partial + 0.30 * wratio

        Args:
            query: Room name to match.
            candidates: Candidate room names.

        Returns:
            Optional tuple (matched_room, score, method) or None.
        """
        if not candidates:
            return None

        # Step 1: Exact match
        for candidate in candidates:
            if query.lower().strip() == candidate.lower().strip():
                return (candidate, 100.0, "exact")

        # Step 2: Weighted fuzzy match
        best_candidate = None
        best_score = 0.0

        for candidate in candidates:
            token_sort = fuzz.token_sort_ratio(query, candidate)
            partial = fuzz.partial_ratio(query, candidate)
            wratio = fuzz.WRatio(query, candidate)

            weighted = (
                token_sort * _TOKEN_SORT_WEIGHT
                + partial * _PARTIAL_RATIO_WEIGHT
                + wratio * _WRATIO_WEIGHT
            )

            if weighted > best_score:
                best_score = weighted
                best_candidate = candidate

        if best_candidate and best_score >= self._threshold:
            self._logger.debug(
                "  Fuzzy match: '%s' → '%s' (score=%.1f)",
                query, best_candidate, best_score,
            )
            return (best_candidate, best_score, "fuzzy")

        # Step 3: Keyword-based match
        query_keywords = set(_ROOM_KEYWORDS.findall(query.lower()))
        for candidate in candidates:
            cand_keywords = set(_ROOM_KEYWORDS.findall(candidate.lower()))
            if query_keywords & cand_keywords:  # Non-empty intersection
                return (candidate, 65.0, "keyword")

        return None

    # ─── Deduplication ────────────────────────────────────────────────────────

    def _deduplicate_merged(
        self,
        merged: List[MergedObservation],
    ) -> List[MergedObservation]:
        """
        Remove near-duplicate merged observations using rapidfuzz and room matching.
        """
        if len(merged) <= 1:
            return merged

        keep: List[MergedObservation] = []
        skip_indices: set = set()

        for i, obs_a in enumerate(merged):
            if i in skip_indices:
                continue

            # Check for identical strings in positive/negative lists
            # Deduplicate the inner findings array
            obs_a.inspection_evidence = list(dict.fromkeys(obs_a.inspection_evidence))
            obs_a.thermal_evidence = list(dict.fromkeys(obs_a.thermal_evidence))

            for j, obs_b in enumerate(merged[i + 1:], start=i + 1):
                if j in skip_indices:
                    continue

                room_sim = fuzz.token_sort_ratio(obs_a.room_name, obs_b.room_name)
                # If they are practically the same area
                if room_sim >= 90:
                    # Combine their findings instead of just deleting
                    obs_a.inspection_evidence.extend([e for e in obs_b.inspection_evidence if e not in obs_a.inspection_evidence])
                    obs_a.thermal_evidence.extend([e for e in obs_b.thermal_evidence if e not in obs_a.thermal_evidence])
                    obs_a.images = self._merge_image_lists(obs_a.images, obs_b.images)
                    
                    # Deduplicate evidence strings using fuzzy matching
                    final_insp = []
                    for ev in obs_a.inspection_evidence:
                        if not any(fuzz.ratio(ev, existing) > 85 for existing in final_insp):
                            final_insp.append(ev)
                    obs_a.inspection_evidence = final_insp
                    
                    final_therm = []
                    for ev in obs_a.thermal_evidence:
                        if not any(fuzz.ratio(ev, existing) > 85 for existing in final_therm):
                            final_therm.append(ev)
                    obs_a.thermal_evidence = final_therm
                    
                    skip_indices.add(j)

            if i not in skip_indices:
                keep.append(obs_a)

        return keep

    # ─── Helper methods ───────────────────────────────────────────────────────

    def _get_room_images(
        self,
        all_images: List[ExtractedImage],
        room_name: str,
    ) -> List[ExtractedImage]:
        """Get images matching a room name."""
        room_lower = room_name.lower()
        return [
            img for img in all_images
            if img.location_description
            and img.location_description.lower() == room_lower
        ]

    def _merge_image_lists(
        self,
        list_a: List[ExtractedImage],
        list_b: List[ExtractedImage],
    ) -> List[ExtractedImage]:
        """
        Merge two image lists, deduplicating by image_id.

        Args:
            list_a: First image list.
            list_b: Second image list.

        Returns:
            Merged unique list.
        """
        seen_ids: set = set()
        result: List[ExtractedImage] = []
        for img in list_a + list_b:
            if img.image_id not in seen_ids:
                seen_ids.add(img.image_id)
                result.append(img)
        return result

    def _format_thermal_readings(self, readings: list) -> str:
        """
        Format thermal readings into a human-readable string.

        Args:
            readings: List of ThermalReading objects.

        Returns:
            str: Formatted thermal data string.
        """
        if not readings:
            return ""

        parts: List[str] = []
        for r in readings:
            segments: List[str] = []
            if r.temperature_celsius is not None:
                segments.append(f"{r.temperature_celsius}°C")
            if r.hotspot:
                segments.append("Hotspot detected")
            if r.coldspot:
                segments.append("Coldspot detected")
            if r.emissivity is not None:
                segments.append(f"Emissivity={r.emissivity}")
            if segments:
                parts.append(", ".join(segments))

        return "; ".join(parts) if parts else ""

    def _combine_descriptions(
        self,
        inspection_desc: str,
        thermal_desc: str,
    ) -> str:
        """
        Combine inspection and thermal descriptions.

        Args:
            inspection_desc: Inspection observation text.
            thermal_desc: Thermal observation text.

        Returns:
            str: Combined description.
        """
        parts: List[str] = []
        if inspection_desc and is_meaningful_text(inspection_desc, min_length=5):
            parts.append(f"Inspection Findings:\n{inspection_desc.strip()}")
        if thermal_desc and is_meaningful_text(thermal_desc, min_length=5):
            parts.append(f"Thermal Findings:\n{thermal_desc.strip()}")
        return "\n\n".join(parts) if parts else "Not Available"

    def _extract_evidence(self, text: str) -> List[str]:
        """
        Extract key evidence bullet points from observation text.

        Args:
            text: Observation description.

        Returns:
            List[str]: Evidence points (max 10).
        """
        if not text:
            return []

        # Split on sentences and bullet points
        parts = re.split(
            r"(?<=[.!?])\s+|\n[-•*►]\s*|\n\d+\.\s*|\n",
            text
        )
        evidence: List[str] = []
        for part in parts:
            cleaned = clean_text(part)
            if is_meaningful_text(cleaned, min_length=8):
                evidence.append(cleaned)

        return evidence[:10]

    def _extract_room_from_text(
        self,
        text: str,
        known_rooms: List[str],
    ) -> Optional[str]:
        """
        Extract best matching room name from observation text.

        Args:
            text: Observation text.
            known_rooms: Known room names from report.

        Returns:
            Optional[str]: Matched room name or None.
        """
        # Try explicit regex extraction first (since we formatted it this way)
        match = re.search(r"Area:\s*(.+?)\n", text, re.IGNORECASE)
        if match:
            candidate = match.group(1).strip()
            # fuzzy check against known_rooms in case of minor casing diff
            for room in known_rooms:
                if room.lower() == candidate.lower():
                    return room
            return candidate  # if it didn't match known, still return the explicitly stated one!

        text_lower = text.lower()

        # Exact known room match (sort by length descending to prevent 'Bedroom' matching 'Master Bedroom')
        for room in sorted(known_rooms, key=len, reverse=True):
            if room.lower() in text_lower:
                return room

        # Generic keyword match
        match = _ROOM_KEYWORDS.search(text)
        if match:
            return normalize_whitespace(match.group(0)).title()

        return None
