"""Mescla blocos SRT até atingir um limite de caracteres por legenda."""

from typing import List, Tuple

from utils.srt_parser import parse_srt_content
from utils.srt_to_txt import _normalize_cue_text, _join_two_segments, _tighten_punctuation_spacing


def _flow_from_cues(cues: List[str]) -> str:
    if not cues:
        return ""
    acc = cues[0]
    for nxt in cues[1:]:
        acc = _join_two_segments(acc, nxt)
    return acc


def merge_srt_by_char_limit(srt_content: str, char_limit: int = 400) -> Tuple[str, int, int]:
    """
    Mescla blocos SRT consecutivos até atingir o limite de caracteres.

    Returns:
        (srt_ajustado, quantidade_original, quantidade_mesclada)
    """
    subs = parse_srt_content(srt_content)
    if not subs:
        return "", 0, 0

    groups: List[dict] = []
    current_texts: List[str] = []
    current_start: str = ""
    current_end: str = ""

    for sub in subs:
        text = _normalize_cue_text(sub["text"])
        if not text:
            continue

        if not current_texts:
            current_start = sub["start_time"]
            current_end = sub["end_time"]
            current_texts = [text]
        else:
            candidate = _tighten_punctuation_spacing(_flow_from_cues(current_texts + [text]))
            if len(candidate) <= char_limit:
                current_texts.append(text)
                current_end = sub["end_time"]
            else:
                groups.append({
                    "start_time": current_start,
                    "end_time": current_end,
                    "text": _tighten_punctuation_spacing(_flow_from_cues(current_texts)),
                })
                current_start = sub["start_time"]
                current_end = sub["end_time"]
                current_texts = [text]

    if current_texts:
        groups.append({
            "start_time": current_start,
            "end_time": current_end,
            "text": _tighten_punctuation_spacing(_flow_from_cues(current_texts)),
        })

    lines: List[str] = []
    for i, group in enumerate(groups, 1):
        lines.append(str(i))
        lines.append(f"{group['start_time']} --> {group['end_time']}")
        lines.append(group["text"])
        lines.append("")

    return "\n".join(lines).strip(), len(subs), len(groups)
