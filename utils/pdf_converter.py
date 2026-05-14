"""
Módulo para conversão de PDF para imagens.
Recorta páginas para proporção 16:9 e remove bordas.
"""

import os
import io
import zipfile
from pathlib import Path
from typing import List, Dict, Optional, Tuple

# Importações opcionais - verificadas em runtime
try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


class PDFConverter:
    """Classe para converter PDF em imagens com recorte 16:9."""
    
    def __init__(self, pdf_path: str):
        if not HAS_PYMUPDF:
            raise ImportError("PyMuPDF não está instalado. Execute: pip install PyMuPDF")
        if not HAS_PIL:
            raise ImportError("Pillow não está instalado. Execute: pip install Pillow")
        
        self.pdf_path = Path(pdf_path)
        self.doc = None
        
    def load(self) -> int:
        """Carrega o PDF e retorna o número de páginas."""
        if not self.pdf_path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {self.pdf_path}")
        
        self.doc = fitz.open(str(self.pdf_path))
        return len(self.doc)
    
    def get_info(self) -> Dict:
        """Retorna informações sobre o PDF."""
        if not self.doc:
            self.load()
        
        page = self.doc[0]
        rect = page.rect
        
        return {
            'page_count': len(self.doc),
            'page_width': rect.width,
            'page_height': rect.height,
            'filename': self.pdf_path.name
        }
    
    def convert_page(
        self, 
        page_index: int, 
        dpi: int = 200,
        target_ratio: float = 16/9,
        bottom_crop_percent: float = 0.03
    ) -> Image.Image:
        """
        Converte uma página do PDF em imagem com recorte.
        
        Args:
            page_index: Índice da página (0-based)
            dpi: Qualidade da renderização
            target_ratio: Proporção desejada (padrão 16:9)
            bottom_crop_percent: Percentual da borda inferior a remover
        
        Returns:
            Imagem PIL processada
        """
        if not self.doc:
            self.load()
        
        if page_index < 0 or page_index >= len(self.doc):
            raise ValueError(f"Índice de página inválido: {page_index}")
        
        page = self.doc[page_index]
        
        # Renderizar página
        pix = page.get_pixmap(dpi=dpi)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        
        width, height = img.size
        
        # 1. Remover borda inferior
        if bottom_crop_percent > 0:
            bottom_crop = int(height * (1 - bottom_crop_percent))
            img = img.crop((0, 0, width, bottom_crop))
        
        # 2. Ajustar para proporção desejada
        new_width, new_height = img.size
        current_ratio = new_width / new_height
        
        if current_ratio > target_ratio:
            # Imagem muito larga → cortar laterais
            target_width = int(new_height * target_ratio)
            left = (new_width - target_width) // 2
            img = img.crop((left, 0, left + target_width, new_height))
        else:
            # Imagem muito alta → cortar topo
            target_height = int(new_width / target_ratio)
            img = img.crop((0, 0, new_width, target_height))
        
        return img
    
    def convert_all(
        self,
        output_dir: str,
        dpi: int = 200,
        target_ratio: float = 16/9,
        bottom_crop_percent: float = 0.03,
        format: str = 'PNG',
        prefix: str = 'pagina_'
    ) -> List[Dict]:
        """
        Converte todas as páginas do PDF em imagens.
        
        Returns:
            Lista com informações de cada imagem gerada
        """
        if not self.doc:
            self.load()
        
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        results = []
        
        for i in range(len(self.doc)):
            img = self.convert_page(
                i, 
                dpi=dpi, 
                target_ratio=target_ratio,
                bottom_crop_percent=bottom_crop_percent
            )
            
            filename = f"{prefix}{i+1:03d}.{format.lower()}"
            filepath = output_path / filename
            
            img.save(filepath, format)
            
            results.append({
                'page': i + 1,
                'filename': filename,
                'path': str(filepath),
                'width': img.width,
                'height': img.height
            })
        
        return results
    
    def convert_to_zip(
        self,
        dpi: int = 200,
        target_ratio: float = 16/9,
        bottom_crop_percent: float = 0.03,
        format: str = 'PNG',
        prefix: str = 'pagina_'
    ) -> Tuple[bytes, int]:
        """
        Converte todas as páginas e retorna como ZIP em memória.
        
        Returns:
            Tuple (bytes do ZIP, número de imagens)
        """
        if not self.doc:
            self.load()
        
        zip_buffer = io.BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for i in range(len(self.doc)):
                img = self.convert_page(
                    i, 
                    dpi=dpi, 
                    target_ratio=target_ratio,
                    bottom_crop_percent=bottom_crop_percent
                )
                
                # Salvar imagem em memória
                img_buffer = io.BytesIO()
                img.save(img_buffer, format)
                img_buffer.seek(0)
                
                filename = f"{prefix}{i+1:03d}.{format.lower()}"
                zipf.writestr(filename, img_buffer.getvalue())
        
        zip_buffer.seek(0)
        return zip_buffer.getvalue(), len(self.doc)
    
    def close(self):
        """Fecha o documento PDF."""
        if self.doc:
            self.doc.close()
            self.doc = None
    
    def __enter__(self):
        self.load()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


