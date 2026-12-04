"""
Bobbler - iPod .scrobbler.log to Last.fm submission tool

A refactored and improved version of bobbler with:
- Clean separation of concerns
- Proper error handling and logging
- Input validation
- Comprehensive test coverage
- No duplicated code
"""

from .config import Config
from .drives import find_external_drives, find_scrobbler_logs, find_single_log
from .lastfm import LastFmClient, LastFmError, create_client
from .parser import Scrobble, parse_log, write_log
from .utils import timestamp_to_string, parse_timestamp, format_duration

__version__ = "1.0.1"
__all__ = [
    "Config",
    "find_external_drives",
    "find_scrobbler_logs",
    "find_single_log",
    "LastFmClient",
    "LastFmError",
    "create_client",
    "Scrobble",
    "parse_log",
    "write_log",
    "timestamp_to_string",
    "parse_timestamp",
    "format_duration",
]
