import math
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests

CLIP_SECONDS = 15 * 60
TELEGRAM_VIDEO_LIMIT = 50_000_000

def video_url(text):
    url = urlsplit(text.strip())
    if url.scheme not in ("https", "http"):
        return None
    if url.hostname == "youtu.be":
        key = url.path.strip("/")
    elif url.hostname in ("youtube.com", "www.youtube.com", "m.youtube.com"):
        if url.path == "/watch":
            key = parse_qs(url.query).get("v", [""])[0]
        elif url.path.startswith(("/shorts/", "/live/", "/embed/")):
            key = url.path.split("/")[-1]
        else:
            return None
    else:
        return None
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
        return "https://www.youtube.com/watch?v=" + key

def clips(source, folder):
    seconds = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", str(source)
    ]))
    count = math.ceil(seconds / CLIP_SECONDS)
    for i in range(count):
        target = folder / f"part-{i+1:03}.mp4"
        subprocess.run([
            "ffmpeg", "-v", "error", "-ss", str(i * CLIP_SECONDS), "-i", str(source),
            "-t", str(CLIP_SECONDS), "-map", "0:v:0", "-map", "0:a:0?", "-vf",
            "scale=w='min(854,iw)':h='min(480,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-b:v", "340k", "-maxrate",
            "340k", "-bufsize", "680k", "-c:a", "aac", "-b:a", "64k",
            "-movflags", "+faststart", str(target)
        ], check=True)
        if target.stat().st_size > TELEGRAM_VIDEO_LIMIT:
            raise ValueError("Video clip exceeds the Telegram upload limit")
        yield target, i+1, count
        target.unlink()

def api(method, **kwargs):
    result = requests.post("https://api.telegram.org/bot" + os.environ["BOT_TOKEN"] + "/" + method,
                           timeout=(15, 300), **kwargs)
    result.raise_for_status()
    return result.json()["result"]

def handle(message):
    chat = message["chat"]
    if chat["type"] != "private":
        return
    chat_id = str(chat["id"])
    def reply(text):
        api("sendMessage", data={"chat_id": chat_id, "text": text})
    if message.get("text") == "/start":
        reply("شناسه چت شما: " + chat_id + "\nبرای شروع، لینک یک ویدیوی یوتیوب را بفرستید.")
        return
    if chat_id not in os.getenv("ALLOWED_CHAT_IDS", "").split(","):
        return
    try:
        url = video_url(message.get("text", ""))
        if not url:
            reply("لینک یک ویدیوی یوتیوب را بفرستید.")
            return
        reply("دانلود ویدیو شروع شد.")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            subprocess.run(["yt-dlp", "--ignore-config", "--no-playlist", "--match-filter",
                            "!is_live", "-f", "bv*[height<=720]+ba/b[height<=720]/b",
                            "-o", str(folder / "source.%(ext)s"), "--", url], check=True)
            source = next(folder.glob("source.*"))
            for file, number, total in clips(source, folder):
                with file.open("rb") as stream:
                    api("sendVideo", data={"chat_id": chat_id, "caption": f"قسمت {number} از {total}",
                                          "supports_streaming": "true"}, files={"video": (file.name, stream, "video/mp4")})
    except Exception:
        reply("پردازش کامل نشد. لینک و دسترسی ویدیو را بررسی کنید و دوباره بفرستید.")

def main():
    offset = 0
    while True:
        try:
            updates = api("getUpdates", data={"offset": offset, "timeout": 30, "limit": 1})
            for update in updates:
                offset = update["update_id"] + 1
                if "message" in update:
                    handle(update["message"])
        except requests.RequestException:
            time.sleep(5)

if __name__ == "__main__":
    main()
