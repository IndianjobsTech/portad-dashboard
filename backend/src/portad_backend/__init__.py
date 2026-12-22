import os

import uvicorn


def main() -> None:
    """Start the PortaD backend API server."""
    host = os.getenv("PORTAD_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(
        "portad_backend.main:app",
        host=host,
        port=port,
    )
