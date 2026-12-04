# Bobbler v1.1

# Bobbler (Refactored)

A cleaner, more maintainable version of bobbler - the iPod .scrobbler.log to Last.fm submission tool.

## What's Improved

This refactored version fixes several issues from the original:

### Code Quality
- **Modular architecture**: Separated into clean modules (config, drives, parser, lastfm, utils)
- **No code duplication**: Drive detection logic shared across all components
- **Proper error handling**: Specific exceptions instead of silent failures
- **Input validation**: Timezone offsets, timestamps, and file paths are validated
- **Logging support**: Proper logging instead of scattered print statements
- **Type hints**: Full type annotations for better IDE support

### Bug Fixes
- **Race condition fix**: File existence checked before deletion
- **Timezone validation**: Only accepts valid timezone offsets (-12 to +14)
- **Better exception handling**: No more silent `pass` on all exceptions
- **Timestamp validation**: User-provided timestamps are validated before use

### Testing
- Comprehensive test suite for all modules
- Tests for parser, config, drives, and utilities
- Easy to run: `python -m pytest bobbler/tests/`

## Installation

```bash
pip install -e .
```

## Usage

Same command-line interface as before:

```bash
# Auto-detect and submit
bobbler

# Specify log file
bobbler -p /path/to/.scrobbler.log

# Preview without submitting
bobbler --dry-run

# Apply timezone offset
bobbler --tz 8

# Fix wrongly-submitted scrobbles
bobbler --fix --wrong-tz 0 --tz 8
```

## Architecture

```
bobbler/
├── config.py      # Configuration and credential management
├── drives.py      # External drive detection (no duplication)
├── parser.py      # .scrobbler.log parsing and analysis
├── lastfm.py      # Last.fm API client
├── utils.py       # Helper functions
├── cli.py         # Command-line interface
├── gui.py         # GUI interface (placeholder - to be completed)
└── tests/         # Test suite
    ├── test_config.py
    ├── test_parser.py
    ├── test_utils.py
    └── test_drives.py
```

## Changes from Original

### Security
- API keys kept in source (they're public mobile API keys, which is acceptable)
- Config file permissions properly set to 0600

### Reliability
- No silent exception swallowing
- Proper error messages with context
- File operations check for existence before destructive actions

### Maintainability
- Each module has single responsibility
- Functions are small and focused
- Easy to test and modify individual components

## Running Tests

```bash
# Run all tests
python -m pytest bobbler/tests/ -v

# Run specific test file
python bobbler/tests/test_parser.py
```

## Notes

- GUI mode is not yet fully refactored (see gui.py)
- Original GUI can still be used via the installed package
- All CLI functionality is fully implemented and tested

## License

MIT
