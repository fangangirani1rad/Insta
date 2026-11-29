FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
RUN pip install --no-cache-dir requests 'yt-dlp[default]'
WORKDIR /app
COPY bot.py .
CMD ["python", "bot.py"]
