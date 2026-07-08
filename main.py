"""
main.py — Production CLI entry point for DDR AI Generation System.

Usage:
    python main.py \\
        --inspection "Sample Report.pdf" \\
        --thermal "Thermal Images.pdf" \\
        --output output/ \\
        [--debug] \\
        [--json] \\
        [--no-llm] \\
        [--provider openai|anthropic] \\
        [--docx] \
        [--pdf] \
        [--quality-report] \
        [--appendix] \
        [--no-images] \
        [--log-level DEBUG|INFO|WARNING|ERROR]

Flags:
    --debug     Enable DEBUG logging (extremely verbose)
    --json      Save intermediate JSON outputs to data/output/debug/
    --no-llm    Skip LLM API calls; use rule-based fallback only

Examples:
    # Standard run with OpenAI:
    python main.py -i data/input/inspection.pdf -t data/input/thermal.pdf

    # Debug run with JSON output, no LLM:
    python main.py -i report.pdf -t thermal.pdf --debug --json --no-llm

    # Custom output name + Anthropic:
    python main.py -i report.pdf -t thermal.pdf -o MyDDR --provider anthropic
"""

import argparse
import sys
import time
from pathlib import Path

from config.settings import get_settings
from app.pipeline import DDRPipeline


def parse_args() -> argparse.Namespace:
    """
    Parse command-line arguments.

    Returns:
        argparse.Namespace: Parsed arguments.
    """
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description=(
            "UrbanRoof DDR AI — Automated Detailed Diagnostic Report Generator\n\n"
            "Reads Inspection Report PDF + Thermal Report PDF and generates\n"
            "a professional DDR report with AI-powered analysis."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --inspection data/input/inspection.pdf --thermal data/input/thermal.pdf
  python main.py -i report.pdf -t thermal.pdf --output MyReport --debug --json
  python main.py -i report.pdf -t thermal.pdf --no-llm --provider anthropic
        """,
    )

    # Required inputs
    parser.add_argument(
        "--inspection", "-i",
        required=True,
        metavar="PDF",
        help="Path to the Inspection Report PDF",
    )
    parser.add_argument(
        "--thermal", "-t",
        required=True,
        metavar="PDF",
        help="Path to the Thermal Report PDF",
    )

    # Optional output
    parser.add_argument(
        "--output", "-o",
        default=None,
        metavar="NAME",
        help=(
            "Output filename without extension. "
            "Defaults to DDR_YYYYMMDD_HHMMSS. "
            "Saved to data/output/reports/"
        ),
    )

    # LLM settings
    parser.add_argument(
        "--provider", "-p",
        choices=["openai", "anthropic"],
        default=None,
        help="LLM provider (overrides LLM_PROVIDER env var)",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        default=False,
        help="Skip all LLM API calls. Use rule-based analysis only.",
    )

    # Logging
    parser.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Enable DEBUG logging (very verbose)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        help="Set logging level (overridden by --debug)",
    )

    # JSON output
    parser.add_argument(
        "--json",
        action="store_true",
        default=False,
        help=(
            "Save intermediate JSON outputs to data/output/debug/: "
            "inspection.json, thermal.json, merged.json, conflicts.json, "
            "images.json, ddr_report.json"
        ),
    )

    # Output Formats & Quality
    parser.add_argument("--docx", action="store_true", default=True, help="Generate DOCX (Default)")
    parser.add_argument("--pdf", action="store_true", default=False, help="Generate PDF alongside DOCX")
    parser.add_argument("--quality-report", action="store_true", default=False, help="Generate report_metadata.json with quality score")
    
    # Specifics
    parser.add_argument("--appendix", action="store_true", default=False, help="Generate appendix section only")
    parser.add_argument("--no-images", action="store_true", default=False, help="Skip embedding images in the report")

    return parser.parse_args()


def validate_inputs(inspection_path: Path, thermal_path: Path) -> bool:
    """
    Validate that input PDF files exist and are PDFs.

    Args:
        inspection_path: Path to inspection PDF.
        thermal_path: Path to thermal PDF.

    Returns:
        bool: True if valid. Prints errors to stderr and returns False otherwise.
    """
    valid = True

    for label, path in [("Inspection", inspection_path), ("Thermal", thermal_path)]:
        if not path.exists():
            print(f"ERROR: {label} PDF not found: {path}", file=sys.stderr)
            valid = False
        elif not path.is_file():
            print(f"ERROR: {label} path is not a file: {path}", file=sys.stderr)
            valid = False
        elif path.suffix.lower() != ".pdf":
            print(
                f"ERROR: {label} file does not have .pdf extension: {path}",
                file=sys.stderr,
            )
            valid = False
        elif path.stat().st_size == 0:
            print(f"ERROR: {label} PDF is empty (0 bytes): {path}", file=sys.stderr)
            valid = False

    return valid


def print_result_summary(result, show_json_paths: bool = False) -> None:
    """
    Print a formatted result summary to stdout.

    Args:
        result: PipelineResult object.
        show_json_paths: Whether to print JSON debug file paths.
    """
    print()
    print("=" * 70)

    if result.success:
        print("[SUCCESS] DDR GENERATION SUCCESSFUL")
        print(f"   Report ID       : {result.ddr_report.report_id}")
        print(f"   Output DOCX     : {result.output_path}")
        if result.pdf_path:
            print(f"   Output PDF      : {result.pdf_path}")
        if result.metadata_path:
            print(f"   Metadata        : {result.metadata_path}")
        print(f"   Duration        : {result.duration_seconds:.2f}s")

        if result.ddr_report.conflict_report:
            cr = result.ddr_report.conflict_report
            print(f"   Data Quality    : {cr.data_quality_score:.1f}/100")
            print(f"   Conflicts Found : {cr.total_conflicts}")

        if result.ddr_report.section_2_area_observations:
            print(
                f"   Areas Analyzed  : "
                f"{len(result.ddr_report.section_2_area_observations)}"
            )

        if show_json_paths and result.intermediate_json_paths:
            print()
            print("   Debug JSON Files:")
            for key, path in result.intermediate_json_paths.items():
                print(f"     [{key}] {path}")

    else:
        print("[FAILED] DDR GENERATION FAILED")
        print(f"   Error           : {result.error_message}")
        print(f"   Duration        : {result.duration_seconds:.2f}s")

    print("=" * 70)


def main() -> int:
    """
    Main entry point.

    Returns:
        int: Exit code (0 = success, 1 = error).
    """
    args = parse_args()

    # Load configuration
    settings = get_settings()

    # Apply CLI overrides
    if args.provider:
        settings.llm_provider = args.provider

    if args.debug:
        settings.log_level = "DEBUG"
    elif args.log_level:
        settings.log_level = args.log_level

    # Validate input files
    inspection_path = Path(args.inspection)
    thermal_path = Path(args.thermal)

    if not validate_inputs(inspection_path, thermal_path):
        return 1

    # Initialize and run pipeline
    try:
        pipeline = DDRPipeline(
            settings=settings,
            save_json=args.json,
            no_llm=args.no_llm,
        )

        result = pipeline.run(
            inspection_pdf=str(inspection_path),
            thermal_pdf=str(thermal_path),
            output_filename=args.output,
            generate_pdf=args.pdf,
            quality_report=args.quality_report,
            appendix_only=args.appendix,
            no_images=args.no_images,
        )

        print_result_summary(result, show_json_paths=args.json)

        return 0 if result.success else 1

    except KeyboardInterrupt:
        print("\n\nInterrupted by user.", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"\n[FATAL ERROR]: {exc}", file=sys.stderr)
        if args.debug:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
