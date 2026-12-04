"""Configuration management for bobbler."""

import configparser
import getpass
from pathlib import Path
from typing import Optional


class Config:
    """Manages bobbler configuration and credentials."""
    
    CONFIG_PATH = Path.home() / ".bobbler.cfg"
    
    # NOTE: These are public API keys from Last.fm for mobile applications.
    # They are meant to be in the client. The secret is used for signing only.
    LFM_API_KEY = "28c0154f421917604411cfa95131a21d"
    LFM_API_SECRET = "9ae5f35e884187c50cb315d550b183bc"
    
    def __init__(self):
        self._cfg = configparser.ConfigParser()
        if self.CONFIG_PATH.exists():
            self._cfg.read(self.CONFIG_PATH)
    
    def get_username(self) -> Optional[str]:
        """Get saved Last.fm username."""
        if "lastfm" in self._cfg:
            return self._cfg["lastfm"].get("username")
        return None
    
    def get_password(self) -> Optional[str]:
        """Get saved Last.fm password."""
        if "lastfm" in self._cfg:
            return self._cfg["lastfm"].get("password")
        return None
    
    def get_tz_offset(self) -> int:
        """Get default timezone offset."""
        if "lastfm" in self._cfg:
            tz = self._cfg["lastfm"].get("tz_offset", "0")
            try:
                return int(tz)
            except ValueError:
                return 0
        return 0
    
    def save_credentials(self, username: str, password: str, tz_offset: int = 0):
        """Save credentials to config file."""
        if "lastfm" not in self._cfg:
            self._cfg["lastfm"] = {}
        self._cfg["lastfm"]["username"] = username
        self._cfg["lastfm"]["password"] = password
        self._cfg["lastfm"]["tz_offset"] = str(tz_offset)
        
        with open(self.CONFIG_PATH, "w") as f:
            self._cfg.write(f)
        self.CONFIG_PATH.chmod(0o600)
    
    def has_credentials(self) -> bool:
        """Check if valid credentials are saved."""
        return bool(self.get_username() and self.get_password())
    
    def prompt_and_save(self):
        """Interactively prompt for credentials and save them."""
        print("No saved credentials found. Let's set them up.\n")
        username = input("Last.fm username: ").strip()
        password = getpass.getpass("Last.fm password: ")
        tz_input = input("Default TZ offset (e.g. 8 for UTC+8, 0 for none) [0]: ").strip()
        
        try:
            tz_offset = int(tz_input) if tz_input.lstrip("-").isdigit() else 0
        except ValueError:
            tz_offset = 0
        
        self.save_credentials(username, password, tz_offset)
        print(f"Credentials saved to {self.CONFIG_PATH}. You won't be asked again.\n")
