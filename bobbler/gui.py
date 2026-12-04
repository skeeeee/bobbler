"""GUI module for bobbler - placeholder for future implementation."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def launch_gui(scrobbles, config, tz, log_path, keep_log):
    """
    Launch the GUI editor.
    
    Currently prints a message directing to use the original GUI.
    Full GUI refactoring to be done in a follow-up.
    """
    print("\nGUI mode is not yet implemented in the refactored version.")
    print("To use the GUI editor, run the original bobbler installation:")
    print(f"  python -m bobbler -e -p {log_path}")
    print("\nThe refactored CLI has all the core functionality.")
    print("GUI refactoring will be completed in a future update.")
