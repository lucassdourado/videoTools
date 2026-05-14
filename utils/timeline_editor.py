"""
Módulo para edição do timeline do Filmora.
Permite manipular os tempos de início e fim dos clips de imagem.
"""

import json
import base64
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple


class TimelineEditor:
    """Classe para editar o timeline de projetos Filmora."""
    
    # Constantes para conversão de tempo
    # O Filmora usa 10.000.000 unidades por segundo (não nanosegundos padrão)
    UNITS_PER_SECOND = 10_000_000
    UNITS_PER_MILLISECOND = 10_000
    
    def __init__(self, timeline_path: str, medias_info_path: str, extra_json_path: str):
        self.timeline_path = Path(timeline_path)
        self.medias_info_path = Path(medias_info_path)
        self.extra_json_path = Path(extra_json_path)
        
        self.timeline_data = None
        self.medias_info = None
        self.extra_data = None
        
        self._load_files()
    
    def _load_files(self):
        """Carrega os arquivos JSON necessários."""
        with open(self.timeline_path, 'r', encoding='utf-8') as f:
            self.timeline_data = json.load(f)
        
        with open(self.medias_info_path, 'r', encoding='utf-8') as f:
            self.medias_info = json.load(f)
        
        with open(self.extra_json_path, 'r', encoding='utf-8') as f:
            self.extra_data = json.load(f)
    
    def _decode_clip_uuid(self, user_data: List[Dict]) -> Optional[str]:
        """Decodifica o UUID do clip a partir do userData."""
        for item in user_data:
            if item.get('key') == 3:
                try:
                    decoded = base64.b64decode(item['data']).decode('utf-8')
                    # Remover caracteres nulos
                    return decoded.split('\x00')[0].strip()
                except Exception:
                    pass
        return None
    
    def _get_media_name(self, clip_uuid: str) -> Optional[str]:
        """Obtém o nome da mídia a partir do UUID do clip."""
        clip_info = self.extra_data.get('mediaClipsMapInfo', {}).get(clip_uuid)
        if not clip_info:
            return None
        
        media_id = clip_info.get('mediaId')
        if not media_id:
            return None
        
        media_info = self.medias_info.get('media_items', {}).get(media_id)
        if media_info:
            return media_info.get('name')
        
        return None
    
    def _get_media_type(self, clip_uuid: str) -> Optional[int]:
        """Obtém o tipo da mídia (16 = imagem)."""
        clip_info = self.extra_data.get('mediaClipsMapInfo', {}).get(clip_uuid)
        if not clip_info:
            return None
        
        media_id = clip_info.get('mediaId')
        if not media_id:
            return None
        
        media_info = self.medias_info.get('media_items', {}).get(media_id)
        if media_info:
            return media_info.get('media_type')
        
        return None
    
    def _units_to_srt_time(self, units: int) -> str:
        """Converte unidades Filmora para formato SRT (HH:MM:SS,mmm)."""
        total_ms = units // self.UNITS_PER_MILLISECOND
        
        hours = total_ms // 3600000
        minutes = (total_ms % 3600000) // 60000
        seconds = (total_ms % 60000) // 1000
        milliseconds = total_ms % 1000
        
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"
    
    def _srt_time_to_units(self, srt_time: str) -> int:
        """Converte formato SRT (HH:MM:SS,mmm) para unidades Filmora."""
        # Aceita formatos: HH:MM:SS,mmm ou HH:MM:SS.mmm
        srt_time = srt_time.replace('.', ',')
        
        pattern = r'(\d{2}):(\d{2}):(\d{2}),(\d{3})'
        match = re.match(pattern, srt_time.strip())
        
        if not match:
            raise ValueError(f"Formato de tempo inválido: {srt_time}. Use HH:MM:SS,mmm")
        
        hours, minutes, seconds, milliseconds = map(int, match.groups())
        
        total_ms = (hours * 3600000) + (minutes * 60000) + (seconds * 1000) + milliseconds
        return total_ms * self.UNITS_PER_MILLISECOND
    
    def get_image_clips(self) -> List[Dict]:
        """
        Obtém todos os clips de imagem do timeline.
        Retorna lista com informações de cada imagem.
        """
        images = []
        
        if not self.timeline_data:
            return images
        
        timeline_infos = self.timeline_data.get('timelineInfos', [])
        if not timeline_infos:
            return images
        
        track_infos = timeline_infos[0].get('trackInfos', [])
        
        for track_idx, track in enumerate(track_infos):
            # Track type 1 = vídeo/imagem, type 2 = áudio
            if track.get('trackType') != 1:
                continue
            
            clip_list = track.get('clipList', [])
            
            for clip_idx, clip in enumerate(clip_list):
                # Tipo 1 = imagem/vídeo, tipo 22 = legenda
                if clip.get('type') not in [1]:
                    continue
                
                user_data = clip.get('userData', [])
                clip_uuid = self._decode_clip_uuid(user_data)
                
                if not clip_uuid:
                    continue
                
                # Verificar se é imagem (media_type 16)
                media_type = self._get_media_type(clip_uuid)
                if media_type != 16:
                    continue
                
                media_name = self._get_media_name(clip_uuid) or "Desconhecido"
                
                tl_begin = clip.get('tlBegin', 0)
                tl_end = clip.get('tlEnd', 0)
                
                images.append({
                    'track_idx': track_idx,
                    'clip_idx': clip_idx,
                    'name': media_name,
                    'clip_uuid': clip_uuid,
                    'tl_begin': tl_begin,
                    'tl_end': tl_end,
                    'start_time': self._units_to_srt_time(tl_begin),
                    'end_time': self._units_to_srt_time(tl_end),
                    'duration_seconds': round((tl_end - tl_begin) / self.UNITS_PER_SECOND, 2)
                })
        
        # Ordenar por tempo de início
        images.sort(key=lambda x: x['tl_begin'])
        
        return images
    
    def update_image_times(self, updates: List[Dict]) -> bool:
        """
        Atualiza os tempos das imagens.
        
        Args:
            updates: Lista de dicts com 'track_idx', 'clip_idx' e 'end_time' (formato SRT)
        
        Returns:
            True se atualizado com sucesso
        """
        if not self.timeline_data:
            return False
        
        track_infos = self.timeline_data['timelineInfos'][0]['trackInfos']
        
        # Primeiro, converter todos os end_times para unidades Filmora e validar
        processed_updates = []
        for update in updates:
            try:
                end_units = self._srt_time_to_units(update['end_time'])
                processed_updates.append({
                    'track_idx': update['track_idx'],
                    'clip_idx': update['clip_idx'],
                    'end_units': end_units
                })
            except ValueError as e:
                raise ValueError(f"Erro no clip {update.get('clip_idx', '?')}: {e}")
        
        # Ordenar por clip_idx para processar em ordem
        processed_updates.sort(key=lambda x: x['clip_idx'])
        
        # Aplicar as atualizações
        current_start = 0
        
        for update in processed_updates:
            track_idx = update['track_idx']
            clip_idx = update['clip_idx']
            end_units = update['end_units']
            
            clip = track_infos[track_idx]['clipList'][clip_idx]
            
            # O início é o fim do clip anterior (ou 0 para o primeiro)
            clip['tlBegin'] = current_start
            clip['tlEnd'] = end_units
            
            # Próximo início é o fim deste clip
            current_start = end_units
        
        return True
    
    def save(self):
        """Salva as alterações no arquivo timeline."""
        with open(self.timeline_path, 'w', encoding='utf-8') as f:
            json.dump(self.timeline_data, f, ensure_ascii=False, separators=(',', ':'))

