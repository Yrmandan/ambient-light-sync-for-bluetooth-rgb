#!/usr/bin/env pythonw
"""Silent launcher for Windows (pythonw execution without console window)."""

import os
import sys

# Ensure project root directory is on sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from src.main import main

if __name__ == "__main__":
    main()
