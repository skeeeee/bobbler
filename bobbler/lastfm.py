"""Last.fm API client for bobbler."""

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from .config import Config


LFM_API_URL = "https://ws.audioscrobbler.com/2.0/"


class LastFmError(Exception):
    """Last.fm API error."""
    
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"Error {code}: {message}")


class LastFmClient:
    """Client for Last.fm API interactions."""
    
    # Error codes that are expected/ignorable during submission
    IGNORED_CODES = {
        "1": "Artist filtered",
        "2": "Track filtered",
        "3": "Timestamp too old (>2 weeks)",
        "4": "Timestamp too new",
        "5": "Daily scrobble limit exceeded",
    }
    
    def __init__(self, api_key: str, api_secret: str):
        self.api_key = api_key
        self.api_secret = api_secret
    
    @staticmethod
    def _md5(text: str) -> str:
        """Compute MD5 hash of text."""
        return hashlib.md5(text.encode("utf-8")).hexdigest()
    
    def _build_signature(self, params: dict) -> str:
        """Build API signature for authentication."""
        keys = sorted(k for k in params if k != "format")
        raw = "".join(k + str(params[k]) for k in keys) + self.api_secret
        return self._md5(raw)
    
    def _post(self, params: dict) -> dict:
        """Make a POST request to Last.fm API."""
        params["api_sig"] = self._build_signature(params)
        params["format"] = "json"
        
        body = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(
            LFM_API_URL,
            data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "bobbler/1.0"
            },
            method="POST"
        )
        
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            try:
                return json.loads(body)
            except Exception:
                raise RuntimeError(f"HTTP {e.code}: {body}")
    
    def get_session(self, username: str, password: str) -> str:
        """
        Authenticate with Last.fm and get a session key.
        
        Raises LastFmError on authentication failure.
        """
        data = self._post({
            "method": "auth.getMobileSession",
            "api_key": self.api_key,
            "username": username,
            "password": password,
        })
        
        if "error" in data:
            raise LastFmError(data["error"], data["message"])
        
        return data["session"]["key"]
    
    def submit_batch(
        self,
        scrobbles: list[dict],
        session_key: str,
        tz_offset: int = 0
    ) -> tuple[int, int, list[str]]:
        """
        Submit a batch of scrobbles to Last.fm.
        
        Args:
            scrobbles: List of dicts with keys: artist, track, album, timestamp, duration
            session_key: Last.fm session key
            tz_offset: Hours to subtract from timestamps before submission
        
        Returns:
            (accepted_count, ignored_count, error_messages)
        """
        params = {
            "method": "track.scrobble",
            "api_key": self.api_key,
            "sk": session_key
        }
        
        for j, scrobble in enumerate(scrobbles):
            params[f"artist[{j}]"] = scrobble["artist"]
            params[f"track[{j}]"] = scrobble["track"]
            params[f"album[{j}]"] = scrobble["album"]
            params[f"timestamp[{j}]"] = scrobble["timestamp"] - tz_offset * 3600
            params[f"duration[{j}]"] = scrobble["duration"]
        
        data = self._post(params)
        
        if "error" in data:
            return 0, len(scrobbles), [f"API Error {data['error']}: {data['message']}"]
        
        attr = data.get("scrobbles", {}).get("@attr", {})
        accepted = int(attr.get("accepted", 0))
        ignored = int(attr.get("ignored", 0))
        
        errors = []
        scrobble_list = data.get("scrobbles", {}).get("scrobble", [])
        if isinstance(scrobble_list, dict):
            scrobble_list = [scrobble_list]
        
        for s in scrobble_list:
            code = str(s.get("ignoredMessage", {}).get("code", "0"))
            if code != "0":
                artist = s.get("artist", {}).get("#text", "?")
                track = s.get("track", {}).get("#text", "?")
                reason = self.IGNORED_CODES.get(code, f"Ignored (code {code})")
                errors.append(f"  {artist[:25]:<25} — {track[:30]:<30}: {reason}")
        
        return accepted, ignored, errors
    
    def fetch_recent_tracks(
        self,
        username: str,
        session_key: str,
        from_ts: int,
        to_ts: int
    ) -> list[dict]:
        """
        Fetch user's recent tracks from Last.fm.
        
        Returns list of dicts with keys: artist, track, album, timestamp
        """
        results = []
        page = 1
        
        while True:
            data = self._post({
                "method": "user.getRecentTracks",
                "api_key": self.api_key,
                "sk": session_key,
                "user": username,
                "from": from_ts,
                "to": to_ts,
                "limit": 200,
                "page": page,
            })
            
            if "error" in data:
                raise LastFmError(data["error"], data["message"])
            
            tracks = data.get("recenttracks", {}).get("track", [])
            if isinstance(tracks, dict):
                tracks = [tracks]
            
            attr = data.get("recenttracks", {}).get("@attr", {})
            total_pages = int(attr.get("totalPages", 1))
            
            for t in tracks:
                # Skip "now playing" entries
                if t.get("@attr", {}).get("nowplaying"):
                    continue
                
                ts_str = t.get("date", {}).get("uts")
                if not ts_str:
                    continue
                
                results.append({
                    "artist": t.get("artist", {}).get("#text", ""),
                    "track": t.get("name", ""),
                    "album": t.get("album", {}).get("#text", ""),
                    "timestamp": int(ts_str),
                })
            
            if page >= total_pages:
                break
            
            page += 1
            time.sleep(0.25)  # Rate limiting
        
        return results
    
    def delete_scrobble(
        self,
        artist: str,
        track: str,
        timestamp: int,
        session_key: str
    ) -> bool:
        """Delete a single scrobble from Last.fm."""
        data = self._post({
            "method": "library.removeScrobble",
            "api_key": self.api_key,
            "sk": session_key,
            "artist": artist,
            "track": track,
            "timestamp": timestamp,
        })
        
        return "error" not in data


def create_client() -> LastFmClient:
    """Create a Last.fm client with bobbler's API credentials."""
    config = Config()
    return LastFmClient(config.LFM_API_KEY, config.LFM_API_SECRET)
