import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
TOOLS_FFMPEG = ROOT_DIR / "tools" / "ffmpeg"
TOOLS_NODE = ROOT_DIR / "tools" / "node"

# Prepend bundled tools and backend paths
for extra in (TOOLS_FFMPEG, TOOLS_NODE):
    if extra.is_dir():
        os.environ["PATH"] = str(extra) + os.pathsep + os.environ.get("PATH", "")

sys.path.insert(0, str(BACKEND_DIR))
venv_site = BACKEND_DIR / ".venv" / "Lib" / "site-packages"
if venv_site.is_dir() and str(venv_site) not in sys.path:
    sys.path.insert(0, str(venv_site))


def _wait_for_port(host: str, port: int, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.25)
    return False


def _find_edge_or_chrome() -> str:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return ""


def _kill_stray_ffmpeg() -> None:
    if os.name != "nt":
        return
    try:
        # Only terminate child processes tracked inside this session (and let process_guard handle cleanup)
        from pipeline.process_guard import terminate_all_children
        terminate_all_children()
    except Exception:
        pass


def main() -> None:
    os.chdir(str(BACKEND_DIR))
    import uvicorn
    import main as backend_main
    from config import settings
    from pipeline.process_guard import terminate_all_children

    host = settings.HOST or "127.0.0.1"
    port = int(settings.PORT or 8000)
    url = f"http://{host}:{port}"

    config = uvicorn.Config(
        backend_main.app,
        host=host,
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    if not _wait_for_port(host, port, timeout=25.0):
        print("[Desktop] Backend failed to start.")
        server.should_exit = True
        terminate_all_children()
        sys.exit(1)

    temp_profile = None
    try:
        # 1. Prefer true native pywebview window if installed
        try:
            import webview  # type: ignore

            window = webview.create_window(
                title="AutoShorts Studio",
                url=url,
                width=1380,
                height=880,
                min_size=(960, 640),
            )
            webview.start()
        except ImportError:
            # 2. Fallback: isolated standalone Edge/Chrome --app window (no tabs, no browser chrome)
            exe = _find_edge_or_chrome()
            if not exe:
                print(f"[Desktop] No WebView2/Edge/Chrome found. Open {url} manually.")
                while server_thread.is_alive():
                    time.sleep(0.5)
                return

            temp_profile = tempfile.mkdtemp(prefix="autoshorts_app_")
            app_proc = subprocess.Popen(
                [
                    exe,
                    f"--app={url}",
                    f"--user-data-dir={temp_profile}",
                    "--window-size=1380,880",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-extensions",
                ]
            )
            # Block until user closes the standalone app window
            app_proc.wait()
    finally:
        print("[Desktop] Closing AutoShorts and terminating all background workers...")
        server.should_exit = True
        terminate_all_children()
        _kill_stray_ffmpeg()
        server_thread.join(timeout=3.0)
        if temp_profile and os.path.isdir(temp_profile):
            shutil.rmtree(temp_profile, ignore_errors=True)
        os._exit(0)


if __name__ == "__main__":
    main()
