# Videos Tools

Aplicação Flask com ferramentas para edição e processamento de vídeos.

## Funcionalidades

### 🖼️ Sincronizar Imagem (Filmora)
Ajusta os tempos de exibição das imagens em projetos Filmora (.wfp):
- Carrega arquivo .wfp do projeto
- Exibe todas as imagens com suas durações atuais
- Permite editar o tempo de fim no formato SRT (HH:MM:SS,mmm)
- Busca automática de timestamps no arquivo SRT do projeto
- Última imagem automaticamente recebe o timestamp final do SRT
- Gera um novo arquivo .wfp com as alterações

### 🔊 Remover Gaps de Áudio (CapCut)
Remove espaços vazios entre áudios em projetos CapCut:
- Carrega arquivo draft_content.json do projeto
- Exibe informações sobre tracks de áudio e legendas
- Remove gaps automaticamente
- Ajusta legendas correspondentes
- Consolida múltiplas tracks de áudio em uma única
- Cria backup automático antes de modificar

### 📄 PDF para Imagens
Converte páginas de PDF em imagens para uso em vídeos:
- Upload de arquivo PDF
- Configuração de qualidade (DPI)
- Ajuste de proporção (16:9, 4:3, 1:1, 9:16)
- Recorte de bordas (útil para remover rodapés)
- Download em formato ZIP

## Instalação

1. Clone ou baixe este projeto

2. Crie um ambiente virtual (opcional, mas recomendado):
```bash
python -m venv venv
venv\Scripts\activate  # Windows
# ou
source venv/bin/activate  # Linux/Mac
```

3. Instale as dependências:
```bash
pip install -r requirements.txt
```

## Uso

1. Execute a aplicação:
```bash
python app.py
```

2. Acesse no navegador: http://localhost:5000

3. Selecione a rotina desejada no menu principal

## Estrutura do Projeto

```
.
├── app.py                      # Aplicação Flask principal
├── requirements.txt            # Dependências
├── README.md                   # Este arquivo
├── utils/
│   ├── __init__.py
│   ├── wfp_handler.py          # Manipulação de arquivos WFP (Filmora)
│   ├── timeline_editor.py      # Edição do timeline (Filmora)
│   ├── srt_parser.py           # Parser de arquivos SRT
│   ├── capcut_handler.py       # Manipulação de projetos CapCut
│   └── pdf_converter.py        # Conversão de PDF para imagens
└── templates/
    ├── base.html               # Template base
    ├── index.html              # Menu principal
    ├── sync_images.html        # Sincronizar Imagem
    ├── remove_audio_gaps.html  # Remover Gaps de Áudio
    └── pdf_to_images.html      # PDF para Imagens
```

## Notas sobre cada rotina

### Sincronizar Imagem (Filmora)
- Arquivos .wfp são arquivos ZIP contendo a estrutura do projeto
- O arquivo `timeline.wesproj` contém as informações das faixas e clips
- Os tempos são armazenados em unidades de 10.000.000 por segundo

### Remover Gaps de Áudio (CapCut)
- O arquivo `draft_content.json` está localizado em:
  `C:\Users\[usuario]\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft\[id_projeto]\`
- Um backup é criado automaticamente antes de qualquer modificação
- Múltiplas tracks de áudio são consolidadas em uma única

### PDF para Imagens
- Requer PyMuPDF e Pillow instalados
- Suporta diferentes qualidades (150, 200, 300 DPI)
- Remove bordas indesejadas (rodapés, marcas d'água)
- Ajusta automaticamente para a proporção desejada

## Requisitos

- Python 3.8+
- Flask 3.0+
- PyMuPDF 1.24+ (para conversão de PDF)
- Pillow 10.2+ (para processamento de imagens)
