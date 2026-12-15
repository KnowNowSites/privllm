"""Background model downloader with progress tracking."""
from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import httpx

@dataclass
class DownloadTask:
    id: str
    url: str
    filename: str
    status: str = "pending"  # pending | downloading | completed | error
    downloaded_bytes: int = 0
    total_bytes: int = 0
    error: Optional[str] = None
    started_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "url": self.url,
            "filename": self.filename,
            "status": self.status,
            "downloaded_bytes": self.downloaded_bytes,
            "total_bytes": self.total_bytes,
            "error": self.error,
            "started_at": self.started_at,
        }

class DownloadManager:
    def __init__(self, models_dir: Path):
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.tasks: dict[str, DownloadTask] = {}

    def list_tasks(self) -> list[dict]:
        # Clean up old completed/error tasks after some time? Keep it simple for now.
        return [t.to_dict() for t in self.tasks.values()]

    def start_download(self, url: str, filename: str) -> DownloadTask:
        # Security: Only allow HuggingFace URLs for now
        if not url.startswith("https://huggingface.co/"):
            raise ValueError("Currently only Hugging Face URLs are supported.")
        if not filename.endswith(".gguf"):
            raise ValueError("Filename must end with .gguf")
        
        task_id = str(uuid.uuid4())
        task = DownloadTask(id=task_id, url=url, filename=filename)
        self.tasks[task_id] = task
        
        # We will run the actual download synchronously for now inside FastAPI's background task
        # (FastAPI's BackgroundTasks runs this after the HTTP response is returned)
        return task

    async def execute_download(self, task_id: str) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return

        dest_path = self.models_dir / task.filename
        tmp_path = self.models_dir / f"{task.filename}.part"

        task.status = "downloading"
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=None) as client:
                async with client.stream("GET", task.url) as response:
                    response.raise_for_status()
                    # NEW: HF sometimes returns an HTML error page with 200.
                    ct = (response.headers.get("content-type") or "").lower()
                    if "text/html" in ct:
                        raise ValueError(
                            f"Server returned HTML (content-type={ct!r}) "
                            "instead of a GGUF file — likely an error page."
                        )
                    task.total_bytes = int(response.headers.get("Content-Length", 0))
                    
                    with open(tmp_path, "wb") as f:
                        async for chunk in response.aiter_bytes(chunk_size=1024 * 1024):
                            f.write(chunk)
                            task.downloaded_bytes += len(chunk)

            # NEW: verify the first 4 bytes are the GGUF magic
            try:
                with open(tmp_path, "rb") as f:
                    magic = f.read(4)
            except Exception as e:
                raise ValueError(f"Cannot read downloaded file: {e}")
            if magic != b"GGUF":
                raise ValueError(
                    f"Downloaded file is not a GGUF (magic={magic!r}). "
                    "The server may have returned an HTML error page."
                )

            # Rename .part to final
            if dest_path.exists():
                os.remove(dest_path)
            tmp_path.rename(dest_path)
            task.status = "completed"
            
        except Exception as e:
            task.status = "error"
            task.error = str(e)
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except Exception:
                    pass