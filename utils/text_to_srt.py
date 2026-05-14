"""Conversão de texto em linhas para formato SRT (mesma lógica do converter-srt.html)."""

from __future__ import annotations

from typing import Any, Optional, Tuple


def split_text_into_subtitles(text: str, max_chars: int) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    subtitles: list[str] = []
    remaining = text
    min_cut = int(max_chars * 0.4)

    while len(remaining) > max_chars:
        cut_point = -1
        for i in range(max_chars, min_cut - 1, -1):
            if i < len(remaining) and remaining[i] in ".,!?":
                cut_point = i + 1
                break
        if cut_point == -1:
            for i in range(max_chars, min_cut - 1, -1):
                if i < len(remaining) and remaining[i] == " ":
                    cut_point = i
                    break
        if cut_point == -1:
            cut_point = max_chars

        chunk = remaining[:cut_point].strip()
        if chunk:
            subtitles.append(chunk)
        remaining = remaining[cut_point:].strip()

    if remaining:
        subtitles.append(remaining.strip())

    return subtitles


def calculate_duration(text: str, chars_per_second: float, min_duration: float) -> float:
    calculated = len(text) / chars_per_second if chars_per_second > 0 else min_duration
    return max(min_duration, calculated)


def format_srt_time(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def text_to_srt(
    input_text: str,
    max_chars: int = 400,
    chars_per_second: float = 12.0,
    gap: float = 1.5,
    min_duration: float = 1.0,
) -> str:
    srt, _ = text_to_srt_with_stats(
        input_text, max_chars, chars_per_second, gap, min_duration
    )
    return srt


def text_to_srt_with_stats(
    input_text: str,
    max_chars: int = 400,
    chars_per_second: float = 12.0,
    gap: float = 1.5,
    min_duration: float = 1.0,
) -> Tuple[str, Optional[dict[str, Any]]]:
    if not input_text or not input_text.strip():
        return "", None

    paragraphs = [line.strip() for line in input_text.split("\n") if line.strip()]
    all_subtitles: list[str] = []
    for paragraph in paragraphs:
        all_subtitles.extend(split_text_into_subtitles(paragraph, max_chars))

    if not all_subtitles:
        return "", None

    lines: list[str] = []
    current_time = 0.0
    total_timeline = 0.0
    for index, subtitle in enumerate(all_subtitles):
        duration = calculate_duration(subtitle, chars_per_second, min_duration)
        start = format_srt_time(current_time)
        end = format_srt_time(current_time + duration)
        lines.append(str(index + 1))
        lines.append(f"{start} --> {end}")
        lines.append(subtitle)
        lines.append("")
        current_time += duration + gap
        total_timeline += duration + gap
    if all_subtitles:
        total_timeline -= gap

    meta = {
        "subtitle_count": len(all_subtitles),
        "total_seconds": total_timeline,
    }
    return "\n".join(lines).strip(), meta
