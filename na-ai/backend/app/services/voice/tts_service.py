import asyncio
import concurrent.futures
from pathlib import Path
from typing import Any, Dict, List

import edge_tts

from app.core.config import get_settings

INDIAN_ENGLISH_VOICE = "en-IN-NeerjaNeural"


def prepare_narration_for_tts(text: str) -> str:
    """Clean narration text so Indian English TTS pronounces 'Neet' as one word and pauses properly at punctuation."""
    import re
    cleaned = re.sub(r"\bNEET\b", "Neet", text)
    cleaned = re.sub(r"\bICBN\b", "I C B N", cleaned)
    cleaned = re.sub(r"\bICZN\b", "I C Z N", cleaned)
    cleaned = re.sub(r"[|•●▪■]+", ". ", cleaned)
    # Ensure colons, semicolons, and section headers produce crisp natural pauses
    cleaned = re.sub(r"\s*:\s*", ", ", cleaned)
    cleaned = re.sub(r"\s*;\s*", ", ", cleaned)
    cleaned = re.sub(r"\s+,", ",", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned and cleaned[-1] not in ".!?":
        cleaned += "."
    return cleaned


def build_word_alignment(text: str, total_duration: float) -> List[Dict[str, Any]]:
    """Build proportional word-level timing markers for synchronized whiteboard highlighting."""
    words = [w for w in text.strip().split() if w]
    if not words or total_duration <= 0:
        return []
    total_chars = sum(len(w) + 1 for w in words)
    cursor = 0.0
    alignment: List[Dict[str, Any]] = []
    for w in words:
        w_dur = total_duration * ((len(w) + 1) / total_chars)
        alignment.append(
            {
                "word": w,
                "start": round(cursor, 3),
                "end": round(cursor + w_dur, 3),
            }
        )
        cursor += w_dur
    return alignment


async def _generate_edge_tts_mp3(
    text: str,
    out_path: Path,
    voice: str = INDIAN_ENGLISH_VOICE,
    rate: str = "+8%",
) -> None:
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(out_path))


async def _generate_batch_async(tasks: List[tuple[Path, str]]) -> None:
    await asyncio.gather(
        *[_generate_edge_tts_mp3(txt, path) for path, txt in tasks],
        return_exceptions=True,
    )


def synthesize_lesson_audio_batch(
    lesson_id: int,
    narrations: List[tuple[int, str]],
) -> Dict[int, Dict[str, Any]]:
    """Generate Indian English MP3 narration for all lesson blocks in parallel."""
    settings = get_settings()
    lesson_dir = settings.storage_path / "audio" / f"lesson_{lesson_id}"
    lesson_dir.mkdir(parents=True, exist_ok=True)

    tasks: List[tuple[Path, str]] = []
    path_map: Dict[int, Path] = {}
    for order_idx, text in narrations:
        clean = prepare_narration_for_tts(text or "")
        if clean:
            p = lesson_dir / f"block_{order_idx}.mp3"
            tasks.append((p, clean))
            path_map[order_idx] = p

    if tasks:
        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop and loop.is_running():
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(asyncio.run, _generate_batch_async(tasks)).result(timeout=45)
            else:
                asyncio.run(_generate_batch_async(tasks))
        except Exception:
            pass

    results: Dict[int, Dict[str, Any]] = {}
    for order_idx, text in narrations:
        clean = (text or "").strip()
        p = path_map.get(order_idx)
        storage_ref = str(p) if (p and p.exists() and p.stat().st_size > 0) else None
        word_count = len(clean.split())
        est_duration = max(2.0, round((word_count / 155.0) * 60.0, 2)) if clean else 0.0
        results[order_idx] = {
            "storage_ref": storage_ref,
            "duration_seconds": est_duration,
            "alignment_json": build_word_alignment(clean, est_duration),
            "tts_model": "edge-tts",
            "tts_voice": INDIAN_ENGLISH_VOICE,
        }
    return results


def synthesize_block_audio(
    lesson_id: int,
    block_order: int,
    narration_text: str,
) -> Dict[str, Any]:
    return synthesize_lesson_audio_batch(lesson_id, [(block_order, narration_text)])[block_order]


def transcribe_student_voice(audio_file_path: Path) -> str:
    """Browser Web Speech API (en-IN) handles student voice input locally."""
    return ""
