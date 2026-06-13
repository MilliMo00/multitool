import asyncio
import os
import random
import string

from config import FFMPEG_BIN, FFPROBE_BIN


async def _ffmpeg(*args: str) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        FFMPEG_BIN, *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    return proc.returncode, out.decode(), err.decode()


async def _ffprobe_duration(path: str) -> float:
    # Try ffprobe first
    try:
        proc = await asyncio.create_subprocess_exec(
            FFPROBE_BIN, "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _ = await proc.communicate()
        if proc.returncode == 0:
            return float(out.decode().strip())
    except Exception:
        pass
    # Fallback: parse ffmpeg -i stderr
    proc = await asyncio.create_subprocess_exec(
        FFMPEG_BIN, "-i", path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    import re
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", err.decode())
    if m:
        h, mn, s = m.groups()
        return float(h) * 3600 + float(mn) * 60 + float(s)
    return 0.0


async def get_video_duration(path: str) -> float:
    return await _ffprobe_duration(path)


# ─── uniqualize ───────────────────────────────────────────────────────────────

async def uniqualize_video(input_path: str, output_path: str, quality: str) -> bool:
    brightness = random.uniform(-0.05, 0.05)
    contrast   = random.uniform(0.95, 1.05)
    saturation = random.uniform(0.95, 1.05)
    cp         = random.randint(1, 3)
    title      = "".join(random.choices(string.ascii_letters, k=10))

    vf_parts = [
        f"eq=brightness={brightness:.4f}:contrast={contrast:.4f}:saturation={saturation:.4f}",
        f"crop=iw-{cp*2}:ih-{cp*2}:{cp}:{cp}",
        f"scale=iw+{cp*2}:ih+{cp*2}",
        "noise=alls=2:allf=t+u",
    ]
    scale_map = {"480p": 480, "720p": 720, "1080p": 1080}
    if quality in scale_map:
        h = scale_map[quality]
        vf_parts.append(f"scale=-2:min(ih\\,{h})")

    vf = ",".join(vf_parts)
    code, _, _ = await _ffmpeg(
        "-i", input_path,
        "-vf", vf,
        "-metadata", f"title={title}",
        "-metadata", "comment=",
        "-c:v", "libx264", "-crf", "23", "-preset", "medium",
        "-c:a", "aac", "-b:a", "128k",
        "-y", output_path,
    )
    return code == 0


# ─── video note ───────────────────────────────────────────────────────────────

async def convert_to_video_note(input_path: str, output_path: str) -> bool:
    code, _, _ = await _ffmpeg(
        "-i", input_path,
        "-vf", "crop=min(iw\\,ih):min(iw\\,ih),scale=384:384",
        "-c:v", "libx264", "-preset", "fast",
        "-c:a", "aac", "-b:a", "64k",
        "-t", "60",
        "-y", output_path,
    )
    return code == 0


# ─── compression ─────────────────────────────────────────────────────────────

async def compress_video(
    input_path: str,
    output_path: str,
    level: str,
    duration: float = 0.0,
) -> bool:
    base = ["-i", input_path, "-c:a", "aac", "-y"]

    if level == "weak":
        code, _, _ = await _ffmpeg(*base, "-c:v", "libx264", "-crf", "23", "-preset", "slow", output_path)
    elif level == "medium":
        code, _, _ = await _ffmpeg(*base, "-c:v", "libx264", "-crf", "28", "-preset", "medium", output_path)
    elif level == "strong":
        code, _, _ = await _ffmpeg(*base, "-c:v", "libx264", "-crf", "35", "-preset", "fast", output_path)
    elif level == "20mb" and duration > 0:
        target_bytes = 19.5 * 1024 * 1024
        audio_bits   = 64 * 1024 * duration
        video_bps    = max(100_000, int((target_bytes * 8 - audio_bits) / duration))
        passlog      = output_path.replace(".mp4", "_2pass")
        try:
            code, _, _ = await _ffmpeg(
                "-i", input_path,
                "-c:v", "libx264", "-b:v", str(video_bps),
                "-pass", "1", "-passlogfile", passlog,
                "-an", "-f", "null", "/dev/null", "-y",
            )
            if code != 0:
                return False
            code, _, _ = await _ffmpeg(
                "-i", input_path,
                "-c:v", "libx264", "-b:v", str(video_bps),
                "-pass", "2", "-passlogfile", passlog,
                "-c:a", "aac", "-b:a", "64k",
                "-y", output_path,
            )
        finally:
            for suffix in ("-0.log", "-0.log.mbtree"):
                p = passlog + suffix
                if os.path.exists(p):
                    os.remove(p)
    else:
        return False

    return code == 0
