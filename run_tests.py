#!/usr/bin/env python3
"""
Test runner for bobbler refactored tests.
Run all tests and report results.
"""

import sys
import traceback
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

# Import test modules
from bobbler.tests import test_config, test_parser, test_utils, test_drives

def run_test_module(module, name):
    """Run all test functions in a module."""
    print(f"\n{'='*60}")
    print(f"Running {name} tests...")
    print('='*60)
    
    passed = 0
    failed = 0
    
    for attr_name in dir(module):
        if attr_name.startswith('test_'):
            test_func = getattr(module, attr_name)
            if callable(test_func):
                try:
                    test_func()
                    print(f"✓ {attr_name}")
                    passed += 1
                except Exception as e:
                    print(f"✗ {attr_name}")
                    print(f"  Error: {e}")
                    traceback.print_exc()
                    failed += 1
    
    return passed, failed

def main():
    """Run all tests and report summary."""
    print("\nBobbler Refactored - Test Suite")
    print("="*60)
    
    total_passed = 0
    total_failed = 0
    
    # Run all test modules
    test_modules = [
        (test_utils, "Utils"),
        (test_config, "Config"),
        (test_parser, "Parser"),
        (test_drives, "Drives"),
    ]
    
    for module, name in test_modules:
        passed, failed = run_test_module(module, name)
        total_passed += passed
        total_failed += failed
    
    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print('='*60)
    print(f"Total tests: {total_passed + total_failed}")
    print(f"Passed: {total_passed}")
    print(f"Failed: {total_failed}")
    
    if total_failed == 0:
        print("\n✓ All tests passed!")
        return 0
    else:
        print(f"\n✗ {total_failed} test(s) failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())
