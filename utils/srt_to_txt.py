"""Conversão de conteúdo SRT em texto corrido (sem tempos)."""

import re
from typing import List, Tuple

from utils.srt_parser import parse_srt_content


def _normalize_cue_text(text: str) -> str:
    linhas = [ln.strip() for ln in text.splitlines()]
    partes = [ln for ln in linhas if ln]
    return " ".join(partes)


def _join_two_segments(left: str, right: str) -> str:
    """Une dois trechos de legendas adjacentes respeitando quebra com hífen."""
    if not right:
        return left
    if not left:
        return right

    l = left.rstrip()
    r = right.lstrip()

    # Legenda cortada no meio da palavra: "interes-" + "sante"
    if l.endswith("-") and r and (r[0].isalnum() or r[0] in "áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ"):
        return l[:-1].rstrip() + r

    return l + " " + r


def _flow_from_cues(cues: List[str]) -> str:
    if not cues:
        return ""
    acc = cues[0]
    for nxt in cues[1:]:
        acc = _join_two_segments(acc, nxt)
    return acc


def _tighten_punctuation_spacing(text: str) -> str:
    """Remove espaços indevidos antes/depois de pontuação comum."""
    s = text
    # espaço(s) antes de pontuação de fechamento
    s = re.sub(r"\s+([,;.!?…:;»\]\)])", r"\1", s)
    # espaço depois de abertura (opcional, melhora " ( olá" -> "(olá" se houver erro)
    s = re.sub(r"([\(\[«])\s+", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip()


def srt_to_flowing_txt(srt_content: str) -> Tuple[str, int]:
    """
    Remove índices e timestamps; devolve texto fluido e número de cues usadas.

    Returns:
        (texto, quantidade_de_legendas)
    """
    subs = parse_srt_content(srt_content)
    if not subs:
        return "", 0

    cues = [_normalize_cue_text(s["text"]) for s in subs]
    cues = [c for c in cues if c]
    if not cues:
        return "", len(subs)

    flowing = _tighten_punctuation_spacing(_flow_from_cues(cues))
    return flowing, len(subs)
