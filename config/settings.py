"""
Configuration management for DDR AI System.

Loads settings from environment variables with sensible defaults.
Uses pydantic-settings for validation.
"""

import os
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Application-wide configuration loaded from environment variables.
    
    All values can be overridden via .env file or environment.
    """

    # ── LLM Provider ────────────────────────────────────────────────────────
    llm_provider: str = Field(
        default="openai",
        description="LLM provider: 'openai' or 'anthropic'",
    )
    openai_api_key: Optional[str] = Field(
        default=None, description="OpenAI API key"
    )
    openai_model: str = Field(
        default="gpt-4o", description="OpenAI model name"
    )
    anthropic_api_key: Optional[str] = Field(
        default=None, description="Anthropic API key"
    )
    anthropic_model: str = Field(
        default="claude-3-5-sonnet-20241022",
        description="Anthropic model name",
    )
    llm_temperature: float = Field(
        default=0.1,
        description="LLM temperature (lower = more deterministic)",
    )
    llm_max_tokens: int = Field(
        default=4096, description="Max tokens per LLM call"
    )

    # ── Paths ────────────────────────────────────────────────────────────────
    data_dir: Path = Field(
        default=Path("data"),
        description="Base data directory",
    )
    input_dir: Path = Field(
        default=Path("data/input"),
        description="Input PDFs directory",
    )
    output_dir: Path = Field(
        default=Path("data/output"),
        description="Output directory",
    )
    images_output_dir: Path = Field(
        default=Path("data/output/images"),
        description="Extracted images output directory",
    )
    reports_output_dir: Path = Field(
        default=Path("data/output/reports"),
        description="Generated reports output directory",
    )

    # ── PDF Extraction ───────────────────────────────────────────────────────
    image_dpi: int = Field(
        default=150, description="DPI for image extraction from PDFs"
    )
    image_min_width: int = Field(
        default=50, description="Minimum image width in pixels to extract"
    )
    image_min_height: int = Field(
        default=50, description="Minimum image height in pixels to extract"
    )
    image_format: str = Field(
        default="png", description="Image save format: 'png' or 'jpeg'"
    )
    text_extraction_method: str = Field(
        default="pymupdf",
        description="Primary text extraction: 'pymupdf' or 'pdfplumber'",
    )

    # ── Matching / Merging ───────────────────────────────────────────────────
    fuzzy_match_threshold: int = Field(
        default=70,
        description="RapidFuzz score threshold (0-100) for room name matching",
    )

    # ── Report Generation ────────────────────────────────────────────────────
    report_format: str = Field(
        default="docx",
        description="Output format: 'docx' or 'pdf'",
    )
    company_name: str = Field(
        default="UrbanRoof",
        description="Company name for report header",
    )
    report_title: str = Field(
        default="Detailed Diagnostic Report (DDR)",
        description="Report title",
    )

    # ── Logging ──────────────────────────────────────────────────────────────
    log_level: str = Field(default="INFO", description="Logging level")
    log_file: Optional[str] = Field(
        default=None, description="Optional log file path"
    )

    class Config:
        """Pydantic settings config."""

        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    def ensure_directories(self) -> None:
        """Create all required directories if they don't exist."""
        dirs = [
            self.data_dir,
            self.input_dir,
            self.output_dir,
            self.images_output_dir,
            self.reports_output_dir,
        ]
        for directory in dirs:
            Path(directory).mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    """
    Get application settings singleton.
    
    Returns:
        Settings: Validated application settings.
    """
    return Settings()
