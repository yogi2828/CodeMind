"""Sandbox provider contract and isolated execution backends."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import redact_secrets

MAX_OUTPUT_CHARS = 32_000


@dataclass
class SandboxLimits:
    cpu_limit: float = 1.0
    memory_limit: str = "2g"
    timeout_seconds: int = 300
    pids_limit: int = 128


@dataclass
class SandboxRunResult:
    execution_id: str
    exit_code: int | None
    status: str  # completed | failed | timeout | unavailable | error
    stdout: str
    stderr: str
    duration_ms: int
    provider_name: str
    unsafe: bool
    environment: dict[str, str] = field(default_factory=dict)


def _truncate_and_redact(text: str) -> str:
    clean = redact_secrets(text)
    if len(clean) > MAX_OUTPUT_CHARS:
        return clean[:MAX_OUTPUT_CHARS] + "\n...[OUTPUT TRUNCATED]..."
    return clean


class SandboxProvider(ABC):
    """Abstract sandbox runner contract."""

    provider_name: str
    is_unsafe: bool

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this sandbox runtime is ready on the host."""

    @abstractmethod
    def run_command(
        self,
        *,
        task_id: str,
        workspace_dir: Path,
        command: list[str],
        limits: SandboxLimits,
        network_enabled: bool = False,
    ) -> SandboxRunResult:
        """Execute a command inside the isolated task workspace."""


class ContainerSandbox(SandboxProvider):
    """Rootless Podman or Docker container sandbox with strict isolation flags."""

    is_unsafe = False

    def __init__(self, runtime: str = "podman", image: str = "python:3.12-slim") -> None:
        self.runtime = runtime
        self.image = image
        self.provider_name = runtime

    def is_available(self) -> bool:
        return shutil.which(self.runtime) is not None

    def run_command(
        self,
        *,
        task_id: str,
        workspace_dir: Path,
        command: list[str],
        limits: SandboxLimits,
        network_enabled: bool = False,
    ) -> SandboxRunResult:
        execution_id = str(uuid.uuid4())
        if not self.is_available():
            return SandboxRunResult(
                execution_id=execution_id,
                exit_code=None,
                status="unavailable",
                stdout="",
                stderr=f"Container runtime '{self.runtime}' is not installed or unavailable on PATH.",
                duration_ms=0,
                provider_name=self.provider_name,
                unsafe=False,
                environment={"runtime": self.runtime, "image": self.image},
            )

        ws_resolved = workspace_dir.resolve()
        network_flag = "bridge" if network_enabled else "none"
        container_name = f"codemind-{task_id[:8]}-{execution_id[:8]}"
        cmd = [
            self.runtime,
            "run",
            "--rm",
            "--name",
            container_name,
            f"--network={network_flag}",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            f"--cpus={limits.cpu_limit}",
            f"--memory={limits.memory_limit}",
            f"--pids-limit={limits.pids_limit}",
            "--user=65534:65534",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=128m",  # noqa: S108  # nosec B108
            "-v",
            f"{ws_resolved}:/workspace:rw",
            "-w",
            "/workspace",
            "-e",
            "HOME=/tmp",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            self.image,
            *command,
        ]

        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=limits.timeout_seconds,
                check=False,
            )
            duration_ms = int((time.monotonic() - start) * 1000)
            status = "completed" if proc.returncode == 0 else "failed"
            return SandboxRunResult(
                execution_id=execution_id,
                exit_code=proc.returncode,
                status=status,
                stdout=_truncate_and_redact(proc.stdout),
                stderr=_truncate_and_redact(proc.stderr),
                duration_ms=duration_ms,
                provider_name=self.provider_name,
                unsafe=False,
                environment={
                    "runtime": self.runtime,
                    "image": self.image,
                    "network": network_flag,
                },
            )
        except subprocess.TimeoutExpired as exc:
            subprocess.run([self.runtime, "rm", "-f", container_name], capture_output=True, check=False)
            duration_ms = int((time.monotonic() - start) * 1000)
            return SandboxRunResult(
                execution_id=execution_id,
                exit_code=124,
                status="timeout",
                stdout=_truncate_and_redact((exc.stdout or "") if isinstance(exc.stdout, str) else ""),
                stderr=f"Sandbox execution timed out after {limits.timeout_seconds}s.",
                duration_ms=duration_ms,
                provider_name=self.provider_name,
                unsafe=False,
                environment={"runtime": self.runtime, "image": self.image},
            )


class LocalUnsafeSandbox(SandboxProvider):
    """
    UNSAFE local subprocess runner strictly for local developer experiments when no
    Podman/Docker runtime is available. Does NOT provide OS/container isolation.
    """

    provider_name = "local_unsafe"
    is_unsafe = True

    def is_available(self) -> bool:
        return True

    def run_command(
        self,
        *,
        task_id: str,
        workspace_dir: Path,
        command: list[str],
        limits: SandboxLimits,
        network_enabled: bool = False,
    ) -> SandboxRunResult:
        execution_id = str(uuid.uuid4())
        ws_resolved = workspace_dir.resolve()
        # Strip sensitive environment variables before launching subprocess
        safe_env = {
            "PATH": (
                f"{Path(sys.executable).parent};"
                if sys.platform == "win32"
                else f"{Path(sys.executable).parent}:"
            )
            + (
                "C:\\Windows\\System32;C:\\Windows"
                if sys.platform == "win32"
                else "/usr/local/bin:/usr/bin:/bin"
            ),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(ws_resolved / "src") if (ws_resolved / "src").exists() else str(ws_resolved),
            "CODEMIND_SANDBOX_MODE": "LOCAL_UNSAFE",
        }
        if sys.platform == "win32":
            # Winsock/_overlapped on Windows requires SYSTEMROOT to load socket providers
            safe_env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "C:\\Windows")
            safe_env["WINDIR"] = os.environ.get("WINDIR", "C:\\Windows")
        resolved_cmd = list(command)
        if resolved_cmd and resolved_cmd[0] == "pytest":
            resolved_cmd = [sys.executable, "-m", "pytest", *resolved_cmd[1:]]
        elif resolved_cmd and resolved_cmd[0] == "python":
            resolved_cmd = [sys.executable, *resolved_cmd[1:]]

        start = time.monotonic()
        try:
            proc = subprocess.run(
                resolved_cmd,
                cwd=ws_resolved,
                env=safe_env,
                capture_output=True,
                text=True,
                timeout=limits.timeout_seconds,
                check=False,
            )
            duration_ms = int((time.monotonic() - start) * 1000)
            status = "completed" if proc.returncode == 0 else "failed"
            return SandboxRunResult(
                execution_id=execution_id,
                exit_code=proc.returncode,
                status=status,
                stdout=_truncate_and_redact(proc.stdout),
                stderr=_truncate_and_redact(proc.stderr),
                duration_ms=duration_ms,
                provider_name=self.provider_name,
                unsafe=True,
                environment={
                    "mode": "LOCAL_UNSAFE_SUBPROCESS",
                    "python": sys.version.split()[0],
                    "task_id": task_id,
                    "network_enforced": "false",
                },
            )
        except FileNotFoundError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            return SandboxRunResult(
                execution_id=execution_id,
                exit_code=None,
                status="unavailable",
                stdout="",
                stderr=f"Command unavailable in local runner: {exc}",
                duration_ms=duration_ms,
                provider_name=self.provider_name,
                unsafe=True,
                environment={"mode": "LOCAL_UNSAFE_SUBPROCESS"},
            )
        except subprocess.TimeoutExpired:
            duration_ms = int((time.monotonic() - start) * 1000)
            return SandboxRunResult(
                execution_id=execution_id,
                exit_code=124,
                status="timeout",
                stdout="",
                stderr=f"Local runner timed out after {limits.timeout_seconds}s.",
                duration_ms=duration_ms,
                provider_name=self.provider_name,
                unsafe=True,
                environment={"mode": "LOCAL_UNSAFE_SUBPROCESS"},
            )


def get_sandbox_provider(provider_name: str | None = None) -> SandboxProvider:
    settings = get_settings()
    selected = (provider_name or settings.sandbox_provider).lower()
    if selected in {"podman", "docker"}:
        return ContainerSandbox(runtime=selected, image=settings.sandbox_image)
    return LocalUnsafeSandbox()
