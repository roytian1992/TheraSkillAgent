"""Audit actual model calls without exporting learner text or credentials."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import time
import uuid


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


class RecordingClient:
    def __init__(self, client, version, recorder=None, folder=None):
        self.client = client
        self.version = version
        self.recorder = recorder
        self.folder = folder
        self.records = []

    def __getattr__(self, name):
        return getattr(self.client, name)

    def chat(self, system_prompt, user_payload, **options):
        start = time.monotonic()
        record = {"call_id": uuid.uuid4().hex, "guidance_sha256": self.version,
                  "prompt_sha256": hashlib.sha256(system_prompt.encode()).hexdigest(),
                  "input_sha256": digest([user_payload, options]), "model": getattr(self.client, "model", None),
                  "stage": user_payload.get("stage"), "started_at": time.time()}
        try:
            output = self.client.chat(system_prompt, user_payload, **options)
            record.update(status="returned", output_sha256=digest(output))
            return output
        except Exception as exc:
            record.update(status="failed", error_type=type(exc).__name__)
            raise
        finally:
            record.update(elapsed_seconds=time.monotonic() - start, usage=getattr(self.client, "last_usage", None),
                          response_model=getattr(self.client, "last_response_model", None),
                          http_attempts=getattr(self.client, "last_attempts", []),
                          provider_requests=getattr(self.client, "last_request_count", None))
            self.records.append(record)
            if self.folder:
                folder = Path(self.folder)
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / ("call-" + record["call_id"] + ".json")
                temporary = folder / ("." + path.name + ".tmp")
                descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                        stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary, path)
                    directory = os.open(folder, os.O_RDONLY)
                    try:
                        os.fsync(directory)
                    finally:
                        os.close(directory)
                finally:
                    if temporary.exists():
                        temporary.unlink()
            if self.recorder:
                self.recorder(record, system_prompt, user_payload, options)
