from __future__ import annotations

import subprocess
import uuid


SERVICE = "local-image-collector"


class CredentialStore:
    _memory = {}

    def __init__(self, backend: str = "keychain"):
        self.backend = backend

    def set(self, site: str, secret: str) -> str:
        reference = f"{site}:{uuid.uuid4().hex}"
        if self.backend == "memory":
            self._memory[reference] = secret
            return reference
        subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", reference, "-w", secret], check=True, capture_output=True, text=True)
        return reference

    def get(self, reference: str) -> str:
        if not reference:
            return ""
        if self.backend == "memory":
            return self._memory.get(reference, "")
        result = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", reference, "-w"], capture_output=True, text=True)
        return result.stdout.rstrip("\n") if result.returncode == 0 else ""

    def delete(self, reference: str) -> None:
        if self.backend == "memory":
            self._memory.pop(reference, None)
            return
        subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", reference], capture_output=True, text=True)
