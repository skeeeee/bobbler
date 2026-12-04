"""Utility functions for bobbler."""

from datetime import datetime, timezone


def timestamp_to_string(timestamp: int) -> str:
    """Convert Unix timestamp to readable UTC string."""
    dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def parse_timestamp(time_string: str) -> int:
    """
    Parse a time string to Unix timestamp.
    
    Expected format: YYYY-MM-DD HH:MM:SS
    Returns timestamp in UTC.
    
    Raises ValueError if format is invalid.
    """
    dt = datetime.strptime(time_string.strip(), "%Y-%m-%d %H:%M:%S")
    dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def format_duration(seconds: int) -> str:
    """Format duration in seconds as MM:SS."""
    return f"{seconds // 60}:{seconds % 60:02d}"


def validate_timezone_offset(tz_offset: int) -> bool:
    """Check if timezone offset is within valid range."""
    return -12 <= tz_offset <= 14


def chunk_list(items: list, chunk_size: int):
    """Split a list into chunks of specified size."""
    for i in range(0, len(items), chunk_size):
        yield items[i:i + chunk_size]
