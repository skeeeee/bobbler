"""Tests for config module."""

import tempfile
from pathlib import Path

from bobbler.config import Config


def test_config_no_file():
    """Test config when no file exists."""
    # Use a non-existent config path
    original_path = Config.CONFIG_PATH
    Config.CONFIG_PATH = Path("/tmp/nonexistent_config_test.cfg")
    
    try:
        config = Config()
        assert config.get_username() is None
        assert config.get_password() is None
        assert config.get_tz_offset() == 0
        assert config.has_credentials() is False
    finally:
        Config.CONFIG_PATH = original_path


def test_save_and_load_credentials():
    """Test saving and loading credentials."""
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.cfg') as f:
        cfg_path = Path(f.name)
    
    original_path = Config.CONFIG_PATH
    Config.CONFIG_PATH = cfg_path
    
    try:
        # Save credentials
        config = Config()
        config.save_credentials("testuser", "testpass", 8)
        
        # Load in new instance
        config2 = Config()
        assert config2.get_username() == "testuser"
        assert config2.get_password() == "testpass"
        assert config2.get_tz_offset() == 8
        assert config2.has_credentials() is True
        
        # Check file permissions (Unix-like systems only)
        # Windows has different permission model, skip check there
        import platform
        if platform.system() != "Windows":
            mode = cfg_path.stat().st_mode & 0o777
            assert mode == 0o600, f"Expected 0o600, got {oct(mode)}"
    finally:
        Config.CONFIG_PATH = original_path
        cfg_path.unlink()


def test_invalid_tz_defaults_to_zero():
    """Test that invalid TZ offset defaults to 0."""
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.cfg') as f:
        f.write("[lastfm]\nusername = test\npassword = test\ntz_offset = invalid\n")
        cfg_path = Path(f.name)
    
    original_path = Config.CONFIG_PATH
    Config.CONFIG_PATH = cfg_path
    
    try:
        config = Config()
        assert config.get_tz_offset() == 0
    finally:
        Config.CONFIG_PATH = original_path
        cfg_path.unlink()


if __name__ == "__main__":
    test_config_no_file()
    test_save_and_load_credentials()
    test_invalid_tz_defaults_to_zero()
    print("All config tests passed!")
