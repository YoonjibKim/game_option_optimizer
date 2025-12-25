import os
import time
import json
import uuid
import math
import threading
from datetime import datetime
from typing import Optional, Dict, Any, List

from .screen_profiler import ScreenProfiler # PresentMon JSON/CSV 저장 # noqa
from .screen_capture import ScreenCapture
from .quality_analyzer import QualityAnalyzer
from .system_profiler import SystemProfiler

class Profiler:
    def __init__(
        self,
        pid: int,
        profiling_sec: int,
        presentmon_path: Optional[str] = None,
        results_dir: str = "Results",
        jpeg_quality: int = 90,
        nvidia_poll_hz: int = 5,
    ):
        if not isinstance(pid, int) or pid <= 0:
            raise ValueError("pid must be positive int")
        if not isinstance(profiling_sec, int) or profiling_sec <= 0:
            raise ValueError("profiling_sec must be positive int")

        self.pid = int(pid)
        self.profiling_sec = int(profiling_sec)
        self.presentmon_path = presentmon_path
        self.results_dir = os.path.abspath(results_dir)
        self.raw_dir = os.path.join(self.results_dir, "Raw_Data")
        self.sshot_dir = os.path.join(self.results_dir, "Screenshots")
        self.jpeg_quality = int(jpeg_quality)
        self.nvidia_poll_hz = int(max(1, nvidia_poll_hz))

        os.makedirs(self.results_dir, exist_ok=True)
        os.makedirs(self.raw_dir, exist_ok=True)
        os.makedirs(self.sshot_dir, exist_ok=True)

        # 스크린샷 디렉토리 정보 출력
        print(f"[PROFILER] Screenshots will be saved to: {self.sshot_dir}")

        self.sc = ScreenCapture(jpeg_quality=self.jpeg_quality)
        self.qa = QualityAnalyzer()
        self.sysprof = SystemProfiler()

        # 결과 누적
        self.quality_samples: List[Dict[str, Any]] = []
        self.system_samples: List[Dict[str, Any]] = []
        self.pm_result: Optional[Dict[str, Any]] = None

    @staticmethod
    def _now_ts():
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    @staticmethod
    def _sleep_until(target_epoch: float):
        while True:
            now = time.time()
            if now >= target_epoch:
                return
            time.sleep(min(0.002, target_epoch - now))

    def _run_presentmon_worker(self):
        try:
            sp = ScreenProfiler(
                pid=self.pid,
                duration_sec=self.profiling_sec,
                presentmon_path=self.presentmon_path,
                out_dir=self.raw_dir,
                nvidia_poll_hz=self.nvidia_poll_hz,
            )
            self.pm_result = sp.run()
        except Exception as e:
            self.pm_result = {"error": str(e)}

    def _tick_collect_once(self, sec_index: int, start_epoch: float) -> None:
        """
        매 초마다 스크린샷을 캡처하고 저장합니다.
        (수정) 캡처 실패 원인을 명확히 디버깅 출력합니다.
        """
        target = start_epoch + sec_index
        self._sleep_until(target)

        # ★ 스크린샷 캡처 시도
        jpeg_bytes = self.sc.get_screen_picture(
            pid=self.pid,
            bring_to_front=False,
            use_client_area=True,
            crop_top_px=0,
        )

        shot_path = None
        if jpeg_bytes:
            # 캡처 성공 → 파일 저장
            stamp = f"{self._now_ts()}_{sec_index:02d}"
            shot_path = os.path.join(self.sshot_dir, f"shot_{stamp}.jpg")
            try:
                with open(shot_path, "wb") as f:
                    f.write(jpeg_bytes)
            except Exception as e:
                print(f"[ERROR] {sec_index}초: 파일 쓰기 실패 → {shot_path} ({e})")
                shot_path = None
        else:
            # 캡처 실패
            print(f"[WARNING] {sec_index}초: 캡처 실패 (None 반환) - PID:{self.pid}")

        q = None
        if shot_path:
            try:
                q = self.qa.get_image_quality(shot_path)
            except Exception as e:
                q = {"error": str(e)}

        self.quality_samples.append({
            "t": sec_index,
            "timestamp": self._now_ts(),
            "screenshot_path": shot_path,
            "quality": q
        })

        sys_snap = {}
        try:
            cpu = self.sysprof.get_cpu_status()
            gpu = self.sysprof.get_gpu_status()
            mem = self.sysprof.get_memory_status()
            sys_snap = {"cpu": cpu, "gpu": gpu, "memory": mem}
        except Exception as e:
            sys_snap = {"error": str(e)}

        self.system_samples.append({
            "t": sec_index,
            "timestamp": self._now_ts(),
            "sensors": sys_snap
        })

    def _save_json(self, path: str, payload: Dict[str, Any]) -> str:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception as e:
            payload = dict(payload)
            payload["save_error"] = str(e)
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
        return path

    def _aggregate_quality(self) -> Dict[str, Any]:
        agg: Dict[str, List[float]] = {}
        for s in self.quality_samples:
            q = s.get("quality") or {}
            if not isinstance(q, dict):
                continue
            for k, v in q.items():
                if isinstance(v, (int, float)) and math.isfinite(v):
                    agg.setdefault(k, []).append(float(v))

        avg: Dict[str, float] = {}
        for k, arr in agg.items():
            if arr:
                avg[k] = sum(arr) / len(arr)
        return {"count": len(self.quality_samples), "avg": avg}

    def _aggregate_system(self) -> Dict[str, Any]:
        def collect_by_keywords(tree: Dict[str, Any], keywords: List[str]) -> List[float]:
            vals = []
            try:
                for name, meta in tree.items():
                    lower = str(name).lower()
                    if any(k in lower for k in keywords):
                        v = meta.get("Value")
                        if isinstance(v, (int, float)) and math.isfinite(v):
                            vals.append(float(v))
            except Exception:
                pass
            return vals

        cpu_vals, gpu_util_vals, vram_vals, gpu_power_vals = [], [], [], []

        for s in self.system_samples:
            sensors = s.get("sensors") or {}
            if "error" in sensors:
                continue

            cpu = sensors.get("cpu") or {}
            gpu = sensors.get("gpu") or {}
            mem = sensors.get("memory") or {}

            cpu_vals += collect_by_keywords(cpu, ["total", "package", "cpu core"])
            gpu_util_vals += collect_by_keywords(gpu, ["gpu core", "gpu total", "3d", "gpu usage"])
            vram_vals += collect_by_keywords(gpu, ["memory used", "dedicated memory"])
            gpu_power_vals += collect_by_keywords(gpu, ["power", "board power"])

        def avg(arr):
            return None if not arr else sum(arr) / len(arr)

        return {
            "samples": len(self.system_samples),
            "cpu_load_avg_guess": avg(cpu_vals),
            "gpu_util_avg_guess": avg(gpu_util_vals),
            "vram_used_avg_guess": avg(vram_vals),
            "gpu_power_avg_guess": avg(gpu_power_vals),
        }

    def run(self) -> Dict[str, Any]:
        session_id = f"{self.pid}_{self._now_ts()}_{uuid.uuid4().hex[:6]}"
        total_steps = self.profiling_sec

        if not isinstance(total_steps, int) or total_steps <= 0:
            raise ValueError("profiling_sec must be positive int")

        pm_thread = threading.Thread(target=self._run_presentmon_worker, daemon=True)
        pm_thread.start()

        start_epoch = time.time()
        start_epoch = math.floor(start_epoch) + 1.0

        print("[PROFILER] Program started")
        print(f"[PROFILER] Running step 0 of {total_steps} (0.00% complete)")

        for sec in range(self.profiling_sec):
            self._tick_collect_once(sec, start_epoch)
            done = sec + 1
            percent = (done / total_steps) * 100.0
            print(f"[PROFILER] Running step {done} of {total_steps} ({percent:.2f}% complete)")

        print("[PROFILER] All steps complete.")

        pm_thread.join(timeout=self.profiling_sec + 5)

        # 스크린샷 저장 결과 요약
        saved_count = sum(1 for s in self.quality_samples if s.get("screenshot_path"))
        print(f"[PROFILER] 총 {len(self.quality_samples)}초 중 {saved_count}개 스크린샷 저장됨")

        quality_payload = {
            "session_id": session_id,
            "pid": self.pid,
            "secs": self.profiling_sec,
            "screenshots_dir": os.path.relpath(self.sshot_dir, start=self.results_dir),
            "per_second": self.quality_samples,
            "summary": self._aggregate_quality(),
        }

        quality_path = os.path.join(self.raw_dir, "quality_status.json")
        self._save_json(quality_path, quality_payload)

        system_payload = {
            "session_id": session_id,
            "pid": self.pid,
            "secs": self.profiling_sec,
            "per_second": self.system_samples,
            "summary": self._aggregate_system(),
            "presentmon_summary_path": (self.pm_result or {}).get("output_path"),
            "presentmon_error": (self.pm_result or {}).get("error"),
        }

        system_path = os.path.join(self.raw_dir, "system_status.json")
        self._save_json(system_path, system_payload)

        return {
            "quality_status_path": quality_path,
            "system_status_path": system_path,
            "presentmon_summary_path": (self.pm_result or {}).get("output_path"),
            "screenshots_dir": self.sshot_dir,
            "session_id": session_id,
            "saved_screenshots": saved_count,
            "total_seconds": total_steps,
        }
