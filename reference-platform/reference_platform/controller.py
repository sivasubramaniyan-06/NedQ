"""Separate-process demo controller listener."""

import os

import uvicorn

from .main import controller_app


if __name__ == "__main__":
    uvicorn.run(
        controller_app,
        host=os.environ.get("REFERENCE_CONTROL_HOST", "127.0.0.1"),
        port=int(os.environ.get("REFERENCE_CONTROL_PORT", "8101")),
        log_level="warning",
    )
