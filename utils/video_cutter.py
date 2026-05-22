"""
Utilitário para cortar vídeos em partes usando FFmpeg.
"""

import json
import re
import subprocess
import zipfile
from pathlib import Path
from typing import List, Dict, Optional


def parse_timestamp(ts: str) -> float:
    """Parse 'HH:MM:SS,mmm' ou 'HH:MM:SS.mmm' para segundos."""
    ts = ts.strip()
    m = re.match(r'^(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})$', ts)
    if not m:
        raise ValueError(f"Formato inválido: '{ts}'. Use HH:MM:SS,mmm")
    h, mi, s, ms = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
    return h * 3600 + mi * 60 + s + ms / 1000.0


def format_timestamp(seconds: float) -> str:
    """Formata segundos para 'HH:MM:SS,mmm'."""
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    mi = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = round((seconds - int(seconds)) * 1000)
    if ms >= 1000:
        ms = 999
    return f"{h:02d}:{mi:02d}:{s:02d},{ms:03d}"


def _ffmpeg_time(seconds: float) -> str:
    """Formata segundos para o argumento -ss/-to do ffmpeg."""
    h = int(seconds // 3600)
    mi = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{mi:02d}:{s:06.3f}"


def parse_timestamps_text(text: str) -> List[float]:
    """Parseia um bloco de timestamps (um por linha). Retorna lista ordenada."""
    result = []
    errors = []
    for i, line in enumerate(text.strip().splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            result.append(parse_timestamp(line))
        except ValueError as e:
            errors.append(f"Linha {i}: {e}")
    if errors:
        raise ValueError('\n'.join(errors))
    if not result:
        raise ValueError("Nenhum timestamp encontrado.")
    result.sort()
    return result


def check_ffmpeg() -> bool:
    """Verifica se ffmpeg e ffprobe estão disponíveis no PATH."""
    try:
        subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=5)
        subprocess.run(['ffprobe', '-version'], capture_output=True, timeout=5)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False


def get_video_info(video_path: str) -> Dict:
    """Retorna duração e dimensões do vídeo via ffprobe."""
    result = subprocess.run(
        [
            'ffprobe', '-v', 'quiet',
            '-print_format', 'json',
            '-show_format', '-show_streams',
            video_path,
        ],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe falhou: {result.stderr[-300:]}")

    data = json.loads(result.stdout)
    duration = float(data.get('format', {}).get('duration', 0))

    width, height = None, None
    for stream in data.get('streams', []):
        if stream.get('codec_type') == 'video':
            width = stream.get('width')
            height = stream.get('height')
            break

    return {
        'duration': duration,
        'duration_str': format_timestamp(duration),
        'width': width,
        'height': height,
    }


def cut_video(
    video_path: str,
    timestamps: List[float],
    output_dir: str,
    stem: str,
    ext: str = '.mp4',
) -> List[Dict]:
    """
    Corta o vídeo nos timestamps fornecidos.
    Usa -c copy (sem re-encoding) para máxima velocidade.
    Retorna lista de dicts com info de cada parte.
    """
    info = get_video_info(video_path)
    duration = info['duration']

    cut_points = [0.0] + sorted(timestamps) + [duration]
    output_files = []

    for i in range(len(cut_points) - 1):
        start = cut_points[i]
        end = cut_points[i + 1]
        part_num = i + 1
        name = f"{stem}_parte_{part_num:02d}{ext}"
        out_path = str(Path(output_dir) / name)

        cmd = [
            'ffmpeg', '-y',
            '-ss', _ffmpeg_time(start),
            '-to', _ffmpeg_time(end),
            '-i', video_path,
            '-c', 'copy',
            '-avoid_negative_ts', 'make_zero',
            out_path,
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg falhou na parte {part_num}:\n{result.stderr[-500:]}"
            )

        output_files.append({
            'path': out_path,
            'name': name,
            'start': start,
            'end': end,
            'duration': end - start,
            'start_str': format_timestamp(start),
            'end_str': format_timestamp(end),
            'duration_str': format_timestamp(end - start),
        })

    return output_files


def zip_output_files(output_files: List[Dict], zip_path: str) -> None:
    """Empacota os arquivos de saída em um ZIP. Usa ZIP_STORED pois vídeos já são comprimidos."""
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_STORED) as zf:
        for f in output_files:
            zf.write(f['path'], f['name'])
