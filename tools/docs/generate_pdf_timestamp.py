#!/usr/bin/env python3
"""Generate the transient PDF footer stylesheet with the current IST build time."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_FILE = Path(__file__).resolve().with_name("pdf-build.css")
IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def generate_timestamp_css(now: datetime | None = None) -> str:
    """Return CSS containing a build timestamp, formatted in Indian Standard Time."""
    current = now if now is not None else datetime.now(IST)
    if current.tzinfo is None:
        current = current.replace(tzinfo=IST)
    else:
        current = current.astimezone(IST)
    timestamp = current.strftime("%d %B %Y, %H:%M IST")
    return (
        "/* Generated automatically for this PDF build. Do not edit or commit. */\n"
        "@page {\n"
        "  @bottom-center {\n"
        f'    content: "Build: {timestamp}";\n'
        "    color: #65738f;\n"
        "    font-size: 7.5pt;\n"
        '    font-family: "DejaVu Sans", Arial, sans-serif;\n'
        "  }\n"
        "}\n"
    )


def main() -> int:
    OUTPUT_FILE.write_text(generate_timestamp_css(), encoding="utf-8", newline="\n")
    print(f"Generated PDF build timestamp stylesheet: {OUTPUT_FILE.relative_to(REPOSITORY_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
