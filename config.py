import os
import shutil
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str      = os.getenv("BOT_TOKEN", "")
SUPER_ADMIN_ID: int = 7514627783
TEMP_DIR: str = "/tmp/bot_temp"


def _find_ffmpeg() -> str:
    """Return path to ffmpeg binary (system or bundled via imageio-ffmpeg)."""
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"  # last resort


def _find_ffprobe() -> str:
    """Return path to ffprobe binary (system or next to bundled ffmpeg)."""
    sys_fp = shutil.which("ffprobe")
    if sys_fp:
        return sys_fp
    try:
        import imageio_ffmpeg  # type: ignore
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        fp = ff.replace("ffmpeg", "ffprobe")
        if os.path.exists(fp):
            return fp
    except Exception:
        pass
    return "ffprobe"


FFMPEG_BIN: str  = _find_ffmpeg()
FFPROBE_BIN: str = _find_ffprobe()


def get_user_temp_dir(user_id: int) -> Path:
    path = Path(TEMP_DIR) / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path
