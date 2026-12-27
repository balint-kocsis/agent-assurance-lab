"""Executable example of one identity rule with fixed, invented observations."""

from datetime import datetime
from re import fullmatch


def identity(expected: str, observed: str | None) -> str:
    """Compare two complete SHA-256 representations, preserving missing evidence."""
    if not fullmatch(r"[a-fA-F0-9]{64}", expected):
        raise ValueError("Invalid reference digest")
    if observed is None:
        return "UNKNOWN"
    if not fullmatch(r"[a-fA-F0-9]{64}", observed):
        raise ValueError("Invalid observed digest")
    return "MATCH" if expected.lower() == observed.lower() else "DIFFERENT"


def main() -> None:
    reference = "ab" * 32
    action = datetime.fromisoformat("2026-03-05T10:04:12Z")
    start = datetime.fromisoformat("2026-03-05T10:05:00Z")
    if (start - action).total_seconds() != 48:
        raise ValueError("The worked example requires a later observation")
    cases = (
        ("A", "Observation", reference, "MATCH"),
        ("B", "Observation", "cd" * 32, "DIFFERENT"),
        ("C", "Observation", None, "UNKNOWN"),
        ("D", "Renamed observation", reference, "MATCH"),
    )
    for variant, label, digest, expected in cases:
        finding = identity(reference, digest)
        if finding != expected:
            raise ValueError(f"Unexpected result for {variant}")
        print(f"{variant}  {finding:9}  AFTER  {label}")


if __name__ == "__main__":
    main()
