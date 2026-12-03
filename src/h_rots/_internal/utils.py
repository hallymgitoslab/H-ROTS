"""Text normalization and lexical classification helpers."""

import re


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _clean_multiline_lines(text: str) -> list[str]:
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in raw.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            lines.append(line)
    return lines


def _clean_multiline_text(text: str) -> str:
    return "\n".join(_clean_multiline_lines(text))


def _clean_header_text(text: str) -> str:
    return _clean_text(text).strip(".")


def _norm_compare(text) -> str:
    return re.sub(r"\s+", "", str(text or "").strip().lower())


def _td_numeric_text(value: str) -> bool:
    """Recognize displayed numeric values, not arbitrary text or identifiers."""
    value = value.strip().replace("\u2212", "-")
    return bool(re.fullmatch(
        r"(?:[<>≤≥~]\s*)?[+-]?\s*[$€£¥]?\s*(?:\d[\d,]*(?:\.\d+)?|\.\d+)\s*%?",
        value,
    ))


def _td_period_text(value: str) -> bool:
    return bool(re.fullmatch(
        r"(?i)(?:(?:FY|CY)\s*)?(?:18|19|20|21)\d{2}(?:\s*[-–/]\s*\d{2,4})?"
        r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?"
        r"(?:\s*[-–−/]\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?)?"
        r"(?:\s+\d{2,4})?|Q[1-4](?:\s+\d{4})?",
        value.strip(),
    ))


def _td_unit_text(value: str) -> bool:
    value = value.strip().casefold().strip("()")
    return bool(re.fullmatch(
        r"(?:(?:thousand|million|billion|trillion|in)\s+)*"
        r"(?:dollars?|usd|euros?|pounds?|percent(?:age)?|per cent|%|"
        r"(?:metric\s+)?ton(?:ne)?s?|kilograms?|kg|kiloliters?|liters?|"
        r"units?|number|count|people|persons|\$)(?:\s+in\s+(?:thousands|millions|billions))?",
        value,
    ))
