import io
import time
import contextlib
from typing import Optional, List, Tuple
from PIL import Image

# MSS: 멀티플랫폼 스크린샷 라이브러리 (1차 시도용)
try:
    import mss  # noqa

    HAVE_MSS = True
except Exception:
    HAVE_MSS = False

# DXCam: 윈도우 전용 고속 캡처 (2차 시도용, 게임 캡처에 유리)
try:
    import dxcam  # noqa

    HAVE_DXCAM = True
except Exception:
    HAVE_DXCAM = False

import win32gui
import win32con
import win32process
import win32api


@contextlib.contextmanager
def _suppress_output():
    """라이브러리 내부의 불필요한 stdout/stderr 출력을 숨기는 컨텍스트 매니저"""
    import os, sys
    saved_out, saved_err = sys.stdout, sys.stderr
    try:
        devnull = open(os.devnull, "w")
        sys.stdout = devnull
        sys.stderr = devnull
        yield
    finally:
        try:
            devnull.close()  # noqa
        except Exception:
            pass
        sys.stdout = saved_out
        sys.stderr = saved_err


class ScreenCapture:
    def __init__(self, jpeg_quality: int = 90):
        self.jpeg_quality = int(jpeg_quality)

    def _enum_windows_for_pid(self, pid: int) -> List[int]:
        """PID에 속한 모든 가시적 윈도우 핸들(HWND)을 리스트로 반환"""
        hwnds: List[int] = []

        def cb(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            if win32gui.GetWindow(hwnd, win32con.GW_OWNER):
                return True
            try:
                _, p = win32process.GetWindowThreadProcessId(hwnd)
                if p == pid:
                    hwnds.append(hwnd)
            except Exception:
                pass
            return True

        win32gui.EnumWindows(cb, None)
        return hwnds

    def _largest_window(self, hwnds: List[int]) -> Optional[int]:
        """여러 윈도우 중 가장 면적이 큰 것(메인 게임 화면)을 선택"""
        best_hwnd, best_area = None, -1
        for h in hwnds:
            try:
                l, t, r, b = win32gui.GetWindowRect(h)
                area = max(0, r - l) * max(0, b - t)
                if area > best_area:
                    best_area, best_hwnd = area, h
            except Exception:
                continue
        return best_hwnd

    def _get_client_rect_screen(self, hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        """윈도우의 테두리를 제외한 클라이언트 영역의 스크린 절대 좌표 계산"""
        try:
            l, t, r, b = win32gui.GetClientRect(hwnd)
            cl, ct = win32gui.ClientToScreen(hwnd, (0, 0))
            cr, cb = cl + (r - l), ct + (b - t)
            if cr > cl and cb > ct:
                return cl, ct, cr, cb
        except Exception:
            pass
        return None

    def _pick_monitor_by_rect(self, rect: Tuple[int, int, int, int]) -> int:
        """
        주어진 사각형(윈도우)의 중심점이 어느 모니터에 있는지 판단하여 인덱스 반환.
        (수정) 다중 모니터의 음수 좌표계 등을 고려하여 중심점 포함 여부를 체크합니다.
        """
        try:
            mons = win32api.EnumDisplayMonitors()
            if not mons:
                print(f"[DEBUG] EnumDisplayMonitors returned empty")
                return 0

            for idx, (_hmon, _hdc, rc) in enumerate(mons):
                ml, mt, mr, mb = rc

            l, t, r, b = rect
            cx, cy = (l + r) // 2, (t + b) // 2

            for idx, (_hmon, _hdc, rc) in enumerate(mons):
                ml, mt, mr, mb = rc
                # 모니터 영역: ml(Left), mt(Top), mr(Right), mb(Bottom)
                if ml <= cx < mr and mt <= cy < mb:
                    return idx
            # 찾지 못하면 기본값 0
            print(f"[DEBUG] Window center not in any monitor, using default (0)")
            return 0
        except Exception as e:
            print(f"[DEBUG] _pick_monitor_by_rect exception: {e}")
            return 0

    def _bring_topmost_temporarily(self, hwnd: int, settle_ms: int = 100):
        """캡처 직전 윈도우를 맨 위로 올려 가려짐 방지"""
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)

            win32gui.SetWindowPos(
                hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
            time.sleep(max(0, settle_ms) / 1000.0)
        except Exception as e:
            print(f"[DEBUG] _bring_topmost_temporarily exception: {e}")

    def _unset_topmost(self, hwnd: int):
        """맨 위 설정을 해제"""
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        try:
            win32gui.SetWindowPos(
                hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
        except Exception as e:
            print(f"[DEBUG] _unset_topmost exception: {e}")

    def _encode_jpeg_from_pil(self, img: Image.Image, crop_top_px: int = 0) -> Optional[bytes]:
        """PIL 이미지를 JPEG 바이너리로 변환"""
        if img is None:
            print(f"[DEBUG] _encode_jpeg_from_pil: img is None")
            return None
        W, H = img.size
        if crop_top_px and crop_top_px > 0 and crop_top_px < H:
            img = img.crop((0, crop_top_px, W, H))

        try:
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=self.jpeg_quality, optimize=True)
            result = buf.getvalue()
            return result
        except Exception as e:
            print(f"[DEBUG] _encode_jpeg_from_pil save error: {e}")
            return None

    def _capture_with_mss(self, rect: Tuple[int, int, int, int], crop_top_px: int) -> Optional[bytes]:
        """1차 시도: MSS 라이브러리 사용 (호환성 우수)"""
        if not HAVE_MSS:
            print(f"[DEBUG] MSS not available")
            return None

        l, t, r, b = rect
        w, h = max(0, r - l), max(0, b - t)

        if w <= 0 or h <= 0:
            print(f"[DEBUG] MSS: Invalid dimensions")
            return None

        try:
            with mss.mss() as sct:
                # MSS는 개별 모니터 인덱스 대신 rect dictionary를 받으므로 다중 모니터 좌표 처리가 자동
                monitor_dict = {"left": l, "top": t, "width": w, "height": h}
                shot = sct.grab(monitor_dict)
                img = Image.frombytes("RGB", shot.size, shot.rgb)
                result = self._encode_jpeg_from_pil(img, crop_top_px)
                return result
        except Exception as e:
            print(f"[DEBUG] MSS Capture Failed: {e}")
            return None

    def _capture_with_dxcam_crop(self, hwnd: int, crop_top_px: int) -> Optional[bytes]:
        """2차 시도: DXCam 사용 (속도 빠름, GPU 가속)"""
        if not HAVE_DXCAM:
            print(f"[DEBUG] DXCam not available")
            return None

        try:
            win_rect = win32gui.GetWindowRect(hwnd)
        except Exception as e:
            print(f"[DEBUG] DXCam: GetWindowRect failed: {e}")
            return None

        l, t, r, b = win_rect
        if r <= l or b <= t:
            print(f"[DEBUG] DXCam: Invalid window rect")
            return None

        # 올바른 모니터 인덱스 찾기
        mon_idx = self._pick_monitor_by_rect(win_rect)

        frame = None
        with _suppress_output():
            try:
                # output_idx가 정확하지 않으면 create 실패함
                cam = dxcam.create(output_idx=mon_idx)
                if cam is None:
                    print(f"[DEBUG] DXCam create failed for monitor idx {mon_idx}")
                    return None

                cam.start(target_fps=60, video_mode=True)
                time.sleep(0.12)
                frame = cam.get_latest_frame()
                cam.stop()
                del cam
            except Exception as e:
                print(f"[DEBUG] DXCam Capture Error: {e}")
                return None

        if frame is None:
            return None

        # 이미지 크롭 로직
        try:
            mons = win32api.EnumDisplayMonitors()
            if not mons or mon_idx >= len(mons):
                return None

            _, _, mrect = mons[mon_idx]
            ml, mt, mr, mb = mrect  # 해당 모니터의 절대 좌표

            img = Image.fromarray(frame)

            # 창의 절대 좌표(l,t)를 모니터 기준 상대 좌표로 변환
            rel_l, rel_t = l - ml, t - mt
            rel_r, rel_b = r - ml, b - mt

            # 이미지 범위 밖으로 나가지 않도록 클램핑(Clamping)
            rel_l = max(0, rel_l)
            rel_t = max(0, rel_t)
            rel_r = min(img.width, rel_r)
            rel_b = min(img.height, rel_b)

            if rel_r <= rel_l or rel_b <= rel_t:
                return None

            crop = img.crop((rel_l, rel_t, rel_r, rel_b))

            # 윈도우 전체가 아닌 실제 클라이언트 영역(게임 화면)만 다시 정밀 크롭
            crect = self._get_client_rect_screen(hwnd)
            if crect:
                cl, ct, cr, cb = crect
                # 클라이언트 절대 좌표 -> 모니터 상대 좌표
                c_rel_l = max(0, cl - ml)
                c_rel_t = max(0, ct - mt)
                c_rel_r = min(img.width, cr - ml)
                c_rel_b = min(img.height, cb - mt)

                if c_rel_r > c_rel_l and c_rel_b > c_rel_t:
                    crop = img.crop((c_rel_l, c_rel_t, c_rel_r, c_rel_b))

            result = self._encode_jpeg_from_pil(crop, crop_top_px)
            return result

        except Exception as e:
            print(f"[DEBUG] DXCam Processing Error: {e}")
            return None

    def get_screen_picture(
            self,
            pid: Optional[int] = None,
            bring_to_front: bool = True,
            use_client_area: bool = True,
            crop_top_px: int = 0
    ) -> Optional[bytes]:

        hwnd = None
        if isinstance(pid, int) and pid > 0:
            hwnds = self._enum_windows_for_pid(pid)
            if hwnds:
                hwnd = self._largest_window(hwnds)

        if not hwnd:
            return None

        if bring_to_front:
            self._bring_topmost_temporarily(hwnd, settle_ms=120)

        try:
            rect = self._get_client_rect_screen(hwnd) if use_client_area else win32gui.GetWindowRect(hwnd)

            if rect:
                img = self._capture_with_mss(rect, crop_top_px)
                if img:
                    return img

            # 2. DXCam 시도 (MSS 실패 시 백업)
            # MSS가 검은 화면이 아닌 None을 리턴했을 때만 여기로 옴
            print(f"[DEBUG] Attempting DXCam capture...")
            result = self._capture_with_dxcam_crop(hwnd, crop_top_px)
            return result
        finally:
            if bring_to_front:
                self._unset_topmost(hwnd)
