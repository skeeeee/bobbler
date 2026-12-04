"""Tests for utility functions."""

from bobbler.utils import (
    timestamp_to_string,
    parse_timestamp,
    format_duration,
    validate_timezone_offset,
    chunk_list
)


def test_timestamp_to_string():
    """Test timestamp to string conversion."""
    # 2023-11-15 07:00:00 UTC
    ts = 1700031600
    result = timestamp_to_string(ts)
    assert result == "2023-11-15 07:00:00"


def test_parse_timestamp():
    """Test string to timestamp parsing."""
    time_str = "2023-11-15 07:00:00"
    ts = parse_timestamp(time_str)
    assert ts == 1700031600


def test_parse_timestamp_invalid():
    """Test that invalid timestamp format raises ValueError."""
    try:
        parse_timestamp("invalid")
        assert False, "Should have raised ValueError"
    except ValueError:
        pass
    
    try:
        parse_timestamp("2023/11/15 06:40:00")
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_format_duration():
    """Test duration formatting."""
    assert format_duration(0) == "0:00"
    assert format_duration(59) == "0:59"
    assert format_duration(60) == "1:00"
    assert format_duration(125) == "2:05"
    assert format_duration(3661) == "61:01"


def test_validate_timezone_offset():
    """Test timezone offset validation."""
    assert validate_timezone_offset(0) is True
    assert validate_timezone_offset(8) is True
    assert validate_timezone_offset(-5) is True
    assert validate_timezone_offset(-12) is True
    assert validate_timezone_offset(14) is True
    assert validate_timezone_offset(15) is False
    assert validate_timezone_offset(-13) is False


def test_chunk_list():
    """Test list chunking."""
    items = list(range(10))
    chunks = list(chunk_list(items, 3))
    assert len(chunks) == 4
    assert chunks[0] == [0, 1, 2]
    assert chunks[1] == [3, 4, 5]
    assert chunks[2] == [6, 7, 8]
    assert chunks[3] == [9]


if __name__ == "__main__":
    test_timestamp_to_string()
    test_parse_timestamp()
    test_parse_timestamp_invalid()
    test_format_duration()
    test_validate_timezone_offset()
    test_chunk_list()
    print("All utility tests passed!")
