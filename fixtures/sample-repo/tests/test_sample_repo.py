from sample_repo import add, divide, multiply, subtract, summarize_records


def test_arithmetic() -> None:
    assert add(2, 3) == 5
    assert subtract(10, 4) == 6
    assert multiply(3, 4) == 12
    assert divide(8, 2) == 4


def test_divide_by_zero() -> None:
    try:
        divide(1, 0)
    except ValueError as exc:
        assert "zero" in str(exc).lower()
    else:
        raise AssertionError("Expected ValueError")


def test_summarize_records() -> None:
    result = summarize_records([{"amount": 10.0}, {"amount": 5.5}])
    assert result == {"count": 2.0, "total": 15.5}
