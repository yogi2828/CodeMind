"""Core arithmetic and reporting helpers for sample-repo."""

from __future__ import annotations


def add(a: float, b: float) -> float:
    """Return the sum of two numbers."""
    return a + b


def subtract(a: float, b: float) -> float:
    """Return the difference of two numbers."""
    return a - b


def multiply(a: float, b: float) -> float:
    """Return the product of two numbers."""
    return a * b


def divide(a: float, b: float) -> float:
    """Divide a by b, raising ValueError on zero division."""
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b


def summarize_records(records: list[dict[str, float]]) -> dict[str, float]:
    """Return count and total of 'amount' values."""
    total = sum(float(item.get("amount", 0.0)) for item in records)
    return {"count": float(len(records)), "total": total}
