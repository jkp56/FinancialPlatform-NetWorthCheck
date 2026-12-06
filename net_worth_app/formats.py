from __future__ import annotations

from datetime import date, datetime


def _format_number(value: float, decimals: int = 2) -> str:
    rounded = round(abs(value), decimals)
    integer_part = int(rounded)
    fraction = int(round((rounded - integer_part) * (10**decimals)))
    if fraction >= 10**decimals:
        integer_part += 1
        fraction = 0
    integer_text = f"{integer_part:,}".replace(",", ".")
    fraction_text = f"{fraction:0{decimals}d}"
    sign = "-" if value < 0 else ""
    return f"{sign}{integer_text},{fraction_text}"


def money(value: float) -> str:
    return f"€ {_format_number(value)}"


def amount_input(value: float) -> str:
    return _format_number(value)


def percent(value: float) -> str:
    return f"{value:.1%}".replace(".", ",")


def parse_amount(value: str) -> float:
    text = value.strip().replace("€", "").replace(" ", "").replace("\u00a0", "")
    if not text:
        return 0.0
    is_negative = False
    if text.startswith("(") and text.endswith(")"):
        is_negative = True
        text = text[1:-1]
    elif text.startswith("-"):
        is_negative = True
        text = text[1:]
    elif text.endswith("-"):
        is_negative = True
        text = text[:-1]
    if text.count(",") > 1:
        raise ValueError(f"Ongeldig bedrag: {value}")
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif "." in text:
        parts = text.split(".")
        if len(parts[-1]) == 3 and all(part.isdigit() for part in parts):
            text = "".join(parts)
    try:
        result = float(text)
    except ValueError as exc:
        raise ValueError(f"Ongeldig bedrag: {value}") from exc
    return -result if is_negative else result


def _parse_date_parts(text: str) -> date:
    normalized = text.strip()
    for separator in (".", "/", "-"):
        normalized = normalized.replace(separator, "-")
    parts = [part.strip() for part in normalized.split("-") if part.strip()]
    if len(parts) != 3:
        raise ValueError("invalid")

    if len(parts[0]) == 4:
        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
    elif len(parts[2]) == 4:
        day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
    elif len(parts[2]) == 2:
        day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
        year += 2000 if year < 70 else 1900
    else:
        raise ValueError("invalid")

    return date(year, month, day)


def format_date(value: str | date | datetime) -> str:
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    else:
        parsed = _parse_date_parts(value)
    return parsed.strftime("%d-%m-%Y")


def date_input(value: str | date | None = None) -> str:
    if value is None:
        return format_date(date.today())
    return format_date(value)


MONTH_NAMES = (
    "januari", "februari", "maart", "april", "mei", "juni",
    "juli", "augustus", "september", "oktober", "november", "december",
)


def period_label(period: str, key: str) -> str:
    """Leesbaar label voor een periodesleutel ('2026-06-17', '2026-06' of '2026')."""
    if period == "maand":
        year, month = key.split("-")
        return f"{MONTH_NAMES[int(month) - 1]} {year}"
    if period == "jaar":
        return key
    return format_date(key)


def parse_entry_date(value: str) -> str:
    text = value.strip()
    if not text:
        raise ValueError("Datum is verplicht in formaat dd-mm-jjjj, bijvoorbeeld 17-06-2026.")
    try:
        return _parse_date_parts(text).isoformat()
    except ValueError as exc:
        raise ValueError("Datum is verplicht in formaat dd-mm-jjjj, bijvoorbeeld 17-06-2026.") from exc
