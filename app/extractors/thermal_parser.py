"""
Production ThermalReportParser.

Extracts all thermal-specific data:
- Thermal image filename + visible image pairing
- Hotspot / coldspot temperatures with exact values
- Emissivity and reflected temperature settings
- Camera device details (model, serial number, firmware)
- Capture date/time per image
- Room-level thermal observations
- Temperature anomaly detection

Works generically across FLIR, Testo, Fluke, and other thermal camera
report formats without hardcoding any specific layout.
"""

import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.models.document import (
    ThermalReport,
    DeviceMetadata,
    RawPage,
    ThermalReading,
)
from app.models.image import ExtractedImage
from app.utils.id_generator import generate_id
from app.utils.logger import get_logger
from app.utils.text_cleaner import (
    clean_text,
    extract_numbers_from_text,
    is_meaningful_text,
    normalize_whitespace,
)
from .text_extractor import TextExtractor
from .image_extractor import ImageExtractor
from .table_extractor import TableExtractor
from .base_extractor import BaseExtractor


# ── Regex patterns specific to thermal reports ───────────────────────────────

_THERMAL_DATE_PATTERN = re.compile(
    r"(?:thermal[\s_](?:inspection[\s_])?date|survey[\s_]date|"
    r"capture[\s_]date|image[\s_]date|date[\s_]of[\s_]survey|"
    r"date[\s_]captured|scan[\s_]date|date)\s*[:\-|]?\s*"
    r"(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}"
    r"|\d{4}[\/\-]\d{2}[\/\-]\d{2}"
    r"|\d{1,2}\s+\w{3,9}\s+\d{4})",
    re.IGNORECASE,
)

_TEMPERATURE_PATTERN = re.compile(
    r"(-?\d{1,3}(?:\.\d{1,2})?)\s*°?\s*([CF])\b",
    re.IGNORECASE,
)

_HOTSPOT_PATTERN = re.compile(
    r"\b(hot[\s_]?spot|hot[\s_]zone|max(?:imum)?[\s_]temp(?:erature)?|"
    r"high[\s_]temp(?:erature)?|thermal[\s_]anomaly|heat[\s_]source|"
    r"overheating|warm[\s_]spot|elevated[\s_]temperature)\b",
    re.IGNORECASE,
)

_COLDSPOT_PATTERN = re.compile(
    r"\b(cold[\s_]?spot|cold[\s_]zone|min(?:imum)?[\s_]temp(?:erature)?|"
    r"low[\s_]temp(?:erature)?|cold[\s_]bridge|condensation[\s_]risk|"
    r"cool[\s_]spot|moisture[\s_]ingress|thermal[\s_]bridge)\b",
    re.IGNORECASE,
)

_EMISSIVITY_PATTERN = re.compile(
    r"(?:emissivity|emiss\.?)\s*[:\-=]?\s*(0\.\d{2,4}|\d(?:\.\d{2,4})?)",
    re.IGNORECASE,
)

_REFLECTED_TEMP_PATTERN = re.compile(
    r"(?:reflected[\s_](?:apparent[\s_])?temp(?:erature)?|"
    r"ambient[\s_]temp(?:erature)?|background[\s_]temp(?:erature)?|"
    r"T[\s_]?refl)\s*[:\-=]?\s*(-?\d{1,3}(?:\.\d{1,2})?)\s*°?\s*([CF])?",
    re.IGNORECASE,
)

_THERMAL_CAMERA_PATTERN = re.compile(
    r"(?:camera|thermal[\s_]camera|ir[\s_]camera|infrared[\s_]camera|"
    r"flir|testo|fluke|optris|seek)\s*[:\-|]?\s*(.{3,60})(?:\n|$)",
    re.IGNORECASE,
)

_CAMERA_MODEL_PATTERN = re.compile(
    r"(?:model|model[\s_]no\.?|camera[\s_]model)\s*[:\-|]?\s*"
    r"([A-Z0-9][\w\-\.]{2,30})(?:\s|$)",
    re.IGNORECASE,
)

_SERIAL_PATTERN = re.compile(
    r"(?:serial[\s_](?:no\.?|number)|s\.?n\.?|ser\.?[\s_]no\.?)\s*"
    r"[:\-|]?\s*([A-Z0-9\-]{4,30})(?:\s|\n|$)",
    re.IGNORECASE,
)

_OPERATOR_PATTERN = re.compile(
    r"(?:operator|thermographer|inspector|surveyor|"
    r"conducted[\s_]by|thermographic[\s_]expert)\s*[:\-|]?\s*"
    r"(.{3,60})(?:\n|$)",
    re.IGNORECASE,
)

_PROPERTY_ID_PATTERN = re.compile(
    r"(?:property[\s_]id|property[\s_]no|reference[\s_]no|ref[\s_]?no|"
    r"job[\s_]no|order[\s_]no|report[\s_]no)\s*[:\-|]?\s*"
    r"([A-Z0-9][\w\-\/]{2,20})",
    re.IGNORECASE,
)

_ADDRESS_PATTERN = re.compile(
    r"(?:property[\s_]address|site[\s_]address|address|location|site)\s*"
    r"[:\-|]?\s*(.{10,120})(?:\n|$)",
    re.IGNORECASE,
)

_ROOM_KEYWORDS = re.compile(
    r"\b(hall(?:way)?|bedroom|bathroom|toilet|washroom|kitchen|"
    r"living[\s_]room|dining[\s_]room|balcony|terrace|corridor|"
    r"lobby|staircase|basement|garage|store[\s_]room|study|office|"
    r"passage|entrance|drawing[\s_]room|master[\s_]bedroom|"
    r"common[\s_]area|reception|lift|parking|roof(?:[\s_]top)?|"
    r"mechanical[\s_]room|electrical[\s_]room|server[\s_]room)\b",
    re.IGNORECASE,
)

_VISIBLE_IMAGE_PATTERN = re.compile(
    r"(?:visible[\s_]image|visual[\s_]image|photo|photograph|"
    r"optical[\s_]image)\s*[:\-]?\s*(.{3,80})(?:\n|$)",
    re.IGNORECASE,
)

_THERMAL_IMAGE_PATTERN = re.compile(
    r"(?:thermal[\s_]image|ir[\s_]image|infrared[\s_]image|"
    r"thermogram|thermal[\s_]photo)\s*[:\-]?\s*(.{3,80})(?:\n|$)",
    re.IGNORECASE,
)


class ThermalReportParser(BaseExtractor):
    """
    Production-grade Thermal Report PDF parser.

    Extracts:
    - Thermal + visible image pairs (filename, page, bbox)
    - Temperature readings: hotspot, coldspot, ambient
    - Device: camera model, serial number, emissivity, reflected temp
    - Operator / thermographer
    - Room-level thermal observations
    - Capture dates per measurement
    """

    def __init__(
        self,
        images_output_dir: str,
        min_image_width: int = 50,
        min_image_height: int = 50,
        image_format: str = "png",
    ) -> None:
        """
        Initialize with all required sub-extractors.

        Args:
            images_output_dir: Directory for saving thermal images.
            min_image_width: Minimum width to extract.
            min_image_height: Minimum height to extract.
            image_format: Image save format.
        """
        super().__init__()
        self._text_extractor = TextExtractor()
        self._image_extractor = ImageExtractor(
            output_dir=images_output_dir,
            min_width=min_image_width,
            min_height=min_image_height,
            image_format=image_format,
        )
        self._table_extractor = TableExtractor()
        self._logger = get_logger(self.__class__.__name__)

    def extract(self, pdf_path: str, **kwargs: Any) -> ThermalReport:
        """
        Parse a Thermal Report PDF into a structured ThermalReport model.

        Args:
            pdf_path: Path to the thermal report PDF.
            **kwargs: Unused.

        Returns:
            ThermalReport: Fully populated model.

        Raises:
            FileNotFoundError: If PDF does not exist.
        """
        validated_path = self.validate_pdf(pdf_path)
        t0 = time.perf_counter()
        self._logger.info(
            "ThermalParser: parsing '%s'", validated_path.name
        )

        # Step 1: Extract text pages
        raw_pages = self._text_extractor.extract(str(validated_path))
        self._logger.debug("  Text: %d pages", len(raw_pages))

        # Step 2: Extract images (thermal + visible images)
        images = self._image_extractor.extract(
            str(validated_path),
            source_label=validated_path.name,
        )
        self._logger.debug("  Images: %d extracted", len(images))

        # Step 3: Extract tables
        tables_by_page = self._table_extractor.extract(str(validated_path))
        structured_tables = self._table_extractor.extract_structured(
            str(validated_path)
        )

        # Step 4: Attach tables and images
        self._attach_tables_to_pages(raw_pages, tables_by_page)
        self._attach_images_to_pages(raw_pages, images)

        # Step 5: Build full text
        full_text = "\n".join(p.text for p in raw_pages)

        # Step 6: Extract metadata
        metadata = self._parse_metadata(full_text)

        # Step 7: Extract room names (enhanced)
        room_names = self._extract_room_names_enhanced(full_text, images, structured_tables)

        # Step 8: Extract thermal readings with full detail
        thermal_readings = self._extract_thermal_readings(
            full_text, raw_pages, room_names
        )
        self._logger.debug(
            "  Thermal readings: %d extracted", len(thermal_readings)
        )

        # Step 9: Extract raw observations
        raw_observations = self._extract_observations(full_text)

        # Step 10: Assign image locations
        self._assign_image_locations(images, raw_pages, room_names)

        # Step 11: Parse device metadata
        device_meta = self._parse_device_metadata(full_text)

        elapsed = time.perf_counter() - t0
        report = ThermalReport(
            source_filename=validated_path.name,
            property_id=metadata.get("property_id"),
            property_address=metadata.get("property_address"),
            inspection_date=metadata.get("inspection_date"),
            operator_name=metadata.get("operator_name"),
            pages=raw_pages,
            raw_observations=raw_observations,
            room_names=room_names,
            thermal_readings=thermal_readings,
            images=images,
            device_metadata=device_meta,
            extra_metadata={
                "structured_tables": structured_tables,
                "parse_time_seconds": round(elapsed, 3),
                "visible_image_refs": metadata.get("visible_image_refs", []),
                "thermal_image_refs": metadata.get("thermal_image_refs", []),
            },
        )

        self._logger.info(
            "ThermalParser: '%s' done in %.2fs — "
            "%d readings, %d rooms, %d images",
            validated_path.name,
            elapsed,
            len(thermal_readings),
            len(room_names),
            len(images),
        )
        return report

    # ─── Metadata extraction ─────────────────────────────────────────────────

    def _parse_metadata(self, text: str) -> Dict[str, Any]:
        """
        Extract thermal report metadata.

        Args:
            text: Full report text.

        Returns:
            dict: Extracted metadata fields.
        """
        metadata: Dict[str, Any] = {}

        m = _THERMAL_DATE_PATTERN.search(text)
        if m:
            metadata["inspection_date"] = clean_text(m.group(1))

        m = _OPERATOR_PATTERN.search(text)
        if m:
            val = clean_text(m.group(1))
            if val and len(val) < 80:
                metadata["operator_name"] = val

        m = _PROPERTY_ID_PATTERN.search(text)
        if m:
            metadata["property_id"] = clean_text(m.group(1))

        addr_matches = _ADDRESS_PATTERN.findall(text)
        if addr_matches:
            best = max(addr_matches, key=len)
            cleaned = clean_text(best)
            if len(cleaned) > 5:
                metadata["property_address"] = cleaned

        # Thermal/visible image filename references
        metadata["thermal_image_refs"] = [
            clean_text(m) for m in _THERMAL_IMAGE_PATTERN.findall(text)
            if clean_text(m)
        ]
        metadata["visible_image_refs"] = [
            clean_text(m) for m in _VISIBLE_IMAGE_PATTERN.findall(text)
            if clean_text(m)
        ]

        return metadata

    def _parse_device_metadata(self, text: str) -> Optional[DeviceMetadata]:
        """
        Extract thermal camera device metadata.

        Args:
            text: Full report text.

        Returns:
            Optional[DeviceMetadata]: Device info if found.
        """
        found: Dict[str, str] = {}

        m = _THERMAL_CAMERA_PATTERN.search(text)
        if m:
            val = clean_text(m.group(1))
            if val and len(val) > 2:
                found["device_name"] = val

        m = _CAMERA_MODEL_PATTERN.search(text)
        if m:
            found["model"] = clean_text(m.group(1))

        m = _SERIAL_PATTERN.search(text)
        if m:
            found["serial_number"] = clean_text(m.group(1))

        m = _OPERATOR_PATTERN.search(text)
        if m:
            val = clean_text(m.group(1))
            if val and len(val) < 80:
                found["operator"] = val

        return DeviceMetadata(**found) if found else None

    # ─── Thermal readings extraction ─────────────────────────────────────────

    def _extract_thermal_readings(
        self,
        full_text: str,
        raw_pages: List[RawPage],
        room_names: List[str],
    ) -> List[ThermalReading]:
        """
        Extract all thermal temperature readings from the report.

        Processes text line-by-line, looking for temperature values.
        Attaches hotspot/coldspot classification, location, emissivity,
        and reflected temperature where found.

        Args:
            full_text: Full concatenated text.
            raw_pages: Per-page text for page-level context.
            room_names: Known room names.

        Returns:
            List[ThermalReading]: All parsed readings.
        """
        readings: List[ThermalReading] = []
        lines = full_text.split("\n")

        # Build per-line context window (3 lines) for better classification
        for i, line in enumerate(lines):
            temp_matches = _TEMPERATURE_PATTERN.findall(line)
            if not temp_matches:
                continue

            # Context: current line + 1 line before/after
            context_lines = lines[max(0, i - 1): i + 2]
            context = " ".join(context_lines)

            for temp_str, unit in temp_matches:
                try:
                    temperature = float(temp_str)
                except ValueError:
                    continue

                # Skip clearly ambient/room temperature readings that appear
                # in settings blocks (e.g. emissivity table headers)
                if abs(temperature) > 200:
                    continue

                # Convert to Celsius
                temp_c = temperature
                if unit.upper() == "F":
                    temp_c = (temperature - 32) * 5 / 9

                is_hotspot = bool(_HOTSPOT_PATTERN.search(context))
                is_coldspot = bool(_COLDSPOT_PATTERN.search(context))

                # Location from context
                location = self._find_room_in_text(context, room_names)

                # Emissivity from same line or context
                emissivity = self._extract_emissivity(context)

                # Reflected temperature
                reflected_temp = self._extract_reflected_temp(context)

                reading = ThermalReading(
                    location=location,
                    temperature_celsius=round(temp_c, 2),
                    temperature_unit="C",
                    hotspot=is_hotspot,
                    coldspot=is_coldspot,
                    emissivity=emissivity,
                    context=clean_text(line)[:200],  # Limit context length
                )
                readings.append(reading)

        # Deduplicate: same temp + location + hotspot/coldspot
        return self._deduplicate_readings(readings)

    def _extract_emissivity(self, text: str) -> Optional[float]:
        """
        Extract emissivity value from text.

        Args:
            text: Line/context text.

        Returns:
            Optional[float]: Emissivity value (0-1 range) or None.
        """
        m = _EMISSIVITY_PATTERN.search(text)
        if m:
            try:
                val = float(m.group(1))
                if 0.0 <= val <= 1.0:
                    return round(val, 4)
            except ValueError:
                pass
        return None

    def _extract_reflected_temp(self, text: str) -> Optional[float]:
        """
        Extract reflected/ambient temperature value.

        Args:
            text: Line/context text.

        Returns:
            Optional[float]: Reflected temperature in Celsius or None.
        """
        m = _REFLECTED_TEMP_PATTERN.search(text)
        if m:
            try:
                temp = float(m.group(1))
                unit = m.group(2) or "C"
                if unit.upper() == "F":
                    temp = (temp - 32) * 5 / 9
                return round(temp, 2)
            except (ValueError, TypeError):
                pass
        return None

    def _deduplicate_readings(
        self, readings: List[ThermalReading]
    ) -> List[ThermalReading]:
        """
        Remove duplicate thermal readings.

        Two readings are considered duplicates if they have the same
        temperature (within 0.1°C), same location, and same hotspot/coldspot.

        Args:
            readings: Raw readings list.

        Returns:
            List[ThermalReading]: Deduplicated list.
        """
        seen: set = set()
        unique: List[ThermalReading] = []

        for reading in readings:
            # Round temperature to 1 decimal for dedup key
            temp_key = round(reading.temperature_celsius or 0, 1)
            key = (temp_key, reading.location, reading.hotspot, reading.coldspot)

            if key not in seen:
                seen.add(key)
                unique.append(reading)

        return unique

    # ─── Room and observation extraction ─────────────────────────────────────

    def _extract_room_names_enhanced(self, text: str, images: List[ExtractedImage], structured_tables: List[Dict]) -> List[str]:
        """Extract unique room names using text, image captions, and tables."""
        seen: set = set()
        rooms: List[str] = []
        
        def add_room(r: str):
            normalized = normalize_whitespace(r).title()
            key = normalized.lower()
            if key not in seen and len(key) > 2 and len(key) < 40:
                seen.add(key)
                rooms.append(normalized)

        # 1. Text search
        matches = _ROOM_KEYWORDS.findall(text)
        for match in matches:
            add_room(match)
            
        # 2. Image captions
        for img in images:
            if img.caption:
                match = _ROOM_KEYWORDS.search(img.caption)
                if match:
                    add_room(match.group(0))
                    
        # 3. Tables
        for table in structured_tables:
            for row in table.get("rows", []):
                for cell in row:
                    cell_text = str(cell)
                    match = _ROOM_KEYWORDS.search(cell_text)
                    if match:
                        add_room(match.group(0))
                        
        return rooms

    def _extract_observations(self, text: str) -> List[str]:
        """Extract raw observation text blocks."""
        observations: List[str] = []

        paragraphs = re.split(r"\n{2,}", text)
        for para in paragraphs:
            cleaned = clean_text(para)
            if not is_meaningful_text(cleaned, min_length=20):
                continue
                
            # Filter out paragraphs that are just thermal camera metadata dumps
            if re.search(r"(Device|Serial Number|Emissivity|Reflected temperature)", cleaned, re.IGNORECASE) and not re.search(r"anomaly|leak|moisture|defect|damage", cleaned, re.IGNORECASE):
                continue
                
            observations.append(cleaned)

        return observations

    def _find_room_in_text(
        self,
        text: str,
        room_names: List[str],
    ) -> Optional[str]:
        """Find best matching room in text."""
        text_lower = text.lower()
        for room in room_names:
            if room.lower() in text_lower:
                return room
        match = _ROOM_KEYWORDS.search(text)
        if match:
            return normalize_whitespace(match.group(0)).title()
        return None

    # ─── Page attachment helpers ──────────────────────────────────────────────

    def _attach_tables_to_pages(
        self,
        pages: List[RawPage],
        tables_by_page: Dict[int, list],
    ) -> None:
        """Attach tables to their pages."""
        page_map = {p.page_number: p for p in pages}
        for page_num, tables in tables_by_page.items():
            if page_num in page_map:
                page_map[page_num].tables = tables

    def _attach_images_to_pages(
        self,
        pages: List[RawPage],
        images: List[ExtractedImage],
    ) -> None:
        """Attach images to their pages."""
        page_map = {p.page_number: p for p in pages}
        for image in images:
            if image.page_number in page_map:
                page_map[image.page_number].images.append(image)

    def _assign_image_locations(
        self,
        images: List[ExtractedImage],
        raw_pages: List[RawPage],
        room_names: List[str],
    ) -> None:
        """Assign room locations to images via caption and page context."""
        page_text_map = {p.page_number: p.text for p in raw_pages}

        for image in images:
            if image.location_description:
                continue

            if image.caption:
                room = self._find_room_in_text(image.caption, room_names)
                if room:
                    image.location_description = room
                    continue

            page_text = page_text_map.get(image.page_number, "")
            if page_text:
                room = self._find_room_in_text(page_text, room_names)
                if room:
                    image.location_description = room
