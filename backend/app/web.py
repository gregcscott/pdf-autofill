"""Serves the built React app from the API in the production image, so one container runs the whole service.

Locally Vite serves the UI and proxies /api, and this isn't used.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse


def mount_web(app: FastAPI, web_dir: str) -> None:
    root = Path(web_dir).resolve()
    index = root / "index.html"
    if not index.is_file():
        raise RuntimeError(f"WEB_DIR={web_dir} has no index.html: build the frontend first")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def web(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (root / path).resolve()
        if path and file.is_relative_to(root) and file.is_file():
            # Vite puts a content hash in every asset name, so assets can be cached for good.
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(file, headers={"Cache-Control": cache})
        if path.startswith("assets/"):
            raise HTTPException(404, "Not found")
        # Anything else is a client-side route (react-router BrowserRouter): send the app.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
