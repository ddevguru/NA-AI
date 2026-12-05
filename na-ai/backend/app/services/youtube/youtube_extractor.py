import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx
from youtube_transcript_api import YouTubeTranscriptApi

from app.core.config import get_settings


ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
}

VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")


class YouTubeValidationError(ValueError):
    """Raised when a URL is not a valid, safe YouTube video URL."""


@dataclass
class TranscriptSegmentChunk:
    chunk_index: int
    text_content: str
    timestamp_start: float
    timestamp_end: float
    token_count: int
    metadata_json: Dict[str, Any] = field(default_factory=dict)


@dataclass
class YouTubeExtractionResult:
    video_id: str
    canonical_url: str
    title: str
    author: Optional[str]
    duration_seconds: Optional[float]
    transcription_method: str  # captions | whisper_stt
    chunks: List[TranscriptSegmentChunk]
    metadata_json: Dict[str, Any]


def validate_and_extract_video_id(url: str) -> str:
    """Strictly validate YouTube URLs to prevent SSRF and extract the 11-char video ID."""
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise YouTubeValidationError("Only http/https YouTube URLs are permitted.")

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_YOUTUBE_HOSTS:
        raise YouTubeValidationError(
            f"Host '{host}' is not an allowed YouTube domain. SSRF protection blocked this URL."
        )

    video_id: Optional[str] = None
    if host == "youtu.be":
        video_id = parsed.path.lstrip("/").split("/")[0]
    else:
        path_parts = [p for p in parsed.path.split("/") if p]
        if parsed.path == "/watch":
            qs = urllib.parse.parse_qs(parsed.query)
            video_id = (qs.get("v") or [None])[0]
        elif len(path_parts) >= 2 and path_parts[0] in ("live", "shorts", "embed", "v"):
            video_id = path_parts[1]

    if not video_id or not VIDEO_ID_PATTERN.match(video_id):
        raise YouTubeValidationError("Could not extract a valid 11-character YouTube video ID.")
    return video_id


def fetch_youtube_metadata(video_id: str) -> Dict[str, Any]:
    """Fetch public YouTube oEmbed metadata without downloading video content."""
    canonical = f"https://www.youtube.com/watch?v={video_id}"
    oembed_url = f"https://www.youtube.com/oembed?url={urllib.parse.quote(canonical, safe='')}&format=json"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(oembed_url)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "title": data.get("title") or f"YouTube Video ({video_id})",
                    "author": data.get("author_name"),
                    "thumbnail_url": data.get("thumbnail_url"),
                    "provider": "youtube",
                }
    except Exception:
        pass
    return {"title": f"YouTube Video ({video_id})", "author": None, "provider": "youtube"}


def _group_transcript_segments(
    raw_segments: List[Dict[str, Any]],
    max_tokens: int,
) -> List[TranscriptSegmentChunk]:
    """Group fine-grained caption lines into meaningful educational chunks with timestamps."""
    chunks: List[TranscriptSegmentChunk] = []
    current_texts: List[str] = []
    current_tokens = 0
    seg_start: Optional[float] = None
    seg_end: float = 0.0
    chunk_idx = 0

    for item in raw_segments:
        text = str(item.get("text", "")).replace("\n", " ").strip()
        if not text:
            continue
        start = float(item.get("start", 0.0))
        duration = float(item.get("duration", 0.0))
        end = start + duration
        tokens = max(1, int(len(text.split()) * 1.3))

        if seg_start is None:
            seg_start = start

        if current_tokens + tokens > max_tokens and current_texts:
            joined = " ".join(current_texts).strip()
            chunks.append(
                TranscriptSegmentChunk(
                    chunk_index=chunk_idx,
                    text_content=joined,
                    timestamp_start=round(seg_start, 2),
                    timestamp_end=round(seg_end, 2),
                    token_count=max(1, int(len(joined.split()) * 1.3)),
                )
            )
            chunk_idx += 1
            # 1-segment overlap for continuity
            last_text = current_texts[-1]
            current_texts = [last_text, text]
            current_tokens = max(1, int(len(last_text.split()) * 1.3)) + tokens
            seg_start = max(0.0, seg_end - 4.0)
            seg_end = end
        else:
            current_texts.append(text)
            current_tokens += tokens
            seg_end = end

    if current_texts and seg_start is not None:
        joined = " ".join(current_texts).strip()
        chunks.append(
            TranscriptSegmentChunk(
                chunk_index=chunk_idx,
                text_content=joined,
                timestamp_start=round(seg_start, 2),
                timestamp_end=round(seg_end, 2),
                token_count=max(1, int(len(joined.split()) * 1.3)),
            )
        )
    return chunks


def extract_youtube_transcript(
    youtube_url: str,
    custom_title: Optional[str] = None,
    chunk_size_tokens: Optional[int] = None,
) -> YouTubeExtractionResult:
    settings = get_settings()
    max_tokens = chunk_size_tokens or settings.CHUNK_SIZE_TOKENS

    video_id = validate_and_extract_video_id(youtube_url)
    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    meta = fetch_youtube_metadata(video_id)
    title = custom_title.strip() if custom_title and custom_title.strip() else meta["title"]

    raw_segments: List[Dict[str, Any]] = []
    method = "captions"

    # Attempt 1: youtube-transcript-api (v0.6+ or v1.x compatible)
    try:
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            raw_segments = YouTubeTranscriptApi.get_transcript(
                video_id, languages=["en", "en-IN", "en-US", "en-GB", "hi"]
            )
        else:
            api = YouTubeTranscriptApi()
            fetched = api.fetch(video_id, languages=["en", "en-IN", "en-US", "en-GB", "hi"])
            raw_segments = [
                {"text": s.text, "start": s.start, "duration": s.duration}
                for s in fetched
            ]
    except Exception as cap_err:
        # Attempt 2: Permitted audio transcription workflow via yt-dlp + OpenAI Whisper
        try:
            import yt_dlp
            from app.services.embeddings.openai_embeddings import get_openai_client

            temp_dir = settings.storage_path / "temp"
            audio_out = temp_dir / f"yt_{video_id}.mp3"

            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": str(temp_dir / f"yt_{video_id}.%(ext)s"),
                "quiet": True,
                "no_warnings": True,
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "64",
                    }
                ],
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(canonical_url, download=True)
                meta["duration_seconds"] = info.get("duration")

            if audio_out.exists():
                client = get_openai_client()
                with open(audio_out, "rb") as af:
                    transcript = client.audio.transcriptions.create(
                        model=settings.OPENAI_STT_MODEL,
                        file=af,
                        response_format="verbose_json",
                    )
                for seg in getattr(transcript, "segments", []) or []:
                    raw_segments.append(
                        {
                            "text": seg.get("text", "") if isinstance(seg, dict) else seg.text,
                            "start": seg.get("start", 0.0) if isinstance(seg, dict) else seg.start,
                            "duration": (
                                (seg.get("end", 0.0) - seg.get("start", 0.0))
                                if isinstance(seg, dict)
                                else (seg.end - seg.start)
                            ),
                        }
                    )
                method = "whisper_stt"
                audio_out.unlink(missing_ok=True)
        except Exception as stt_err:
            raise RuntimeError(
                f"Captions unavailable ({cap_err}) and permitted audio transcription failed ({stt_err})."
            ) from stt_err

    if not raw_segments:
        raise RuntimeError("No transcript segments were extracted from this YouTube video.")

    chunks = _group_transcript_segments(raw_segments, max_tokens=max_tokens)
    duration_seconds = chunks[-1].timestamp_end if chunks else meta.get("duration_seconds")

    return YouTubeExtractionResult(
        video_id=video_id,
        canonical_url=canonical_url,
        title=title,
        author=meta.get("author"),
        duration_seconds=duration_seconds,
        transcription_method=method,
        chunks=chunks,
        metadata_json={**meta, "video_id": video_id, "segment_count": len(raw_segments)},
    )

