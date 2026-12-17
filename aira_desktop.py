"""AIRA desktop app: the studio in its own window (no browser needed).

Starts the local robot/AI service on a free 127.0.0.1 port in a background thread and
opens it in a native window (Microsoft Edge WebView2 on Windows, via pywebview).

Run:  .venv\\Scripts\\python.exe aira_desktop.py
Build: powershell -ExecutionPolicy Bypass -File .\\Build-Desktop.ps1
"""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path


def _app_root() -> Path:
    # PyInstaller one-folder build: data files live next to the executable
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _round_launch_window(window, radius: int = 26) -> None:
    """Clip the native splash too: CSS cannot round a Windows 10 window."""
    if sys.platform != "win32":
        return

    from System.Drawing import Region
    from System.Drawing.Drawing2D import GraphicsPath

    native = window.native

    def apply_region(*_args) -> None:
        width, height = int(native.Width), int(native.Height)
        # WinForms dimensions are physical pixels; match the HTML radius at any DPI.
        diameter = min(round(radius * 2 * native.DeviceDpi / 96), width, height)
        path = GraphicsPath()
        try:
            path.AddArc(0, 0, diameter, diameter, 180, 90)
            path.AddArc(width - diameter, 0, diameter, diameter, 270, 90)
            path.AddArc(width - diameter, height - diameter, diameter, diameter, 0, 90)
            path.AddArc(0, height - diameter, diameter, diameter, 90, 90)
            path.CloseFigure()
            native.Region = Region(path)
        finally:
            path.Dispose()

    native.SizeChanged += apply_region
    apply_region()


def main() -> None:
    root = _app_root()
    os.chdir(root)
    # ctranslate2 (Whisper) and onnxruntime/OpenCV each ship an OpenMP runtime; allow both in one process
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    if getattr(sys, "frozen", False):
        # windowed build has no console: keep errors and hard crashes in aira.log next to AIRA.exe
        import faulthandler
        log = open(root / "aira.log", "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = log
        faulthandler.enable(log)
    sys.path.insert(0, str(root))

    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AIRA.DobotStudio")

    import webview  # pywebview
    # Show the lightweight launcher before importing the service or loading CDN scripts.
    stopped = threading.Event()
    handed_off = threading.Event()
    booted = threading.Event()
    lifecycle = threading.RLock()
    httpd = None
    service = None

    class LaunchAPI:
        def close_launch(self) -> None:
            splash.destroy()

        def startup_step(self, text: str) -> None:
            if not stopped.is_set() and not handed_off.is_set():
                splash.evaluate_js(f"window.setLaunchStatus({json.dumps(str(text))})")

        def studio_ready(self) -> None:
            with lifecycle:
                if stopped.is_set() or handed_off.is_set():
                    return
                handed_off.set()
                window.show()
                splash.destroy()

        def window_control(self, action: str) -> None:
            if action == "minimize":
                window.minimize()
            elif action == "maximize":
                window.maximize()
            elif action == "restore":
                window.restore()
            elif action == "close":
                window.destroy()

    api = LaunchAPI()
    splash = webview.create_window(
        "Opening AIRA", url=str(root / "aira_launch.html"), js_api=api,
        width=550, height=374, resizable=False, frameless=True,
        easy_drag=True, shadow=False, background_color="#ffffff",
    )
    window = webview.create_window(
        "AIRA · Dobot Drawing Studio", js_api=api, hidden=True,
        width=1440, height=900, min_size=(1024, 680), background_color="#ffffff",
        frameless=True, easy_drag=False, shadow=True,
    )

    def _sync_maximize(value: bool) -> None:
        if window.events.loaded.is_set() and not stopped.is_set():
            window.evaluate_js(f"setDesktopMaximized({str(value).lower()})")

    window.events.maximized += lambda: _sync_maximize(True)
    window.events.restored += lambda: _sync_maximize(False)

    def _shutdown() -> None:
        nonlocal httpd
        with lifecycle:
            stopped.set()
            server, httpd = httpd, None
        if service is not None:
            try:
                service.LINK.stop_job()
                service.LINK.disconnect()
            except Exception:
                pass
        if server is not None:
            server.shutdown()
            server.server_close()

    def _splash_closed() -> None:
        if not handed_off.is_set():
            _shutdown()
            window.destroy()

    def _start_studio() -> None:
        nonlocal httpd, service
        if booted.is_set() or stopped.is_set():
            return
        booted.set()
        try:
            import dobot_service

            with lifecycle:
                if stopped.is_set():
                    return
                service = dobot_service
                httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.RoboGeniusHandler)
                port = httpd.server_address[1]
                threading.Thread(target=httpd.serve_forever, name="aira-service", daemon=True).start()
                service.warm_up()
                api.startup_step("Preparing your workspace…")
                window.load_url(f"http://127.0.0.1:{port}/")
        except Exception as exc:
            import traceback
            traceback.print_exc()
            if not stopped.is_set():
                splash.evaluate_js(f"window.setLaunchError({json.dumps(str(exc))})")

    splash.events.before_show += _round_launch_window
    splash.events.loaded += _start_studio
    splash.events.closed += _splash_closed
    window.events.closed += _shutdown
    icon = root / "docs" / "aira-white.ico"
    try:
        webview.start(private_mode=False, storage_path=str(root / ".webview"),
                      icon=str(icon) if icon.is_file() else None)
    finally:
        _shutdown()


if __name__ == "__main__":
    main()
