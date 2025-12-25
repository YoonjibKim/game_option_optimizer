from __future__ import annotations
import os
import sys
import io
import csv
import json
import time
import math
import shutil
import subprocess
import threading
from datetime import datetime
from statistics import mean
from typing import Optional, Dict, Any, List, Tuple


DEFAULT_PRESENTMON_EXE = os.path.abspath(
    os.path.join("Utilities", "PresentMon-2.3.1-x64.exe")
)


DEFAULT_NSmi_POLL_HZ = 5  # Hz


def _detect_file_encoding(path: str) -> str:
    try:
        with open(path, "rb") as f:
            head = f.read(4)
        if head.startswith(b"\xff\xfe"):
            return "utf-16-le"
        if head.startswith(b"\xfe\xff"):
            return "utf-16-be"
        if head.startswith(b"\xef\xbb\xbf"):
            return "utf-8-sig"
    except Exception:
        pass
    return "utf-8"


def _percentile(values: List[float], p: float) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    if p <= 0:
        return s[0]
    if p >= 100:
        return s[-1]
    k = (len(s) - 1) * p / 100.0
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    d0 = s[f] * (c - k)
    d1 = s[c] * (k - f)
    return d0 + d1


def _nvidia_smi_available() -> bool:
    return shutil.which("nvidia-smi") is not None


def _nvidia_smi_sampler(stop_event: threading.Event, poll_hz: int, out_list: list):
    interval = 1.0 / max(1, poll_hz)
    query = [
        "nvidia-smi",
        "--query-gpu=utilization.gpu,memory.used,power.draw",
        "--format=csv,noheader,nounits",
    ]
    while not stop_event.is_set():
        t = time.time()
        try:
            r = subprocess.run(query, capture_output=True, text=True, timeout=1.5)
            if r.returncode == 0 and r.stdout:
                line = r.stdout.strip().splitlines()[0].strip()
                parts = [x.strip() for x in line.split(",")]
                if len(parts) >= 3:
                    util = float(parts[0])        # %
                    mem_mib = float(parts[1])     # MiB
                    power_w = float(parts[2])     # W
                    out_list.append((t, util, mem_mib, power_w))
        except Exception:
            pass
        finally:
            time.sleep(interval)


class ScreenProfiler:
    WANT_COLS = [
        "Application",
        "ProcessID",
        "SwapChainAddress",
        "PresentRuntime",
        "SyncInterval",
        "PresentFlags",
        "AllowsTearing",
        "PresentMode",
        "CPUStartTime",
        "FrameTime",
        "CPUBusy",
        "CPUWait",
        "GPULatency",
        "GPUTime",
        "GPUBusy",
        "GPUWait",
        "DisplayLatency",
        "DisplayedTime",
        "AnimationError",
        "AnimationTime",
        "AllInputToPhotonLatency",
        "ClickToPhotonLatency",
    ]

    TIME_ABS_CANDIDATES = (
        "cpustarttime",
        "cpustartqptime",
        "cpustartqpctime",
        "cpustartdatetime",
        "timeinseconds",
    )
    TIME_DELTA_CANDIDATES = (
        "frametime",
        "msbetweenpresents",
        "msbetweendisplaychange",
    )

    def __init__(
        self,
        pid: int,
        duration_sec: int,
        presentmon_path: Optional[str] = None,
        out_dir: Optional[str] = None,
        nvidia_poll_hz: int = DEFAULT_NSmi_POLL_HZ,
    ):
        if not isinstance(pid, int) or pid <= 0:
            raise ValueError("pid must be positive int")
        if not isinstance(duration_sec, (int, float)) or duration_sec <= 0:
            raise ValueError("duration_sec must be > 0")

        self.pid = int(pid)
        self.duration_sec = int(duration_sec)
        self.presentmon_exe = os.path.abspath(presentmon_path or DEFAULT_PRESENTMON_EXE)
        if not os.path.exists(self.presentmon_exe):
            raise FileNotFoundError(f"PresentMon not found: {self.presentmon_exe}")

        self.out_dir = os.path.abspath(out_dir or os.path.join("Results", "Raw_Data"))
        os.makedirs(self.out_dir, exist_ok=True)

        self.nvidia_poll_hz = int(max(1, nvidia_poll_hz))

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.output_path = os.path.join(
            self.out_dir, f"presentmon_summary_{self.pid}_{ts}.json"
        )
        self.raw_csv_path = os.path.join(
            self.out_dir, f"presentmon_raw_{self.pid}_{ts}.csv"
        )

    def _spawn_presentmon(self) -> subprocess.Popen:
        cmd = [
            self.presentmon_exe,
            "--process_id", str(self.pid),
            "--timed", str(self.duration_sec),
            "--session_name", "PM_PY",
            "--stop_existing_session",
            "--terminate_after_timed",
            "--no_console_stats",
            "--v2_metrics",
            "--output_file", os.path.abspath(self.raw_csv_path),
        ]

        creationflags = 0
        startupinfo = None
        if sys.platform == "win32":
            creationflags = subprocess.CREATE_NO_WINDOW
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        return subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=1024 * 1024,
            cwd=os.path.dirname(self.presentmon_exe) or None,
            creationflags=creationflags,
            startupinfo=startupinfo,
            text=False,
        )

    # ---------- 파일 파서 ----------
    def _parse_csv_file(self, csv_path: str) -> Tuple[Dict[int, int], int, List[float], List[Dict[str, Any]], Dict[str, int], Optional[str]]:
        enc = _detect_file_encoding(csv_path)
        with io.open(csv_path, "r", encoding=enc, errors="replace", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if not header:
                return {}, 0, [], [], {}, None

            idx_map = {h.strip().lower(): i for i, h in enumerate(header)}
            have_rows = False

            time_abs_key: Optional[str] = None
            time_delta_keys: List[str] = []
            for k in self.TIME_ABS_CANDIDATES:
                if k in idx_map:
                    time_abs_key = k
                    break
            for k in self.TIME_DELTA_CANDIDATES:
                if k in idx_map:
                    time_delta_keys.append(k)

            cur_time_ms = 0.0
            now = time.time()
            start_epoch = math.floor(now) + 1.0
            header_iso_start = datetime.fromtimestamp(start_epoch).isoformat(timespec="seconds")

            per_sec_counts: Dict[int, int] = {}
            total_frames = 0
            frame_times_ms: List[float] = []
            samples: List[Dict[str, Any]] = []

            for row in reader:
                if not row:
                    continue
                have_rows = True

                if time_abs_key is not None:
                    try:
                        t_val = float(row[idx_map[time_abs_key]])
                    except Exception:
                        continue

                    if t_val < 600.0:
                        t_ms = t_val * 1000.0
                    else:
                        t_ms = t_val
                else:
                    used = False
                    t_ms = None
                    for dkey in time_delta_keys:
                        try:
                            d_ms = float(row[idx_map[dkey]])
                            cur_time_ms += d_ms
                            t_ms = cur_time_ms
                            used = True
                            break
                        except Exception:
                            continue
                    if not used or t_ms is None:
                        continue

                sec_bucket = int(t_ms / 1000.0)
                per_sec_counts[sec_bucket] = per_sec_counts.get(sec_bucket, 0) + 1
                total_frames += 1

                ft = None
                for cand in ("frametime", "msbetweenpresents", "msbetweendisplaychange"):
                    if cand in idx_map:
                        try:
                            ft = float(row[idx_map[cand]])
                        except Exception:
                            ft = None
                        if ft is not None:
                            break
                if ft is not None and ft > 0:
                    frame_times_ms.append(ft)

                rec: Dict[str, Any] = {}
                for name in self.WANT_COLS:
                    i = idx_map.get(name.lower())
                    if i is None or i >= len(row):
                        continue
                    val_s = row[i]
                    try:
                        if val_s.strip() == "":
                            val = None
                        else:
                            v = float(val_s)
                            if math.isfinite(v) and abs(v - int(v)) < 1e-9:
                                v = int(v)
                            val = v
                    except Exception:
                        val = val_s
                    rec[name] = val

                wall_epoch = start_epoch + (t_ms / 1000.0)
                rec["t_ms"] = t_ms
                rec["wall_time_epoch"] = wall_epoch
                rec["wall_time_iso"] = datetime.fromtimestamp(wall_epoch).isoformat(timespec="milliseconds")
                rec["sample_index"] = len(samples)
                samples.append(rec)

            if not have_rows:
                return {}, 0, [], [], idx_map, header_iso_start

            return per_sec_counts, total_frames, frame_times_ms, samples, idx_map, header_iso_start

    def run(self) -> Dict[str, Any]:
        proc = self._spawn_presentmon()

        smi_samples: List[Tuple[float, float, float, float]] = []
        smi_stop = threading.Event()
        smi_thread = None
        if _nvidia_smi_available():
            smi_thread = threading.Thread(
                target=_nvidia_smi_sampler,
                args=(smi_stop, self.nvidia_poll_hz, smi_samples),
                daemon=True,
            )
            smi_thread.start()

        try:
            proc.wait(timeout=self.duration_sec + 3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

        if smi_thread is not None:
            smi_stop.set()
            smi_thread.join(timeout=2)

        pm_stderr = ""
        try:
            pm_stderr = (proc.stderr.read() or b"").decode("utf-8", errors="replace")
        except Exception:
            pass

        if not os.path.exists(self.raw_csv_path) or os.path.getsize(self.raw_csv_path) < 8:
            payload = {
                "status": "error",
                "reason": "no CSV or too small",
                "pid": self.pid,
                "duration_sec": self.duration_sec,
                "presentmon_path": self.presentmon_exe,
                "csv_path": self.raw_csv_path,
                "stderr": pm_stderr,
                "samples": [],
                "per_second_fps": {},
                "summary": {},
            }
            self._save_json(self.output_path, payload)
            return {"status": "error", "output_path": self.output_path}

        per_sec_counts, total_frames, frame_times_ms, samples, idx_map, header_iso_start = self._parse_csv_file(self.raw_csv_path)

        if total_frames == 0:
            payload = {
                "status": "error",
                "reason": "no data rows",
                "pid": self.pid,
                "duration_sec": self.duration_sec,
                "presentmon_path": self.presentmon_exe,
                "csv_path": self.raw_csv_path,
                "stderr": pm_stderr,
                "samples": [],
                "per_second_fps": {},
                "summary": {},
            }
            self._save_json(self.output_path, payload)
            return {"status": "error", "output_path": self.output_path}

        per_sec_fps = {s: per_sec_counts.get(s, 0) for s in range(self.duration_sec)}
        avg_fps = total_frames / max(1, self.duration_sec)
        onepct_low = None
        if frame_times_ms:
            p99_ft = _percentile(frame_times_ms, 99.0)
            if p99_ft and p99_ft > 0:
                onepct_low = 1000.0 / p99_ft

        smi_util = [u for (_, u, _, _) in smi_samples] if smi_samples else []
        smi_vram = [m for (_, _, m, _) in smi_samples] if smi_samples else []
        smi_power = [w for (_, _, _, w) in smi_samples] if smi_samples else []
        smi_summary = {
            "gpu_util_avg": (mean(smi_util) if smi_util else None),
            "vram_used_avg_mib": (mean(smi_vram) if smi_vram else None),
            "vram_used_max_mib": (max(smi_vram) if smi_vram else None),
            "power_avg_w": (mean(smi_power) if smi_power else None),
            "power_max_w": (max(smi_power) if smi_power else None),
            "samples": len(smi_samples),
            "poll_hz": self.nvidia_poll_hz if smi_samples else None,
        }

        payload = {
            "status": "ok",
            "pid": self.pid,
            "duration_sec": self.duration_sec,
            "presentmon_path": self.presentmon_exe,
            "csv_path": self.raw_csv_path,
            "want_columns": self.WANT_COLS,
            "samples_count": len(samples),
            "samples": samples,
            "per_second_fps": per_sec_fps,
            "summary": {
                "total_frames": total_frames,
                "avg_fps": avg_fps,
                "one_percent_low_fps": onepct_low,
                "smi": smi_summary,
            },
            "meta": {
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "host_tz": time.tzname,
                "header_epoch_iso": header_iso_start,
            },
            "stderr": pm_stderr,
        }

        self._save_json(self.output_path, payload)
        return {"status": "ok", "output_path": self.output_path, "avg_fps": avg_fps, "one_pct_low": onepct_low}

    def _save_json(self, path: str, payload: Dict[str, Any]) -> None:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[WARN] failed to save JSON: {path} ({e})", file=sys.stderr)
