"""Shared configuration and Indian Rupee (INR) formatting helpers."""

from __future__ import annotations

# Fixed assumed conversion rate from source USD charges to Indian Rupees (INR).
USD_TO_INR: float = 95.0


def format_indian_number(value: float, decimals: int = 0) -> str:
    """Format a number using Indian digit grouping (e.g. 1,32,17,431)."""
    sign = "-" if value < 0 else ""
    abs_val = abs(float(value))
    if decimals > 0:
        formatted = f"{abs_val:.{decimals}f}"
        int_part, dec_part = formatted.split(".")
        suffix = f".{dec_part}"
    else:
        int_part = str(int(round(abs_val)))
        suffix = ""

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        grouped = ",".join(reversed(groups)) + "," + last3

    return f"{sign}{grouped}{suffix}"


def format_inr(value: float, decimals: int = 0) -> str:
    """Format an amount in Indian Rupees with the ₹ symbol and Indian grouping."""
    return f"₹{format_indian_number(value, decimals=decimals)}"


def format_inr_short(value: float) -> str:
    """Return lakh/crore phrasing for large rupee totals (e.g. ₹1.32 crore, ₹64.89 lakh)."""
    sign = "-" if value < 0 else ""
    abs_val = abs(float(value))
    if abs_val >= 1e7:
        return f"{sign}₹{abs_val / 1e7:.2f} crore"
    if abs_val >= 1e5:
        return f"{sign}₹{abs_val / 1e5:.2f} lakh"
    return format_inr(value, decimals=0)


def format_inr_with_scale(value: float, decimals: int = 0) -> str:
    """Return exact rupee grouping plus lakh/crore shorthand for totals >= ₹1 lakh."""
    exact = format_inr(value, decimals=decimals)
    if abs(float(value)) >= 1e5:
        return f"{exact} ({format_inr_short(value)})"
    return exact
