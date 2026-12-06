#!/usr/bin/env python3
"""Add a centered, clickable source-commit label to every non-cover PDF page."""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import fitz

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PDF = REPOSITORY_ROOT / "site" / "pdf" / "WinDev-Documentation.pdf"
REPOSITORY_URL = "https://github.com/harshn05/WinDev-Builds"
FONT_SIZE = 7.5
BASELINE_Y = 28.8
PREFIX = "Source commit: "
TEXT_COLOR = (0.396, 0.451, 0.561)  # #65738f
LINK_COLOR = (0.204, 0.271, 0.420)  # #34456b


def resolve_commit_sha(commit_sha: str | None = None) -> str:
    """Resolve a full commit SHA from an argument, environment, or local Git HEAD."""
    candidate = commit_sha or os.environ.get("WINDEV_PDF_COMMIT_SHA") or os.environ.get("GITHUB_SHA")
    if not candidate:
        try:
            candidate = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=REPOSITORY_ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError(
                "Unable to determine the PDF source commit. Run inside a Git checkout "
                "or set WINDEV_PDF_COMMIT_SHA."
            ) from exc

    candidate = candidate.strip().lower()
    if len(candidate) != 40 or any(ch not in "0123456789abcdef" for ch in candidate):
        raise ValueError(f"Expected a full 40-character Git commit SHA, got: {candidate!r}")
    return candidate


def add_commit_header(pdf_path: Path, commit_sha: str) -> int:
    """Add centered header text and a URI link to each page after the cover."""
    sha = resolve_commit_sha(commit_sha)
    url = f"{REPOSITORY_URL}/tree/{sha}"
    short_sha = sha[:7]
    prefix_width = fitz.get_text_length(PREFIX, fontname="helv", fontsize=FONT_SIZE)
    sha_width = fitz.get_text_length(short_sha, fontname="hebo", fontsize=FONT_SIZE)
    total_width = prefix_width + sha_width

    pdf_path = pdf_path.resolve()
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    document = fitz.open(pdf_path)
    if len(document) < 2:
        document.close()
        raise ValueError("Expected a cover page followed by at least one content page.")

    pages_updated = 0
    try:
        for page_number in range(1, len(document)):
            page = document[page_number]
            page_width = page.rect.width
            x_start = (page_width - total_width) / 2.0
            sha_x = x_start + prefix_width

            # Place the label in the same top running-header row as the native
            # left/right header text. This is a PDF-coordinate operation, not
            # browser CSS positioning, so page wrappers/transforms cannot shift it.
            page.insert_text(
                fitz.Point(x_start, BASELINE_Y),
                PREFIX,
                fontname="helv",
                fontsize=FONT_SIZE,
                color=TEXT_COLOR,
                overlay=True,
            )
            page.insert_text(
                fitz.Point(sha_x, BASELINE_Y),
                short_sha,
                fontname="hebo",
                fontsize=FONT_SIZE,
                color=LINK_COLOR,
                overlay=True,
            )

            underline_y = BASELINE_Y + 1.1
            page.draw_line(
                fitz.Point(sha_x, underline_y),
                fitz.Point(sha_x + sha_width, underline_y),
                color=LINK_COLOR,
                width=0.45,
                overlay=True,
            )
            link_rect = fitz.Rect(
                sha_x - 1.0,
                BASELINE_Y - FONT_SIZE - 1.0,
                sha_x + sha_width + 1.0,
                BASELINE_Y + 2.0,
            )
            page.insert_link({"kind": fitz.LINK_URI, "from": link_rect, "uri": url})
            pages_updated += 1

        with tempfile.NamedTemporaryFile(
            prefix=f"{pdf_path.stem}.", suffix=".tmp.pdf", dir=pdf_path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
        document.save(temporary_path, garbage=4, deflate=True)
    finally:
        document.close()

    os.replace(temporary_path, pdf_path)
    return pages_updated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF, help="PDF to post-process")
    parser.add_argument("--commit-sha", help="Full 40-character source commit SHA")
    args = parser.parse_args(argv)

    sha = resolve_commit_sha(args.commit_sha)
    pages_updated = add_commit_header(args.pdf, sha)
    print(f"Added centered source commit {sha[:7]} to {pages_updated} PDF pages.")
    print(f"Commit URL: {REPOSITORY_URL}/tree/{sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
