import os
import shutil
import time
import signal
import subprocess
import psutil
import threading
from typing import Optional, Tuple
from Source_Codes.Profiler.profiler import Profiler
from Source_Codes.Analyzer.analyzer import Analyzer
from Source_Codes.ETC.file_management import FileManagement
from Source_Codes.Profiler.bench_start_detector import BenchStartDetector

# Windows OS 체크
if os.name != "nt":
    raise RuntimeError("Windows 전용 스크립트입니다.")

import win32gui, win32con, win32process, win32api, win32job

try:
    import win32com.client

    HAVE_WSH = True
except Exception:
    HAVE_WSH = False

import configparser
from urllib.parse import urlparse, unquote

# ---------------- 상수 정의 ----------------
PRESENTMON_PATH = r'Utilities\PresentMon-2.3.1-x64.exe'
RESULT_SCREENSHOTS = r'Results\Screenshots'
RESULT_RAWDATA = r'Results\Raw_Data'


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def stop_all_presentmon_sessions():
    """
    기존에 실행 중인 PresentMon 세션(ETW)이 있다면 정리합니다.
    """
    q = _run(["logman", "query", "-ets"])
    if q.returncode != 0:
        return
    lines = (q.stdout or "").splitlines()
    names = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        name = s.split()[0]
        # PresentMon 관련 세션 이름 필터링
        if any(k in name.lower() for k in ["presentmon", "pm_py", "pm-py", "pm", "present-mon"]):
            names.append(name)

    for n in set(names):
        subprocess.run(["logman", "stop", n, "-ets"], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def delete_all_files_in_folder(folder_path: str, exclude_dir: str | None = None):
    if not os.path.isdir(folder_path):
        return

    for entry in os.listdir(folder_path):
        p = os.path.join(folder_path, entry)

        if exclude_dir is not None and entry == exclude_dir and os.path.isdir(p):
            continue

        try:
            if os.path.isfile(p):
                os.remove(p)
                print(f"파일 삭제됨: {p}")
            elif os.path.isdir(p):
                shutil.rmtree(p)
                print(f"폴더 삭제됨: {p}")
        except Exception as e:
            print(f"삭제 실패: {p} ({e})")


def _has_visible_window(pid: int) -> bool:
    found = False

    def cb(hwnd, _):
        nonlocal found
        # 윈도우가 보이는 상태인지 확인
        if not win32gui.IsWindowVisible(hwnd):
            return True
        # 소유자가 없는 최상위 윈도우인지 확인 (팝업 등 제외)
        if win32gui.GetWindow(hwnd, win32con.GW_OWNER):
            return True
        try:
            _, p = win32process.GetWindowThreadProcessId(hwnd)
            if p == pid:
                found = True
                return False  # 찾았으니 Enum 중단
        except Exception:
            return True
        return True

    win32gui.EnumWindows(cb, None)
    return found


def _pick_game_pid(root_pid: int, target_exe_name: Optional[str], timeout_sec: float = 60.0) -> int:
    t0 = time.time()
    target_exe_lower = (target_exe_name or "").lower()

    while time.time() - t0 < timeout_sec:
        # 1) 루트 PID 자체가 윈도우를 가지고 있으면 반환
        if _has_visible_window(root_pid):
            return root_pid

        # 2) 자식 프로세스들을 순회하며 윈도우를 가진 놈이 있는지 확인
        try:
            root = psutil.Process(root_pid)
            for ch in root.children(recursive=True):
                if ch.is_running():
                    try:
                        if _has_visible_window(ch.pid):
                            return ch.pid
                    except Exception:
                        pass
        except Exception:
            break

        # 3) 프로세스 이름으로 전역 검색 (최후의 수단, 안티치트 등으로 끊길 경우)
        if target_exe_lower:
            newest_pid, newest_ct = None, -1.0
            for p in psutil.process_iter(attrs=["pid", "name", "create_time"]):
                try:
                    if (p.info.get("name") or "").lower() == target_exe_lower:
                        ct = float(p.info.get("create_time") or 0.0)
                        # 생성 시간이 가장 최근이면서 + 윈도우가 있는 프로세스
                        if ct > newest_ct and _has_visible_window(p.info["pid"]):
                            newest_ct = ct
                            newest_pid = int(p.info["pid"])
                except Exception:
                    continue
            if newest_pid:
                return newest_pid

        time.sleep(0.25)

    # 타임아웃 시 그냥 루트 PID 반환
    return root_pid


def _taskkill_tree(pid: int):
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


class ProcessReaper:
    def __init__(self):
        self.job = win32job.CreateJobObject(None, "")  # noqa
        info = win32job.QueryInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation)  # noqa
        info['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation, info)  # noqa

    def add_pid(self, pid: int):
        try:
            _hProc = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
            win32job.AssignProcessToJobObject(self.job, _hProc)
            win32api.CloseHandle(_hProc)
        except Exception as e:
            print(f"[WARN] Job에 PID 추가 실패: {pid} ({e})")

    def attach_popen(self, p: subprocess.Popen):
        try:
            win32job.AssignProcessToJobObject(self.job, int(p._handle))  # noqa
        except Exception:
            try:
                self.add_pid(p.pid)
            except Exception as e:
                print(f"[WARN] Job에 Popen 추가 실패: {e}")

    def close(self):
        try:
            win32api.CloseHandle(self.job)
        except Exception:
            pass


# 시그널 핸들러 설정
def _sig_handler(signum, frame):
    pass


signal.signal(signal.SIGINT, _sig_handler)
try:
    signal.signal(signal.SIGTERM, _sig_handler)
except Exception:
    pass


def _resolve_shortcut(path: str) -> Tuple[str, Optional[str], Optional[str]]:
    """
    .lnk 또는 .url 파일을 해석하여 실제 실행 경로를 반환합니다.
    """
    path = os.path.abspath(path)
    if path.lower().endswith(".lnk") and HAVE_WSH:
        try:
            shell = win32com.client.Dispatch("WScript.Shell")
            sc = shell.CreateShortcut(path)
            target = sc.Targetpath
            args = sc.Arguments or None
            workdir = sc.WorkingDirectory or (os.path.dirname(target) if target else None)
            return target or path, args, workdir
        except Exception:
            pass

    if path.lower().endswith(".url"):
        cp = configparser.ConfigParser()
        try:
            cp.read(path, encoding="utf-8")
        except Exception:
            cp.read(path, encoding="cp1252")

        url = cp.get("InternetShortcut", "URL", fallback="").strip()
        if not url:
            raise FileNotFoundError(f".url 내 URL= 없음: {path}")

        u = urlparse(url)
        scheme = (u.scheme or "").lower()
        if scheme in ("", "file"):
            p = unquote(u.path or "")
            if p.startswith("/") and len(p) > 2 and p[2] == ":":
                p = p[1:]
            winp = p.replace("/", "\\")
            return winp, None, os.path.dirname(winp) if winp else None
        else:
            return "__URL__", url, None

    return path, None, os.path.dirname(path)


def _launch_url_and_pick_pid(url: str, timeout_sec: float = 90.0) -> int:
    """
    URL(스팀 등) 실행 후 새로 생긴 프로세스 중 '창이 있는' 게임 프로세스를 찾습니다.
    """
    t0 = time.time()
    before = {p.info["pid"] for p in psutil.process_iter(attrs=["pid"])}

    os.startfile(url)

    # 게임이 아닌 런처나 시스템 프로세스는 무시
    blacklist = {
        "steam.exe", "epicgameslauncher.exe", "epicwebhelper.exe",
        "galaxyclient.exe", "battle.net.exe", "origin.exe",
        "explorer.exe", "cmd.exe", "conhost.exe", "msedge.exe", "chrome.exe"
    }

    newest_pid, newest_ct = None, -1.0

    while time.time() - t0 < timeout_sec:
        for p in psutil.process_iter(attrs=["pid", "name", "create_time"]):
            pid = p.info.get("pid")
            if pid in before:
                continue
            try:
                name = (p.info.get("name") or "").lower()
                if name in blacklist:
                    continue
                ct = float(p.info.get("create_time") or 0.0)

                # ★ 중요: 반드시 창이 떠야 게임으로 인정 (백그라운드 로딩 무시)
                if _has_visible_window(pid) and ct > newest_ct:
                    newest_ct = ct
                    newest_pid = pid
            except Exception:
                continue

        if newest_pid:
            # 창이 떴어도 안정화 대기
            time.sleep(0.5)
            if _has_visible_window(newest_pid):
                return newest_pid
            newest_pid, newest_ct = None, -1.0

        time.sleep(0.25)

    raise RuntimeError("URL 실행 후 게임 PID를 찾지 못했습니다 (타임아웃).")


def launch_game_and_get_pid(reaper: ProcessReaper, path_or_lnk: str) \
        -> Tuple[Optional[subprocess.Popen], int]:
    target, lnk_args, workdir = _resolve_shortcut(path_or_lnk)

    if target == "__URL__":
        url = lnk_args
        if not url:
            raise RuntimeError(".url 해석 실패: URL이 비어있음")
        print(f"[URL LAUNCH] {url}")
        game_pid = _launch_url_and_pick_pid(url, timeout_sec=90.0)
        reaper.add_pid(game_pid)
        return None, game_pid

    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    proc = subprocess.Popen([target],
                            cwd=workdir or os.path.dirname(target),
                            creationflags=creationflags,
                            startupinfo=startupinfo)
    reaper.attach_popen(proc)

    # 실행파일 실행 후 실제 렌더링 프로세스(창 가진 놈) 찾기
    game_pid = _pick_game_pid(proc.pid, os.path.basename(target))
    if game_pid != proc.pid:
        reaper.add_pid(game_pid)

    return proc, game_pid


# ---------------- PID 모니터 스레드 ----------------
def _start_pid_monitor(pid: int) -> tuple[threading.Event, threading.Thread]:
    stop_evt = threading.Event()

    def _runner(_pid: int, _stop: threading.Event):
        print(f"[PID MON] start (pid={_pid})")

        while not _stop.is_set():
            if not psutil.pid_exists(_pid):
                print(f"[EXIT] Target process {_pid} is gone. Exiting program immediately.")
                # os._exit(0)은 파이썬 인터프리터를 즉시 강제 종료합니다 (try/finally 무시)
                os._exit(0)

                # 체크 주기를 1.0초 -> 0.5초 또는 0.2초로 단축
            _stop.wait(0.1)

        print("[PID MON] pause (process still running)")

    th = threading.Thread(target=_runner, args=(pid, stop_evt), name="PIDMonitor", daemon=True)
    th.start()
    return stop_evt, th


def _stop_pid_monitor(stop_evt: Optional[threading.Event], th: Optional[threading.Thread], join_timeout: float = 0.1):
    try:
        if stop_evt:
            stop_evt.set()
        if th and th.is_alive():
            th.join(timeout=join_timeout)
    except Exception:
        pass


# ---------------------------------------------------

def run_profiling_with_managed_game(game_path_or_name: str, profiling_sec: int, _loading_sec: int,
                                    game_profiling_sensitivity: float, triggering_frames: int, sustain_checks: int,
                                    search_pid_flag: bool = False, stand_by_sec: int = 5):
    # 내부 함수: 이름으로 PID 찾기
    def _get_pid_by_name(process_name: str):
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                if proc.info['name'] and process_name.lower() in proc.info['name'].lower():
                    # ★ 창이 있는 프로세스인지 확인
                    if _has_visible_window(proc.info['pid']):
                        return proc.info['pid']
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return None

    stop_all_presentmon_sessions()
    delete_all_files_in_folder(RESULT_SCREENSHOTS)
    delete_all_files_in_folder(RESULT_RAWDATA)

    reaper = ProcessReaper()
    game_proc: Optional[subprocess.Popen] = None
    game_pid: Optional[int] = None
    pid_mon_evt: Optional[threading.Event] = None
    pid_mon_thread: Optional[threading.Thread] = None

    try:
        print(f"[LAUNCH] {game_path_or_name}")

        if not search_pid_flag:
            # 게임 자동 실행 모드
            game_proc, game_pid = launch_game_and_get_pid(reaper, game_path_or_name)
            print(f"[LAUNCH OK] root={'None' if game_proc is None else game_proc.pid}, game_pid={game_pid}")
        else:
            # PID 검색 모드 (이미 켜져 있는 게임 찾기)
            print("PID 검색 모드로 대기 중...")
            t_search_start = time.time()
            while True:
                found = _get_pid_by_name(game_path_or_name)
                if found:
                    game_pid = found
                    break

                time.sleep(1)

            print(f"[PID FOUND] {game_pid}")
            reaper.add_pid(game_pid)

        print(f'Wait for {_loading_sec} seconds...')
        time.sleep(_loading_sec)
        # 모니터링 스레드 시작
        pid_mon_evt, pid_mon_thread = _start_pid_monitor(game_pid)

        # ★ BenchStartDetector 파라미터 명시적 전달 및 타임아웃 설정
        print(
            f"[CONFIG] sensitivity={game_profiling_sensitivity}, triggering_frames={triggering_frames}, sustain_checks={sustain_checks}")
        print(f"[CONFIG] Waiting up to 60 seconds for in-game detection...")

        starter = BenchStartDetector(
            target_pid=game_pid,
            present_mon_path=PRESENTMON_PATH,
            k_std=game_profiling_sensitivity,
            baseline_min_frames=triggering_frames,
            sustain_checks=sustain_checks
        )

        print("게임 시작 감지중 (프레임 변동 확인)")
        if starter.check():
            debug_info = starter.debug_info()
            print(f"[INGAME DETECTED] {debug_info['last_reason']}")
            print(f"[BASELINE] mean={debug_info['baseline_mean']:.1f} FPS, std={debug_info['baseline_std']:.2f}")

            # ★ 하드가드 #1
            if not psutil.pid_exists(game_pid):
                print(f"[EXIT] Target process {game_pid} is gone at INGAME_START. Exiting.")
                os._exit(0)

            # ★ 하드가드 #2
            if not psutil.pid_exists(game_pid):
                print(f"[EXIT] Target process {game_pid} is gone before profiling. Exiting.")
                os._exit(0)

            _stop_pid_monitor(pid_mon_evt, pid_mon_thread)
            stop_all_presentmon_sessions()

            print(f"프로파일링 시작 대기중 {stand_by_sec}초")
            time.sleep(stand_by_sec)
        else:
            print(f"인게임 전환 감지 실패 (또는 타임아웃) - 이유: {starter.debug_info()['last_reason']}")
            # 실패 시 중단
            _stop_pid_monitor(pid_mon_evt, pid_mon_thread)
            return

        # 실제 프로파일러 실행
        pr = Profiler(pid=game_pid, profiling_sec=profiling_sec, presentmon_path=PRESENTMON_PATH)
        result = pr.run()
        print(result)

    except KeyboardInterrupt:
        print("사용자에 의해 중단됨 (KeyboardInterrupt).")
    except Exception as e:
        print(f"[ERROR] {e}")
    finally:
        _stop_pid_monitor(pid_mon_evt, pid_mon_thread)
        stop_all_presentmon_sessions()
        reaper.close()

        if game_pid:
            _taskkill_tree(game_pid)
        if game_proc and game_proc.poll() is None:
            _taskkill_tree(game_proc.pid)

        print("정리 완료.")


def remove_all_files(minimal_remove=True):
    delete_all_files_in_folder('Results/Raw_Data')
    delete_all_files_in_folder('Results/Screenshots')
    delete_all_files_in_folder('DSR_Difference/Results')
    delete_all_files_in_folder('DSR_Difference/Comparison_Data_1/Raw_Data')
    delete_all_files_in_folder('DSR_Difference/Comparison_Data_2/Raw_Data')

    if not minimal_remove:
        delete_all_files_in_folder('Results/Analyzer/Option_Prediction/Source')
        delete_all_files_in_folder('Results/Analyzer/Option_Prediction/Target')
        delete_all_files_in_folder('Results/Analyzer/Performance_Comparison')
        delete_all_files_in_folder('Results/Analyzer/Source_Metrics')
        delete_all_files_in_folder('Results/Analyzer/Source_Score')
        delete_all_files_in_folder('Results/Analyzer/Target_Metrics')
        delete_all_files_in_folder('Results/Analyzer/Target_Score')
        delete_all_files_in_folder('Results/Analyzer/Target_Experiment/Applied_Option/Analysis')
        delete_all_files_in_folder('Results/Analyzer/Target_Experiment/Highest_Option/Analysis')
        delete_all_files_in_folder('Results/Analyzer/Target_Experiment/Lowest_Option/Analysis')
        delete_all_files_in_folder('Results/Analyzer/Target_Experiment/Middle_Option/Analysis')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Option_Variations/UHD/Option_12/Raw_Data')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Option_Variations/UHD/Option_12/Screenshots')

        # Target_GPU 하위 폴더들
        base_target = 'Results/Analyzer/Target_GPU/Baseline'
        for res in ['FHD', 'HD', 'HD_Plus', 'QHD', 'UHD']:
            delete_all_files_in_folder(f'{base_target}/{res}/Option_1/Raw_Data')
            delete_all_files_in_folder(f'{base_target}/{res}/Option_1/Screenshots')

        # Target_Experiment 하위 폴더들
        base_exp = 'Results/Analyzer/Target_Experiment'
        for opt in ['Applied_Option', 'Highest_Option', 'Lowest_Option', 'Middle_Option']:
            delete_all_files_in_folder(f'{base_exp}/{opt}/Options')
            delete_all_files_in_folder(f'{base_exp}/{opt}/Raw_Data')
            delete_all_files_in_folder(f'{base_exp}/{opt}/Screenshots')

        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Baseline/Raw_Data', 'Option_n')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Baseline/Screenshots', 'Option_n')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Option_Variations/FHD', 'Option_n')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Option_Variations/HD', 'Option_n')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Option_Variations/HD_Plus', 'Option_n')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Option_Variations/QHD', 'Option_n')
        delete_all_files_in_folder('Results/Analyzer/Source_GPU/Option_Variations/UHD', 'Option_n')

def suggest_options():
    _analyzer = Analyzer()
    _analyzer.optimize_options()


def apply_options():
    _analyzer = Analyzer()
    _analyzer.compare_target_results()


def profiler():
    _GAME_PATH_OR_NAME = "C:\\Users\\Asurada\\Desktop\\Overwatch® 2.url"  # 프로세스 이름
    _PROFILING_SEC = 40  # 프로파일링 시간 (초)
    _LOADING_SEC = 15
    _GAME_PROFILING_SENSITIVITY = 2  # 민감도
    _TRIGGERING_FRAMES = 120  # 베이스라인 샘플 수
    _SUSTAIN_CHECKS = 10 # 연속 감지 횟수
    _STAND_BY_SEC = 5
    _PID_FLAG = False  # True = PID 검색 모드

    run_profiling_with_managed_game(
        _GAME_PATH_OR_NAME,
        _PROFILING_SEC,
        _LOADING_SEC,
        _GAME_PROFILING_SENSITIVITY,
        _TRIGGERING_FRAMES,
        _SUSTAIN_CHECKS,
        _PID_FLAG,
        _STAND_BY_SEC
    )
    remove_noised_files()


def remove_noised_files():
    delete_dir_path = 'Results/Screenshots'
    file_management = FileManagement()
    file_management.delete_n_files_ascending(delete_dir_path, 1)


if __name__ == "__main__":
    print('프로그램 시작')

    # 1. 파일 초기화 (필요시 주석 해제)
    # remove_all_files(False)

    # 2. 프로파일링 실행 (관리자 권한 필요)
    profiler()

    # 3. 옵션 제안 및 적용 분석 (필요시 주석 해제)
    # suggest_options()
    # apply_options()

    # dsr_difference = DsrDifference(
    #     r"DSR_Difference/Comparison_Data_1",
    #     r"DSR_Difference/Comparison_Data_2",
    #     r"DSR_Difference/Results",  # 생략 가능
    # )
    #
    # diff_result = dsr_difference.diff
    # print(diff_result)

    print('프로그램 종료')
