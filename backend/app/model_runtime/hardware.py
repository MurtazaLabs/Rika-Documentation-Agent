"""Host hardware detection and model-fit scoring.

Everything here is best-effort and time-boxed: a missing WMI provider or an
absent ``nvidia-smi`` must never break the Models page. Unknown values stay
``None`` and the fit is calculated from what is known.

Detection is deliberately dependency-free (no psutil) so the bundled Windows
package has no extra native wheel to ship. The only external calls are
``nvidia-smi`` and one short PowerShell CIM query, both with timeouts.
"""

from __future__ import annotations

import ctypes
import logging
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from app.model_runtime.catalog import ModelEntry, RuntimeBackend

logger = logging.getLogger(__name__)

FitLevel = Literal["gpu", "partial", "cpu", "too_large"]

# Windows: do not flash a console window for every probe.
_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_PROBE_TIMEOUT = 6.0
_GB = 1024**3


@dataclass(frozen=True, slots=True)
class GpuDevice:
    name: str
    vendor: str
    vram_gb: float | None
    driver: str | None
    source: str


@dataclass(frozen=True, slots=True)
class HardwareProfile:
    platform: str
    cpu: str
    physical_cores: int | None
    logical_cores: int
    ram_gb: float
    free_disk_gb: float
    gpus: tuple[GpuDevice, ...]
    nvidia_driver: str | None
    probed_at: str

    @property
    def max_vram_gb(self) -> float | None:
        values = [gpu.vram_gb for gpu in self.gpus if gpu.vram_gb]
        return max(values) if values else None

    @property
    def has_nvidia(self) -> bool:
        return any(gpu.vendor == "nvidia" for gpu in self.gpus)

    def as_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["max_vram_gb"] = self.max_vram_gb
        payload["has_nvidia"] = self.has_nvidia
        return payload


@dataclass(frozen=True, slots=True)
class FitInfo:
    level: FitLevel
    label: str
    reason: str
    score: float


def _run(command: list[str], *, timeout: float = _PROBE_TIMEOUT) -> str | None:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("probe command failed (%s): %s", command[0], exc)
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.strip()


def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if value:
                    return str(value).strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "Unknown CPU"


def _physical_cores() -> int | None:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "NumberOfCores")
                return int(value) or None
        except (OSError, ValueError, TypeError):
            return None
    return None


def _total_ram_gb() -> float:
    if sys.platform == "win32":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        try:
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return round(status.ullTotalPhys / _GB, 1)
        except (AttributeError, OSError):
            pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return round(pages * page_size / _GB, 1)
    except (AttributeError, ValueError, OSError):
        return 0.0


def _nvidia_gpus() -> list[GpuDevice]:
    output = _run(
        [
            "nvidia-smi",
            "--query-gpu=name,memory.total,driver_version",
            "--format=csv,noheader,nounits",
        ]
    )
    if not output:
        return []
    devices: list[GpuDevice] = []
    for line in output.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 3:
            continue
        try:
            vram = round(float(parts[1]) / 1024, 1)
        except ValueError:
            vram = None
        devices.append(
            GpuDevice(
                name=parts[0],
                vendor="nvidia",
                vram_gb=vram,
                driver=parts[2] or None,
                source="nvidia-smi",
            )
        )
    return devices


def _windows_registry_vram() -> dict[str, float]:
    """Map adapter description -> VRAM from the display class registry keys.

    ``Win32_VideoController.AdapterRAM`` is a signed 32-bit value and reports
    4 GB for larger cards, so the registry QWORD is the reliable source.
    """
    if sys.platform != "win32":
        return {}
    try:
        import winreg
    except ImportError:  # pragma: no cover - only possible off Windows
        return {}

    values: dict[str, float] = {}
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                if not name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, name) as adapter:
                        description, _ = winreg.QueryValueEx(adapter, "DriverDesc")
                        size, _ = winreg.QueryValueEx(
                            adapter, "HardwareInformation.qwMemorySize"
                        )
                        if description and size:
                            values[str(description)] = round(int(size) / _GB, 1)
                except (OSError, ValueError, TypeError):
                    continue
    except OSError:
        return {}
    return values


def _vendor_for(name: str) -> str:
    lowered = name.lower()
    if any(token in lowered for token in ("nvidia", "geforce", "quadro", "rtx")):
        return "nvidia"
    if any(token in lowered for token in ("amd", "radeon")):
        return "amd"
    if "intel" in lowered or "arc" in lowered:
        return "intel"
    return "unknown"


def _windows_gpus() -> list[GpuDevice]:
    script = (
        "Get-CimInstance Win32_VideoController | "
        "Select-Object Name,DriverVersion | ConvertTo-Json -Compress"
    )
    output = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
    if not output:
        return []
    import json

    try:
        payload = json.loads(output)
    except ValueError:
        return []
    if isinstance(payload, dict):
        payload = [payload]
    if not isinstance(payload, list):
        return []

    registry_vram = _windows_registry_vram()
    devices: list[GpuDevice] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        name = str(item.get("Name") or "").strip()
        if not name or "basic display" in name.lower():
            continue
        driver = str(item.get("DriverVersion") or "").strip() or None
        devices.append(
            GpuDevice(
                name=name,
                vendor=_vendor_for(name),
                vram_gb=registry_vram.get(name),
                driver=driver,
                source="wmi",
            )
        )
    return devices


def probe_hardware(*, models_root: Path | None = None) -> HardwareProfile:
    """Detect CPU, memory, GPUs and free disk space on the host."""
    gpus = _nvidia_gpus()
    if sys.platform == "win32":
        known = {gpu.name for gpu in gpus}
        gpus.extend(gpu for gpu in _windows_gpus() if gpu.name not in known)

    nvidia_driver = next(
        (gpu.driver for gpu in gpus if gpu.vendor == "nvidia" and gpu.driver), None
    )
    try:
        free_disk = (
            shutil.disk_usage(models_root).free / _GB if models_root else 0.0
        )
    except OSError:
        free_disk = 0.0

    return HardwareProfile(
        platform=f"{platform.system()} {platform.release()}",
        cpu=_cpu_name(),
        physical_cores=_physical_cores(),
        logical_cores=os.cpu_count() or 1,
        ram_gb=_total_ram_gb(),
        free_disk_gb=round(free_disk, 1),
        gpus=tuple(gpus),
        nvidia_driver=nvidia_driver,
        probed_at=datetime.now(timezone.utc).isoformat(),
    )


def installed_backends(vendor_root: Path) -> set[RuntimeBackend]:
    """Backends whose llama-server binary is already extracted."""
    found: set[RuntimeBackend] = set()
    for backend in ("cpu", "vulkan", "cuda"):
        pack_dir = vendor_root / "llama" / f"win-{backend}"
        if any(pack_dir.glob("**/llama-server.exe")):
            found.add(backend)  # type: ignore[arg-type]
    return found


def choose_backend(
    hardware: HardwareProfile,
    installed: set[RuntimeBackend],
    preferred: Literal["auto", "cuda", "vulkan", "cpu"] = "auto",
) -> RuntimeBackend:
    """Pick the fastest installed backend the host can actually use."""
    if preferred != "auto":
        return preferred  # type: ignore[return-value]
    if hardware.has_nvidia and "cuda" in installed:
        return "cuda"
    if hardware.gpus and "vulkan" in installed:
        return "vulkan"
    return "cpu"


def classify_fit(entry: ModelEntry, hardware: HardwareProfile) -> FitInfo:
    """Say whether a model fits in VRAM, spills to RAM, or cannot run."""
    model_gb = entry.size_gb
    # Context/KV cache and the compute buffer. A 4K context is small; this is a
    # deliberately conservative constant rather than a promise.
    overhead_gb = 0.8
    needed_vram = model_gb + overhead_gb
    vram = hardware.max_vram_gb
    ram = hardware.ram_gb

    if entry.kind == "embedding":
        if hardware.gpus and vram and vram >= needed_vram:
            return FitInfo(
                "gpu",
                "Fits in VRAM",
                f"Uses about {needed_vram:.1f} GB of the {vram:.1f} GB available.",
                95.0,
            )
        if ram >= model_gb + 2:
            return FitInfo(
                "cpu",
                "Runs on CPU",
                "Embeddings are light enough to run on the processor without a noticeable delay.",
                70.0,
            )
        return FitInfo(
            "too_large",
            "Not enough memory",
            f"Needs about {model_gb + 2:.1f} GB of RAM; this machine reports {ram:.1f} GB.",
            0.0,
        )

    if vram and vram >= needed_vram:
        score = 100.0 - min(30.0, (needed_vram / vram) * 30.0)
        return FitInfo(
            "gpu",
            "Fits fully in VRAM",
            f"About {needed_vram:.1f} GB needed; {vram:.1f} GB of VRAM detected.",
            round(score, 1),
        )
    if hardware.gpus and ram >= model_gb + 4:
        spill = needed_vram - (vram or 0)
        return FitInfo(
            "partial",
            "Partial GPU offload",
            f"About {spill:.1f} GB would spill to system RAM. Slower, but usable.",
            round(max(45.0, 70.0 - spill * 2), 1),
        )
    if ram >= model_gb + 3:
        return FitInfo(
            "cpu",
            "CPU only",
            f"No usable GPU memory; generation will be slow with {ram:.1f} GB of RAM.",
            40.0,
        )
    return FitInfo(
        "too_large",
        "Too large for this machine",
        f"Needs roughly {model_gb + 3:.1f} GB of RAM; this machine reports {ram:.1f} GB.",
        0.0,
    )
