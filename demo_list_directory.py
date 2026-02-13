#!/usr/bin/env python3
"""
Demo script for list_directory tool.

Shows the tool working with various scenarios:
- Current directory
- Subdirectory
- Security validation
- Error handling
"""

import os
from soren_config import SorenConfig
from soren_security import SecurityValidator
from soren_tools import execute_list_directory

def demo():
    print("=" * 80)
    print("LIST_DIRECTORY TOOL DEMO")
    print("=" * 80)

    # Initialize security validator
    config = SorenConfig()
    security = SecurityValidator(config)

    # Demo 1: List current directory
    print("\n📁 Demo 1: List current directory (.)")
    print("-" * 80)
    result = execute_list_directory(path=".", security=security)
    print(result)

    # Demo 2: List subdirectory (if exists)
    if os.path.isdir("docs"):
        print("\n📁 Demo 2: List 'docs' subdirectory")
        print("-" * 80)
        result = execute_list_directory(path="docs", security=security)
        print(result)

    # Demo 3: List logs directory (if exists)
    if os.path.isdir("logs"):
        print("\n📁 Demo 3: List 'logs' subdirectory")
        print("-" * 80)
        result = execute_list_directory(path="logs", security=security)
        print(result)

    # Demo 4: Security validation - try to list outside project
    print("\n🔒 Demo 4: Security validation (attempt to list /etc)")
    print("-" * 80)
    result = execute_list_directory(path="/etc", security=security)
    print(result)

    # Demo 5: Error handling - non-existent directory
    print("\n❌ Demo 5: Error handling (non-existent directory)")
    print("-" * 80)
    result = execute_list_directory(path="nonexistent_dir", security=security)
    print(result)

    # Demo 6: Error handling - try to list a file instead of directory
    if os.path.isfile("soren_tools.py"):
        print("\n❌ Demo 6: Error handling (listing a file, not a directory)")
        print("-" * 80)
        result = execute_list_directory(path="soren_tools.py", security=security)
        print(result)

    print("\n" + "=" * 80)
    print("DEMO COMPLETE")
    print("=" * 80)

if __name__ == "__main__":
    demo()
