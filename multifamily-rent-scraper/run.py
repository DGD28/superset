#!/usr/bin/env python3
"""CLI entry point for the Multifamily Rent Scraper Agent.

Usage:
    # Interactive mode — prompts for URLs:
    python run.py

    # Command-line mode:
    python run.py --subject "https://property.com" \\
                  --comp "https://comp1.com" \\
                  --comp "https://comp2.com" \\
                  --output report

    # From a JSON input file:
    python run.py --input properties.json --output report

    # JSON input file format:
    {
        "subject": "https://subject-property.com",
        "comparables": [
            "https://comp1.com",
            "https://comp2.com"
        ]
    }

Environment:
    ANTHROPIC_API_KEY  — Required. Your Anthropic API key.

Outputs (when --output is specified):
    {output}.txt   — Human-readable summary report
    {output}.csv   — Spreadsheet-friendly flat data
    {output}.json  — Full structured data
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from rent_scraper.agent import run_rent_survey
from rent_scraper.report import to_csv, to_json, to_summary_text


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Multifamily Rent Scraper Agent — scrapes property websites "
        "and compiles rent data using Claude AI.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--subject",
        help="URL of the subject property",
    )
    parser.add_argument(
        "--comp",
        action="append",
        default=[],
        dest="comps",
        help="URL of a comparable property (can be repeated)",
    )
    parser.add_argument(
        "--input",
        dest="input_file",
        help="JSON file with subject and comparable URLs",
    )
    parser.add_argument(
        "--output",
        dest="output_prefix",
        help="Output file prefix (generates .txt, .csv, .json)",
    )
    parser.add_argument(
        "--model",
        default="claude-sonnet-4-20250514",
        help="Claude model to use (default: claude-sonnet-4-20250514)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=3,
        help="Max concurrent scraping threads (default: 3)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()

    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # Gather URLs
    subject_url = args.subject
    comparable_urls = list(args.comps)

    # Load from input file if provided
    if args.input_file:
        with open(args.input_file) as f:
            data = json.load(f)
        subject_url = subject_url or data.get("subject")
        comparable_urls = comparable_urls or data.get("comparables", [])

    # Interactive mode if no URLs provided
    if not subject_url:
        subject_url, comparable_urls = _interactive_input()

    if not subject_url:
        print("Error: No subject property URL provided.", file=sys.stderr)
        sys.exit(1)

    print(f"\nSubject property:  {subject_url}")
    print(f"Comparables:       {len(comparable_urls)}")
    for i, url in enumerate(comparable_urls, 1):
        print(f"  {i}. {url}")
    print()

    # Run the survey
    print("Scraping property websites and extracting rent data...")
    print("(This may take 30-60 seconds per property)\n")

    survey = run_rent_survey(
        subject_url=subject_url,
        comparable_urls=comparable_urls,
        model=args.model,
        max_workers=args.workers,
    )

    # Generate reports
    summary = to_summary_text(survey)
    print(summary)

    # Save to files if output prefix specified
    if args.output_prefix:
        prefix = args.output_prefix

        txt_path = f"{prefix}.txt"
        with open(txt_path, "w") as f:
            f.write(summary)
        print(f"\nSaved summary report: {txt_path}")

        csv_path = f"{prefix}.csv"
        with open(csv_path, "w", newline="") as f:
            f.write(to_csv(survey))
        print(f"Saved CSV data:       {csv_path}")

        json_path = f"{prefix}.json"
        with open(json_path, "w") as f:
            f.write(to_json(survey))
        print(f"Saved JSON data:      {json_path}")
    else:
        print("\nTip: Use --output <prefix> to save reports to files.")

    # Report any errors
    errors = [p for p in survey.all_properties if p.scrape_error]
    if errors:
        print(f"\n⚠ {len(errors)} property(ies) had scraping errors:")
        for p in errors:
            print(f"  - {p.url}: {p.scrape_error}")


def _interactive_input() -> tuple[str, list[str]]:
    """Prompt the user for property URLs interactively."""
    print("=" * 50)
    print("  Multifamily Rent Scraper Agent")
    print("=" * 50)
    print()

    subject = input("Enter subject property URL: ").strip()
    if not subject:
        return "", []

    print("\nEnter comparable property URLs (one per line).")
    print("Press Enter on an empty line when done.\n")

    comps: list[str] = []
    while True:
        url = input(f"  Comparable #{len(comps) + 1} URL (or Enter to finish): ").strip()
        if not url:
            break
        comps.append(url)

    return subject, comps


if __name__ == "__main__":
    main()
