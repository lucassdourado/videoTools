"""
Módulo para manipulação de projetos CapCut.
Remove gaps de áudio e ajusta legendas correspondentes.
"""

import copy
import json
import shutil
import uuid as _uuid_module
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional


class CapCutHandler:
    """Classe para manipular projetos CapCut."""
    
    def __init__(self, draft_content_path: str):
        self.draft_path = Path(draft_content_path)
        self.data = None
        self.backup_path = None
        
    def load(self) -> bool:
        """Carrega o arquivo draft_content.json."""
        if not self.draft_path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {self.draft_path}")
        
        with open(self.draft_path, 'r', encoding='utf-8') as f:
            self.data = json.load(f)
        
        return True
    
    def create_backup(self) -> str:
        """Cria backup do arquivo original."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"C:/Windows/Temp/draft_content_backup_{timestamp}.json"
        self.backup_path = self.draft_path.parent / backup_name
        shutil.copy(self.draft_path, self.backup_path)
        return str(self.backup_path)
    
    def get_tracks_info(self) -> Dict:
        """Retorna informações sobre as tracks do projeto."""
        if not self.data:
            raise RuntimeError("Projeto não carregado. Use load() primeiro.")
        
        audio_tracks = []
        text_track = None
        video_tracks = []
        
        for track in self.data.get('tracks', []):
            track_type = track.get('type', '')
            if track_type == 'audio':
                audio_tracks.append(track)
            elif track_type == 'text':
                text_track = track
            elif track_type == 'video':
                video_tracks.append(track)
        
        # Contar segmentos
        total_audio_segments = sum(len(t.get('segments', [])) for t in audio_tracks)
        text_segments = len(text_track.get('segments', [])) if text_track else 0
        
        return {
            'audio_tracks_count': len(audio_tracks),
            'audio_segments_count': total_audio_segments,
            'text_segments_count': text_segments,
            'video_tracks_count': len(video_tracks),
            'duration': self.data.get('duration', 0),
            'duration_seconds': self.data.get('duration', 0) / 1_000_000
        }
    
    def remove_audio_gaps(self) -> Dict:
        """
        Remove gaps dos áudios e ajusta legendas correspondentes.
        Retorna estatísticas da operação.
        """
        if not self.data:
            raise RuntimeError("Projeto não carregado. Use load() primeiro.")
        
        # Encontrar tracks
        audio_tracks = []
        text_track = None
        
        for track in self.data['tracks']:
            if track['type'] == 'audio':
                audio_tracks.append(track)
            elif track['type'] == 'text':
                text_track = track
        
        if not audio_tracks:
            raise ValueError("Nenhuma track de áudio encontrada no projeto.")
        
        # Coletar todos os segmentos de áudio
        all_audio_segments = []
        for track in audio_tracks:
            all_audio_segments.extend(track.get('segments', []))
        
        # Criar mapeamento de text_id para audio_id
        text_to_audio_map = {}
        for audio in self.data.get('materials', {}).get('audios', []):
            text_id = audio.get('text_id', '')
            audio_id = audio.get('id', '')
            if text_id:
                text_to_audio_map[text_id] = audio_id
        
        # Criar mapeamento reverso
        audio_mat_to_text_mat = {}
        if text_track:
            text_segments = text_track.get('segments', [])
            for text_id, audio_id in text_to_audio_map.items():
                for audio_seg in all_audio_segments:
                    if audio_seg.get('material_id') == audio_id:
                        for text_seg in text_segments:
                            if text_seg.get('material_id') == text_id:
                                audio_mat_to_text_mat[audio_id] = text_id
                                break
                        break
        
        # Ordenar segmentos por tempo de início
        audio_segments_sorted = sorted(
            all_audio_segments, 
            key=lambda x: x.get('target_timerange', {}).get('start', 0)
        )
        
        text_segments_sorted = []
        if text_track:
            text_segments_sorted = sorted(
                text_track.get('segments', []),
                key=lambda x: x.get('target_timerange', {}).get('start', 0)
            )
        
        # Processar: remover gaps
        current_time = 0
        adjustments = []
        total_gap_removed = 0
        prev_old_end = None
        
        for audio_seg in audio_segments_sorted:
            target_range = audio_seg.get('target_timerange', {})
            old_start = target_range.get('start', 0)
            duration = target_range.get('duration', 0)
            old_end = old_start + duration
            
            # Calcular gap
            if prev_old_end is not None:
                individual_gap = max(0, old_start - prev_old_end)
            else:
                individual_gap = old_start
            
            total_gap_removed += individual_gap
            
            # Novo tempo de início
            new_start = current_time
            
            # Atualizar segmento de áudio
            audio_seg['target_timerange']['start'] = new_start
            
            # Encontrar e ajustar legenda correspondente
            audio_mat_id = audio_seg.get('material_id', '')
            text_mat_id = audio_mat_to_text_mat.get(audio_mat_id)
            
            if text_mat_id:
                for text_seg in text_segments_sorted:
                    if text_seg.get('material_id') == text_mat_id:
                        text_seg['target_timerange']['start'] = new_start
                        text_seg['target_timerange']['duration'] = duration
                        adjustments.append({
                            'audio_id': audio_mat_id[:8] + '...',
                            'text_id': text_mat_id[:8] + '...',
                            'old_start': old_start / 1_000_000,
                            'new_start': new_start / 1_000_000,
                            'duration': duration / 1_000_000,
                            'gap_removed': individual_gap / 1_000_000
                        })
                        break
            
            current_time = new_start + duration
            prev_old_end = old_end
        
        # Consolidar em uma única track de áudio
        main_audio_track = audio_tracks[0]
        main_audio_track['segments'] = audio_segments_sorted
        
        # Remover tracks de áudio extras
        tracks_to_keep = []
        for track in self.data['tracks']:
            if track['type'] != 'audio':
                tracks_to_keep.append(track)
            elif track == main_audio_track:
                tracks_to_keep.append(track)
        
        self.data['tracks'] = tracks_to_keep
        
        # Atualizar duração do projeto
        old_duration = self.data.get('duration', 0)
        new_duration = current_time
        self.data['duration'] = new_duration
        
        return {
            'adjustments_count': len(adjustments),
            'audio_tracks_consolidated': len(audio_tracks),
            'total_gap_removed_seconds': total_gap_removed / 1_000_000,
            'old_duration_seconds': old_duration / 1_000_000,
            'new_duration_seconds': new_duration / 1_000_000,
            'reduction_seconds': (old_duration - new_duration) / 1_000_000,
            'adjustments': adjustments[:10]  # Primeiros 10 ajustes
        }
    
    def _find_main_video_track(self):
        """Retorna a track de vídeo principal (attribute=1 ou primeira encontrada)."""
        for track in self.data.get('tracks', []):
            if track.get('type') == 'video' and track.get('attribute', 0) == 1:
                return track
        for track in self.data.get('tracks', []):
            if track.get('type') == 'video':
                return track
        return None

    def _source_pos_at_target(self, target_time: int, video_segs_sorted: list) -> int:
        """Retorna a posição no material fonte correspondente a um tempo na timeline."""
        for seg in video_segs_sorted:
            t_start = seg['target_timerange']['start']
            t_end = t_start + seg['target_timerange']['duration']
            if t_start <= target_time <= t_end:
                offset = target_time - t_start
                return seg['source_timerange']['start'] + int(offset * seg.get('speed', 1.0))
        last = video_segs_sorted[-1]
        return last['source_timerange']['start'] + last['source_timerange']['duration']

    def get_video_audio_info(self) -> Dict:
        """Retorna informações de áudio/vídeo para preview do ajuste de velocidade."""
        if not self.data:
            raise RuntimeError("Projeto não carregado. Use load() primeiro.")

        audio_segs_raw = []
        for track in self.data['tracks']:
            if track['type'] == 'audio':
                for seg in track.get('segments', []):
                    audio_segs_raw.append(seg)
        audio_segs_raw.sort(key=lambda s: s['target_timerange']['start'])

        project_duration = self.data.get('duration', 0)
        main_video_track = self._find_main_video_track()
        video_segs = []
        total_video_source = 0
        if main_video_track:
            video_segs = sorted(
                main_video_track['segments'],
                key=lambda s: s['target_timerange']['start'],
            )
            total_video_source = sum(s['source_timerange']['duration'] for s in video_segs)

        total_audio_dur = sum(
            s['target_timerange']['duration'] for s in audio_segs_raw
        )

        # Sections: audio[i].start → audio[i+1].start (last → project_end)
        sections = []
        for i, seg in enumerate(audio_segs_raw):
            a_start = seg['target_timerange']['start']
            a_dur = seg['target_timerange']['duration']
            section_end = (
                audio_segs_raw[i + 1]['target_timerange']['start']
                if i + 1 < len(audio_segs_raw)
                else project_duration
            )
            section_dur = section_end - a_start

            if video_segs:
                src_start = self._source_pos_at_target(a_start, video_segs)
                src_end = self._source_pos_at_target(section_end, video_segs)
                src_dur = src_end - src_start
            else:
                src_dur = section_dur

            speed = src_dur / a_dur if a_dur > 0 else 1.0
            sections.append({
                'section_start_s': a_start / 1_000_000,
                'section_end_s': section_end / 1_000_000,
                'section_dur_s': section_dur / 1_000_000,
                'audio_dur_s': a_dur / 1_000_000,
                'gap_s': (section_dur - a_dur) / 1_000_000,
                'speed': round(speed, 2),
            })

        return {
            'audio_segments_count': len(audio_segs_raw),
            'total_audio_seconds': total_audio_dur / 1_000_000,
            'total_video_source_seconds': total_video_source / 1_000_000,
            'project_duration_seconds': project_duration / 1_000_000,
            'new_duration_seconds': total_audio_dur / 1_000_000,
            'reduction_seconds': (project_duration - total_audio_dur) / 1_000_000,
            'sections': sections,
        }

    def fit_video_to_audio(self) -> Dict:
        """
        Para cada compartimento [audio[i].start, audio[i+1].start), calcula a
        velocidade necessária para que o vídeo fique com a mesma duração do áudio
        correspondente. O projeto encurta para = duração total do áudio.
        Áudio e legendas são reposicionados consecutivamente (sem gaps).
        """
        if not self.data:
            raise RuntimeError("Projeto não carregado. Use load() primeiro.")

        # 1. Coletar segmentos de áudio e track de texto
        audio_segs_all = []
        text_track = None
        for track in self.data['tracks']:
            if track['type'] == 'audio':
                audio_segs_all.extend(track.get('segments', []))
            elif track['type'] == 'text':
                text_track = track

        if not audio_segs_all:
            raise ValueError("Nenhum segmento de áudio encontrado.")

        audio_segs_sorted = sorted(
            audio_segs_all, key=lambda s: s['target_timerange']['start']
        )

        # 2. Track de vídeo principal
        main_video_track = self._find_main_video_track()
        if not main_video_track or not main_video_track.get('segments'):
            raise ValueError("Nenhuma track de vídeo principal encontrada.")

        video_segs = sorted(
            main_video_track['segments'],
            key=lambda s: s['target_timerange']['start'],
        )
        project_duration = self.data['duration']

        # 3. Para cada compartimento: calcular posição no fonte e velocidade
        sections = []
        for i, audio_seg in enumerate(audio_segs_sorted):
            a_start = audio_seg['target_timerange']['start']
            a_dur = audio_seg['target_timerange']['duration']
            section_end = (
                audio_segs_sorted[i + 1]['target_timerange']['start']
                if i + 1 < len(audio_segs_sorted)
                else project_duration
            )
            src_start = self._source_pos_at_target(a_start, video_segs)
            src_end = self._source_pos_at_target(section_end, video_segs)
            src_dur = src_end - src_start
            speed = src_dur / a_dur if a_dur > 0 else 1.0
            sections.append({
                'src_start': src_start,
                'src_dur': src_dur,
                'audio_dur': a_dur,
                'speed': speed,
                'audio_seg': audio_seg,
            })

        # 4. Material de velocidade de referência
        ref_seg = video_segs[0]
        speed_mat_ids = {m['id'] for m in self.data.get('materials', {}).get('speeds', [])}
        original_speed_mat_id = None
        for ref in ref_seg.get('extra_material_refs', []):
            if ref in speed_mat_ids:
                original_speed_mat_id = ref
                break

        speed_mat_cache: Dict[float, str] = {}

        def _get_speed_mat(speed: float) -> Optional[str]:
            if original_speed_mat_id is None:
                return None
            key = round(speed, 8)
            if key in speed_mat_cache:
                return speed_mat_cache[key]
            new_id = str(_uuid_module.uuid4()).upper()
            self.data['materials']['speeds'].append(
                {"id": new_id, "type": "speed", "mode": 0, "speed": speed, "curve_speed": None}
            )
            speed_mat_cache[key] = new_id
            return new_id

        # 5. Criar novos segmentos de vídeo
        new_video_segments = []
        current_target = 0

        for sec in sections:
            new_seg = copy.deepcopy(ref_seg)
            new_seg['id'] = str(_uuid_module.uuid4()).upper()
            new_seg['target_timerange'] = {'start': current_target, 'duration': sec['audio_dur']}
            new_seg['source_timerange'] = {'start': sec['src_start'], 'duration': sec['src_dur']}
            new_seg['render_timerange'] = {'start': 0, 'duration': 0}
            new_seg['speed'] = sec['speed']
            new_seg['keyframe_refs'] = []
            new_seg['common_keyframes'] = []

            if original_speed_mat_id is not None:
                new_speed_mat_id = _get_speed_mat(sec['speed'])
                new_seg['extra_material_refs'] = [
                    new_speed_mat_id if r == original_speed_mat_id else r
                    for r in new_seg.get('extra_material_refs', [])
                ]

            new_video_segments.append(new_seg)
            current_target += sec['audio_dur']

        old_count = len(main_video_track['segments'])
        main_video_track['segments'] = new_video_segments

        # 6. Reposicionar áudio e legendas consecutivamente (sem gaps)
        audio_to_text_mat: Dict[str, str] = {}
        for audio_mat in self.data.get('materials', {}).get('audios', []):
            if audio_mat.get('text_id'):
                audio_to_text_mat[audio_mat['id']] = audio_mat['text_id']

        text_seg_by_mat: Dict[str, dict] = {}
        if text_track:
            for ts in text_track.get('segments', []):
                text_seg_by_mat[ts.get('material_id', '')] = ts

        current_target = 0
        for sec in sections:
            audio_seg = sec['audio_seg']
            audio_seg['target_timerange']['start'] = current_target

            audio_mat_id = audio_seg.get('material_id', '')
            text_mat_id = audio_to_text_mat.get(audio_mat_id)
            if text_mat_id and text_mat_id in text_seg_by_mat:
                text_seg_by_mat[text_mat_id]['target_timerange']['start'] = current_target
                text_seg_by_mat[text_mat_id]['target_timerange']['duration'] = sec['audio_dur']

            current_target += sec['audio_dur']

        # 7. Atualizar duração do projeto
        old_duration = self.data['duration']
        new_duration = sum(sec['audio_dur'] for sec in sections)
        self.data['duration'] = new_duration

        return {
            'old_segments': old_count,
            'new_segments': len(new_video_segments),
            'old_duration_seconds': old_duration / 1_000_000,
            'new_duration_seconds': new_duration / 1_000_000,
            'reduction_seconds': (old_duration - new_duration) / 1_000_000,
            'sections': [
                {
                    'num': i + 1,
                    'source_seconds': sec['src_dur'] / 1_000_000,
                    'audio_seconds': sec['audio_dur'] / 1_000_000,
                    'speed': round(sec['speed'], 2),
                }
                for i, sec in enumerate(sections)
            ],
        }

    def save(self, output_path: Optional[str] = None) -> str:
        """Salva o projeto modificado."""
        if not self.data:
            raise RuntimeError("Projeto não carregado.")
        
        save_path = Path(output_path) if output_path else self.draft_path
        
        with open(save_path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, separators=(',', ':'))
        
        return str(save_path)


