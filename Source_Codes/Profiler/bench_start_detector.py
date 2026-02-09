import subprocess
import time
import statistics
from collections import deque
from typing import Optional, Deque, Tuple, List


class BenchStartDetector:
    def __init__(
            self,
            target_pid: int,
            present_mon_path: str,
            *,
            baseline_min_frames: int = 100,  # [수정] 60 -> 100 (안정성 확보)  # 로딩 끝난 직후 1~2초 정도 대기 상태 FPS 수집
            detect_window: float = 2.0,  # 최근 2초 데이터만 봄
            k_std: float = 1.5,  # [수정] 1.5 -> 2.5 (민감도 완화)  # 2.0은 너무 빡셀 수 있어 1.5로 완화 (EzBench FPS 변동폭 고려)
            sustain_checks: int = 6,  # [수정] 3 -> 6 (지속성 체크 강화)  # 1은 위험하고 5는 늦음. 3번 연속 감지면 확정.
            enable_ratio_gate: bool = True,  # 비율 조건 켜기
            drop_ratio: float = 0.4,  # [수정] 0.5 -> 0.4 (낙폭 조건 강화)  # EzBench는 무거운 씬 들어가면 FPS가 확 떨어짐 (50% 이하로 떨어지면 감지)
            rise_ratio: float = 0.5,  # [수정] 0.3 -> 0.5 (상승폭 조건 강화)  # 또는 로딩 끝나고 FPS가 30% 이상 확 오르면 감지
            max_wait_sec: Optional[float] = 60.0,
            stop_existing_session: bool = True,
            quiet: bool = False,
            min_window_samples: int = 20,  # [수정] 15 -> 20 (샘플 확보)  # 데이터 15개 정도는 모여야 판단
            eps_std: float = 0.5,  # FPS가 꽤 안정적일 때 작은 변화도 잡도록

    ):
        self.pid = int(target_pid)
        self.pm_path = present_mon_path
        self.baseline_min_frames = max(1, int(baseline_min_frames))
        self.detect_window = float(detect_window)
        self.k_std = float(k_std)
        self.sustain_checks = int(sustain_checks)
        self.enable_ratio_gate = bool(enable_ratio_gate)
        self.drop_ratio = float(drop_ratio)
        self.rise_ratio = float(rise_ratio)
        self.max_wait_sec = None if max_wait_sec is None else float(max_wait_sec)
        self.stop_existing_session = bool(stop_existing_session)
        self.quiet = bool(quiet)
        self.min_window_samples = int(min_window_samples)
        self.eps_std = float(eps_std)

        # 내부 상태
        self._fps_buffer: Deque[Tuple[float, float]] = deque()
        self._baseline_samples: List[float] = []
        self._baseline_mean: Optional[float] = None
        self._baseline_std: Optional[float] = None
        self._header_seen: bool = False
        self._ms_idx: Optional[int] = None
        self._last_reason: str = ""
        self._pm_errors: List[str] = []

    def check(self) -> bool:
        if self.stop_existing_session:
            self._stop_etw_session()

        args = [
            self.pm_path,
            "--process_id", str(self.pid),
            "--output_stdout",
            "--no_console_stats",
            "--stop_existing_session",
            "--v2_metrics",  # <--- 이거 추가
        ]

        proc = None
        try:
            # 버퍼링 없이(bufsize=0) 실행하려면 text=False여야 하거나
            # text=True일 경우 bufsize=1(Line buffered) 사용
            proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )

            if not proc.stdout:
                self._last_reason = "presentmon_no_stdout"
                return False

            if not self.quiet:
                print(
                    f"[Detector] PID={self.pid} 감지 시작... (Wait: {'Infinite' if self.max_wait_sec is None else f'{self.max_wait_sec}s'})")

            t0 = time.monotonic()
            streak = 0

            for raw in proc.stdout:
                line = (raw or "").strip()
                if not line:
                    continue

                low = line.lower()
                if low.startswith("warning:") or low.startswith("error:"):
                    self._pm_errors.append(line)
                    continue

                if not self._header_seen:
                    if self._maybe_parse_header(line):
                        self._header_seen = True
                    continue

                fps = self._parse_fps(line)
                if fps is None or fps <= 0:
                    continue

                now = time.monotonic()

                # ---------------------------------------------------------
                # [단계 1] 베이스라인 수집
                # ---------------------------------------------------------
                if self._baseline_mean is None:
                    self._baseline_samples.append(fps)

                    if not self.quiet and len(self._baseline_samples) % 10 == 0:
                        progress = min(100.0, len(self._baseline_samples) / self.baseline_min_frames * 100.0)
                        # flush=True로 화면 갱신 강제
                        print(
                            f"[{progress:5.1f}%] Baseline collecting... {len(self._baseline_samples)}/{self.baseline_min_frames} (fps={fps:.1f})",
                            end='\r', flush=True)

                    if len(self._baseline_samples) >= self.baseline_min_frames:
                        if not self.quiet:
                            print()  # 줄바꿈

                        mean_v = statistics.fmean(self._baseline_samples)
                        std_v = statistics.pstdev(self._baseline_samples) if len(self._baseline_samples) > 1 else 0.0
                        std_v = max(std_v, self.eps_std)

                        self._baseline_mean = mean_v
                        self._baseline_std = std_v

                        if not self.quiet:
                            print(f"[Detector] READY! Baseline={mean_v:.1f} FPS, Std={std_v:.2f}")
                            print(f"[Detector] Waiting for STABLE change (Streak needed: {self.sustain_checks})...")
                    continue

                # ---------------------------------------------------------
                # [단계 2] 변화 감지
                # ---------------------------------------------------------
                self._fps_buffer.append((now, fps))
                self._trim_buffer(now, self.detect_window)

                if len(self._fps_buffer) < self.min_window_samples:
                    continue

                vals = [f for _, f in self._fps_buffer]
                avg_fps = statistics.fmean(vals)

                lo = self._baseline_mean - self.k_std * self._baseline_std
                hi = self._baseline_mean + self.k_std * self._baseline_std

                out_of_band = (avg_fps < lo) or (avg_fps > hi)

                ratio_ok = True
                if self.enable_ratio_gate:
                    drop_ok = avg_fps <= (self._baseline_mean * self.drop_ratio)
                    rise_ok = avg_fps >= (self._baseline_mean * (1.0 + self.rise_ratio))
                    ratio_ok = drop_ok or rise_ok

                if out_of_band and ratio_ok:
                    streak += 1
                    # 진행 상황 살짝 보여주기 (디버깅용)
                    if not self.quiet and streak % 10 == 0:
                        print(
                            f"[Detector] Streak accumulating... {streak}/{self.sustain_checks} (AvgFPS={avg_fps:.1f})",
                            end='\r', flush=True)
                else:
                    if streak > 0 and not self.quiet:
                        # 쌓이다가 깨지면 로그 한 번 출력
                        print(f"[Detector] Streak RESET (was {streak}). AvgFPS={avg_fps:.1f} returned to band.")
                    streak = 0

                if streak >= self.sustain_checks:
                    if not self.quiet: print()  # 줄바꿈
                    direction = "DROP" if avg_fps < lo else "RISE"
                    self._last_reason = (
                        f"{direction} avg={avg_fps:.1f} "
                        f"band=[{lo:.1f}, {hi:.1f}] "
                        f"base={self._baseline_mean:.1f}"
                    )
                    if not self.quiet:
                        print(f"[Detector] IN-GAME DETECTED! [{direction}] {self._last_reason}")
                    return True

                # ---------------------------------------------------------
                # [단계 3] 타임아웃
                # ---------------------------------------------------------
                if self.max_wait_sec is not None and (now - t0) > self.max_wait_sec:
                    if not self.quiet: print()
                    # ★ 타임아웃 시 강제 시작을 원하면 여기를 True로 변경
                    self._last_reason = "timeout"
                    if not self.quiet:
                        print(f"[Detector] TIMEOUT ({self.max_wait_sec}s).")
                    return False

            if not self._header_seen:
                self._last_reason = "presentmon_no_header"
            else:
                self._last_reason = "presentmon_exited_unexpectedly"

            return False

        except Exception as e:
            print(f"[ERROR] PresentMon execution failed: {e}")
            self._last_reason = f"exception: {str(e)}"
            return False

        finally:
            try:
                if proc and proc.poll() is None:
                    proc.terminate()
                try:
                    if proc: proc.wait(timeout=1.0)
                except:
                    if proc: proc.kill()
            except:
                pass

    def debug_info(self) -> dict:
        return {
            "baseline_mean": self._baseline_mean,
            "baseline_std": self._baseline_std,
            "k_std": self.k_std,
            "last_reason": self._last_reason,
            "detect_window": self.detect_window,
            "sustain_checks": self.sustain_checks,
            "pm_errors": self._pm_errors,
        }

    def _stop_etw_session(self):
        try:
            subprocess.run(
                ["logman", "stop", "PresentMon", "-ets"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass

    def _maybe_parse_header(self, line: str) -> bool:
        # 탭이나 쉼표 모두 구분자로 처리
        line_norm = line.replace("\t", ",")
        parts = [p.strip() for p in line_norm.split(",")]
        # 공백 제거 + 소문자로 변환해서 비교
        norm = [p.lower().replace(" ", "") for p in parts]

        # 1. msBetweenPresents 확인 (v1/v2 호환)
        for i, col in enumerate(norm):
            if "msbetweenpresents" in col:
                self._ms_idx = i
                return True

        # 2. FrameTime 확인 (v2 표준)
        for i, col in enumerate(norm):
            if "frametime" in col:
                self._ms_idx = i
                return True

        # 3. CPUBusy 등 다른 지표라도 잡아서 일단 진행시키기 (최후의 수단)
        #    EzBench가 프레임타임을 안 주더라도 동작은 하게 만듦
        for i, col in enumerate(norm):
            if "cpubusy" in col or "gpubusy" in col:
                self._ms_idx = i
                return True

        return False

    def _parse_fps(self, line: str) -> Optional[float]:
        try:
            parts = [p.strip() for p in line.split(",")]
            if self._ms_idx is None or self._ms_idx >= len(parts):
                return None
            ms = float(parts[self._ms_idx])
            if ms <= 0:
                return None
            return 1000.0 / ms
        except Exception:
            return None

    def _trim_buffer(self, now: float, window_sec: float):
        while self._fps_buffer and (now - self._fps_buffer[0][0]) > window_sec:
            self._fps_buffer.popleft()
