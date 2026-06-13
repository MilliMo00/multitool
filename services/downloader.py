import asyncio
import os


def _ydl_download(url: str, output_dir: str, platform: str) -> str:
    import yt_dlp  # type: ignore

    ydl_opts: dict = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": os.path.join(output_dir, "%(title).80s.%(ext)s"),
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
    }
    if platform in ("tiktok", "instagram"):
        ydl_opts["extractor_args"] = {platform: {"player_skip": ["js"]}}

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)

    # yt-dlp may merge into a different extension
    if not os.path.exists(filename):
        base = os.path.splitext(filename)[0]
        for ext in ("mp4", "mkv", "webm", "avi", "mov"):
            candidate = f"{base}.{ext}"
            if os.path.exists(candidate):
                return candidate
    return filename


async def download_video(url: str, output_dir: str, platform: str = "") -> str:
    """Download a video with yt-dlp and return the local file path."""
    return await asyncio.to_thread(_ydl_download, url, output_dir, platform)
