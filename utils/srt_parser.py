"""
Módulo para parsing e busca em arquivos SRT.
"""

import re
from pathlib import Path
from typing import List, Dict, Optional, Any


# Regex: índice, timestamps, texto (pode ter várias linhas até o próximo bloco)
_SRT_BLOCK_PATTERN = re.compile(
    r'(\d+)\s*\n'
    r'(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*\n'
    r'((?:(?!\d+\s*\n\d{2}:\d{2}:\d{2}).+\n?)*)',
    re.MULTILINE,
)


def parse_srt_content(content: str) -> List[Dict[str, Any]]:
    """
    Extrai legendas de uma string SRT (ordem preservada).
    Retorna lista de dicts com index, start_time, end_time, text.
    """
    if not content or not content.strip():
        return []

    raw = content.lstrip("\ufeff").strip()

    matches = _SRT_BLOCK_PATTERN.findall(raw)
    subtitles: List[Dict[str, Any]] = []

    for match in matches:
        index, start_time, end_time, text = match
        start_time = start_time.replace(".", ",")
        end_time = end_time.replace(".", ",")
        text = text.strip()

        subtitles.append(
            {
                "index": int(index),
                "start_time": start_time,
                "end_time": end_time,
                "text": text,
            }
        )

    return subtitles


class SRTParser:
    """Classe para parsear e buscar em arquivos SRT."""
    
    def __init__(self, srt_path: str):
        self.srt_path = Path(srt_path)
        self.subtitles: List[Dict] = []
        self._parse()
    
    def _parse(self):
        """Parseia o arquivo SRT."""
        if not self.srt_path.exists():
            raise FileNotFoundError(f"Arquivo SRT não encontrado: {self.srt_path}")
        
        # Tentar diferentes encodings
        content = None
        for encoding in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']:
            try:
                with open(self.srt_path, 'r', encoding=encoding) as f:
                    content = f.read()
                break
            except UnicodeDecodeError:
                continue
        
        if content is None:
            raise ValueError(f"Não foi possível ler o arquivo SRT: {self.srt_path}")

        self.subtitles = parse_srt_content(content)
    
    def search(self, query: str, limit: int = 10) -> List[Dict]:
        """
        Busca legendas que contenham o texto especificado.
        
        Args:
            query: Texto a buscar (case insensitive)
            limit: Número máximo de resultados
        
        Returns:
            Lista de legendas que contêm o texto
        """
        if not query or len(query) < 2:
            return []
        
        query_lower = query.lower()
        results = []
        
        for subtitle in self.subtitles:
            if query_lower in subtitle['text'].lower():
                results.append(subtitle)
                if len(results) >= limit:
                    break
        
        return results
    
    def search_by_start(self, query: str, limit: int = 10) -> List[Dict]:
        """
        Busca legendas que COMEÇAM com o texto especificado.
        
        Args:
            query: Texto inicial a buscar (case insensitive)
            limit: Número máximo de resultados
        
        Returns:
            Lista de legendas que começam com o texto
        """
        if not query or len(query) < 2:
            return []
        
        query_lower = query.lower()
        results = []
        
        for subtitle in self.subtitles:
            if subtitle['text'].lower().startswith(query_lower):
                results.append(subtitle)
                if len(results) >= limit:
                    break
        
        return results
    
    def get_all(self) -> List[Dict]:
        """Retorna todas as legendas."""
        return self.subtitles
    
    def get_by_index(self, index: int) -> Optional[Dict]:
        """Retorna a legenda pelo índice (1-based como no SRT)."""
        for subtitle in self.subtitles:
            if subtitle['index'] == index:
                return subtitle
        return None
    
    def get_last_end_time(self) -> Optional[str]:
        """Retorna o timestamp de fim da última legenda."""
        if not self.subtitles:
            return None
        return self.subtitles[-1]['end_time']
    
    def get_last_subtitle(self) -> Optional[Dict]:
        """Retorna a última legenda."""
        if not self.subtitles:
            return None
        return self.subtitles[-1]

