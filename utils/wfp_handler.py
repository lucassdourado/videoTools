"""
Módulo para manipulação de arquivos WFP (Wondershare Filmora Project).
Arquivos WFP são arquivos ZIP com estrutura específica do Filmora.
"""

import zipfile
import tempfile
import shutil
import os
import json
from pathlib import Path


class WFPHandler:
    """Classe para manipular arquivos .wfp do Filmora."""
    
    def __init__(self, wfp_path: str):
        self.wfp_path = Path(wfp_path)
        self.temp_dir = None
        self.extracted_path = None
        
    def extract(self) -> str:
        """
        Extrai o arquivo WFP para um diretório temporário.
        Retorna o caminho do diretório extraído.
        """
        if not self.wfp_path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {self.wfp_path}")
        
        if not zipfile.is_zipfile(self.wfp_path):
            raise ValueError(f"O arquivo não é um arquivo WFP válido: {self.wfp_path}")
        
        # Criar diretório temporário
        self.temp_dir = tempfile.mkdtemp(prefix="wfp_editor_")
        self.extracted_path = Path(self.temp_dir) / "extracted"
        
        # Extrair o arquivo WFP
        with zipfile.ZipFile(self.wfp_path, 'r') as zip_ref:
            zip_ref.extractall(self.extracted_path)
        
        return str(self.extracted_path)
    
    def find_timeline(self) -> str:
        """
        Localiza o arquivo timeline.wesproj dentro do projeto extraído.
        Retorna o caminho completo do arquivo.
        """
        if not self.extracted_path:
            raise RuntimeError("O arquivo WFP precisa ser extraído primeiro.")
        
        # Procurar por timeline.wesproj recursivamente
        for root, dirs, files in os.walk(self.extracted_path):
            if "timeline.wesproj" in files:
                return os.path.join(root, "timeline.wesproj")
        
        raise FileNotFoundError("Arquivo timeline.wesproj não encontrado no projeto.")
    
    def find_medias_info(self) -> str:
        """
        Localiza o arquivo medias_info.json dentro do projeto extraído.
        Retorna o caminho completo do arquivo.
        """
        if not self.extracted_path:
            raise RuntimeError("O arquivo WFP precisa ser extraído primeiro.")
        
        for root, dirs, files in os.walk(self.extracted_path):
            if "medias_info.json" in files:
                return os.path.join(root, "medias_info.json")
        
        raise FileNotFoundError("Arquivo medias_info.json não encontrado no projeto.")
    
    def find_extra_json(self, timeline_path: str) -> str:
        """
        Localiza o arquivo extra.json na mesma pasta do timeline.
        """
        timeline_dir = Path(timeline_path).parent
        extra_path = timeline_dir / "extra.json"
        
        if extra_path.exists():
            return str(extra_path)
        
        raise FileNotFoundError("Arquivo extra.json não encontrado.")
    
    def find_srt_files(self, medias_info_path: str) -> list:
        """
        Localiza arquivos SRT referenciados no projeto.
        Retorna lista de caminhos para arquivos SRT encontrados.
        """
        srt_files = []
        
        try:
            with open(medias_info_path, 'r', encoding='utf-8') as f:
                medias_info = json.load(f)
            
            media_items = medias_info.get('media_items', {})
            
            for media_id, media_data in media_items.items():
                # media_type 16384 = arquivo de legenda (SRT)
                if media_data.get('media_type') == 16384:
                    download_url = media_data.get('download_url', '')
                    if download_url and download_url.lower().endswith('.srt'):
                        srt_files.append({
                            'id': media_id,
                            'name': media_data.get('name', 'Legenda'),
                            'path': download_url
                        })
        except Exception:
            pass
        
        return srt_files
    
    def save_as(self, output_path: str) -> str:
        """
        Salva o projeto modificado como um novo arquivo WFP.
        """
        if not self.extracted_path:
            raise RuntimeError("O arquivo WFP precisa ser extraído primeiro.")
        
        output_path = Path(output_path)
        
        # Garantir extensão .wfp
        if output_path.suffix.lower() != '.wfp':
            output_path = output_path.with_suffix('.wfp')
        
        # Criar o arquivo ZIP
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, dirs, files in os.walk(self.extracted_path):
                for file in files:
                    file_path = Path(root) / file
                    arcname = file_path.relative_to(self.extracted_path)
                    zipf.write(file_path, arcname)
        
        return str(output_path)
    
    def cleanup(self):
        """Remove o diretório temporário."""
        if self.temp_dir and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
            self.temp_dir = None
            self.extracted_path = None
    
    def __enter__(self):
        self.extract()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.cleanup()

