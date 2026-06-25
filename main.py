#!/usr/bin/env python3
"""
main.py — ASUS TUF Keyboard Lighting Control Center
Entry point with logging initialisation.
"""

import logging
import os
import sys

# Ensure src/ is importable when run from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

LOG_DIR  = os.path.join(os.path.dirname(__file__), "logs")
LOG_FILE = os.path.join(LOG_DIR, "asus_kb_control.log")


def setup_logging():
    os.makedirs(LOG_DIR, exist_ok=True)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(fmt)
    file_handler.setLevel(logging.DEBUG)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(fmt)
    console_handler.setLevel(logging.INFO)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(file_handler)
    root.addHandler(console_handler)

    return logging.getLogger("main")


def main():
    logger = setup_logging()
    logger.info("Starting ASUS TUF Keyboard Control Center …")

    try:
        from app import launch
        launch()
    except ImportError as exc:
        logger.critical("Import error: %s", exc)
        print(f"\nERROR: {exc}", file=sys.stderr)
        print("Ensure you are running Python 3.8+ with tkinter installed.", file=sys.stderr)
        print("On Ubuntu: sudo apt install python3-tk", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        logger.critical("Unexpected error: %s", exc, exc_info=True)
        raise


if __name__ == "__main__":
    main()
