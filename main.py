"""Convenience entry point for running the PULSE API with Uvicorn."""

from pathlib import Path
import sys


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import uvicorn


if __name__ == "__main__":
    uvicorn.run("pulse.app:app", host="127.0.0.1", port=8000, reload=False)
