import asyncio

from config import FFMPEG_BIN


async def _ffmpeg(*args: str) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        FFMPEG_BIN, *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    return proc.returncode, out.decode(), err.decode()


async def mp3_to_voice(input_path: str, output_path: str) -> bool:
    """Convert any audio to OGG Opus for Telegram voice messages."""
    code, _, _ = await _ffmpeg(
        "-i", input_path,
        "-c:a", "libopus",
        "-b:a", "64k",
        "-vbr", "on",
        "-compression_level", "10",
        "-y", output_path,
    )
    return code == 0


# ─── transcription ────────────────────────────────────────────────────────────

_whisper_model = None  # cached model instance


def _get_model():
    """Load faster-whisper model once and cache it."""
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel  # type: ignore
        # int8 quantization: fastest on CPU, same accuracy
        _whisper_model = WhisperModel("small", device="cpu", compute_type="int8")
    return _whisper_model


def _run_whisper(path: str, language: str | None) -> tuple[str, list]:
    model = _get_model()
    kwargs: dict = {"beam_size": 5}
    if language:
        kwargs["language"] = language

    segments_gen, _info = model.transcribe(path, **kwargs)

    # Materialise generator and normalise to dicts (same format as openai-whisper)
    segments = [
        {"start": s.start, "end": s.end, "text": s.text}
        for s in segments_gen
    ]
    text = "".join(s["text"] for s in segments)
    return text, segments


async def transcribe_audio(path: str, language: str | None = None) -> tuple[str, list]:
    """Transcribe audio/video via faster-whisper (CPU, int8). Call from async code."""
    return await asyncio.to_thread(_run_whisper, path, language)


# ─── SRT export ───────────────────────────────────────────────────────────────

def segments_to_srt(segments: list) -> str:
    lines: list[str] = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{_fmt_time(seg['start'])} --> {_fmt_time(seg['end'])}")
        lines.append(seg["text"].strip())
        lines.append("")
    return "\n".join(lines)


def _fmt_time(seconds: float) -> str:
    h  = int(seconds // 3600)
    m  = int((seconds % 3600) // 60)
    s  = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
