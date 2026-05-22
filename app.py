"""
Videos Tools - Aplicação Flask para edição e processamento de vídeos.
Suporta: Filmora (.wfp), CapCut, conversão PDF para imagens, etc.
"""

import os
import tempfile
import shutil
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, session, jsonify
from werkzeug.utils import secure_filename

import re
import mimetypes

from utils.wfp_handler import WFPHandler
from utils.timeline_editor import TimelineEditor
from utils.srt_parser import SRTParser
from utils.capcut_handler import CapCutHandler
from utils.pdf_converter import PDFConverter
from utils.text_to_srt import text_to_srt_with_stats
from utils.srt_to_txt import srt_to_flowing_txt
from utils.srt_adjusted import merge_srt_by_char_limit
from utils.video_cutter import (
    check_ffmpeg, get_video_info, parse_timestamps_text,
    format_timestamp, cut_video, zip_output_files,
)

app = Flask(__name__)
app.secret_key = 'filmora-editor-secret-key-change-in-production'

# Configurações
UPLOAD_FOLDER = tempfile.mkdtemp(prefix="videos_tools_")
ALLOWED_EXTENSIONS_WFP = {'wfp'}
ALLOWED_EXTENSIONS_PDF = {'pdf'}
ALLOWED_EXTENSIONS_SRT = {'srt'}
ALLOWED_EXTENSIONS_VIDEO = {'mp4', 'mov', 'avi', 'mkv', 'webm', 'm4v', 'flv', 'wmv', 'mpeg', 'mpg', '3gp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB max


def allowed_file(filename, allowed_extensions):
    """Verifica se a extensão do arquivo é permitida."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_extensions


def cleanup_old_sessions():
    """Limpa arquivos temporários antigos."""
    try:
        for item in Path(UPLOAD_FOLDER).iterdir():
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
    except Exception:
        pass


@app.route('/')
def index():
    """Página inicial com menu de opções."""
    menu_items = [
        {
            'id': 'sync_images',
            'name': 'Sincronizar Imagem',
            'description': 'Ajuste os tempos de exibição das imagens no projeto Filmora',
            'icon': '🖼️',
            'url': url_for('sync_images'),
            'category': 'Filmora'
        },
        {
            'id': 'remove_audio_gaps',
            'name': 'Remover Gaps de Áudio',
            'description': 'Remove espaços vazios entre áudios em projetos CapCut',
            'icon': '🔊',
            'url': url_for('remove_audio_gaps'),
            'category': 'CapCut'
        },
        {
            'id': 'fit_video_to_audio',
            'name': 'Ajustar Vídeo ao Áudio',
            'description': 'Divide o vídeo nos limites do áudio e acelera as regiões sem fala',
            'icon': '⚡',
            'url': url_for('fit_video_to_audio'),
            'category': 'CapCut'
        },
        {
            'id': 'pdf_to_images',
            'name': 'PDF para Imagens',
            'description': 'Converte páginas de PDF em imagens 16:9 para vídeos',
            'icon': '📄',
            'url': url_for('pdf_to_images'),
            'category': 'Conversão'
        },
        {
            'id': 'text_to_srt',
            'name': 'Texto para SRT',
            'description': 'Gere legendas SRT a partir de linhas de texto e parâmetros de narração',
            'icon': '📝',
            'url': url_for('text_to_srt'),
            'category': 'Conversão'
        },
        {
            'id': 'srt_to_txt',
            'name': 'SRT para TXT',
            'description': 'Extraia texto corrido de um SRT, sem tempos e com pontuação preservada',
            'icon': '📃',
            'url': url_for('srt_to_txt'),
            'category': 'Conversão'
        },
        {
            'id': 'srt_adjusted',
            'name': 'SRT Ajustado',
            'description': 'Mescla blocos de legenda consecutivos até um limite de caracteres',
            'icon': '✂️',
            'url': url_for('srt_adjusted'),
            'category': 'Conversão'
        },
        {
            'id': 'cut_video',
            'name': 'Cortar Vídeo',
            'description': 'Divide um vídeo longo em partes definindo os pontos de corte com preview interativo',
            'icon': '🎞️',
            'url': url_for('cut_video'),
            'category': 'Vídeo'
        },
    ]
    return render_template('index.html', menu_items=menu_items)


@app.route('/sync-images', methods=['GET', 'POST'])
def sync_images():
    """Rotina de Sincronizar Imagem."""
    if request.method == 'GET':
        # Limpar dados da sessão anterior
        session.pop('wfp_session_path', None)
        session.pop('timeline_path', None)
        session.pop('medias_path', None)
        session.pop('extra_path', None)
        return render_template('sync_images.html', step='upload')
    
    return redirect(url_for('sync_images'))


@app.route('/sync-images/upload', methods=['POST'])
def sync_images_upload():
    """Processa o upload do arquivo WFP."""
    if 'file' not in request.files:
        flash('Nenhum arquivo selecionado', 'error')
        return redirect(url_for('sync_images'))
    
    file = request.files['file']
    
    if file.filename == '':
        flash('Nenhum arquivo selecionado', 'error')
        return redirect(url_for('sync_images'))
    
    if not allowed_file(file.filename, ALLOWED_EXTENSIONS_WFP):
        flash('Tipo de arquivo não permitido. Use arquivos .wfp', 'error')
        return redirect(url_for('sync_images'))
    
    try:
        # Criar diretório para esta sessão
        session_id = os.urandom(8).hex()
        session_path = Path(UPLOAD_FOLDER) / session_id
        session_path.mkdir(parents=True, exist_ok=True)
        
        # Salvar o arquivo
        filename = secure_filename(file.filename)
        wfp_path = session_path / filename
        file.save(wfp_path)
        
        # Extrair o WFP
        handler = WFPHandler(str(wfp_path))
        extracted_path = handler.extract()
        
        # Localizar arquivos necessários
        timeline_path = handler.find_timeline()
        medias_path = handler.find_medias_info()
        extra_path = handler.find_extra_json(timeline_path)
        
        # Localizar arquivos SRT
        srt_files = handler.find_srt_files(medias_path)
        srt_path = None
        if srt_files:
            # Usar o primeiro SRT encontrado
            srt_path = srt_files[0]['path']
        
        # Salvar na sessão
        session['wfp_session_path'] = str(session_path)
        session['extracted_path'] = extracted_path
        session['timeline_path'] = timeline_path
        session['medias_path'] = medias_path
        session['extra_path'] = extra_path
        session['original_filename'] = filename
        session['srt_path'] = srt_path
        
        flash('Arquivo carregado com sucesso!', 'success')
        return redirect(url_for('sync_images_edit'))
        
    except FileNotFoundError as e:
        flash(f'Erro ao processar arquivo: {str(e)}', 'error')
        return redirect(url_for('sync_images'))
    except Exception as e:
        flash(f'Erro inesperado: {str(e)}', 'error')
        return redirect(url_for('sync_images'))


@app.route('/sync-images/edit', methods=['GET'])
def sync_images_edit():
    """Exibe a página de edição das imagens."""
    if 'timeline_path' not in session:
        flash('Nenhum projeto carregado. Faça o upload primeiro.', 'error')
        return redirect(url_for('sync_images'))
    
    try:
        editor = TimelineEditor(
            session['timeline_path'],
            session['medias_path'],
            session['extra_path']
        )
        
        images = editor.get_image_clips()
        
        if not images:
            flash('Nenhuma imagem encontrada no projeto.', 'warning')
        
        # Verificar se tem SRT disponível e obter último timestamp
        has_srt = session.get('srt_path') is not None
        last_srt_time = None
        
        if has_srt:
            try:
                srt_parser = SRTParser(session['srt_path'])
                last_srt_time = srt_parser.get_last_end_time()
            except Exception:
                pass
        
        # Atualizar automaticamente a última imagem com o último timestamp do SRT
        if images and last_srt_time:
            images[-1]['end_time'] = last_srt_time
        
        return render_template(
            'sync_images.html',
            step='edit',
            images=images,
            filename=session.get('original_filename', 'projeto.wfp'),
            has_srt=has_srt,
            last_srt_time=last_srt_time
        )
        
    except Exception as e:
        flash(f'Erro ao ler o projeto: {str(e)}', 'error')
        return redirect(url_for('sync_images'))


@app.route('/sync-images/save', methods=['POST'])
def sync_images_save():
    """Salva as alterações e gera o novo arquivo WFP."""
    if 'timeline_path' not in session:
        flash('Nenhum projeto carregado.', 'error')
        return redirect(url_for('sync_images'))
    
    try:
        editor = TimelineEditor(
            session['timeline_path'],
            session['medias_path'],
            session['extra_path']
        )
        
        # Obter as imagens atuais para saber track_idx e clip_idx
        images = editor.get_image_clips()
        
        # Preparar as atualizações
        updates = []
        for i, image in enumerate(images):
            end_time = request.form.get(f'end_time_{i}')
            if end_time:
                updates.append({
                    'track_idx': image['track_idx'],
                    'clip_idx': image['clip_idx'],
                    'end_time': end_time
                })
        
        if not updates:
            flash('Nenhuma alteração para salvar.', 'warning')
            return redirect(url_for('sync_images_edit'))
        
        # Aplicar as atualizações
        editor.update_image_times(updates)
        editor.save()
        
        # Gerar o novo arquivo WFP
        extracted_path = session['extracted_path']
        original_filename = session.get('original_filename', 'projeto.wfp')
        output_filename = original_filename.replace('.wfp', '_editado.wfp')
        output_path = Path(session['wfp_session_path']) / output_filename
        
        # Criar o novo WFP
        handler = WFPHandler.__new__(WFPHandler)
        handler.extracted_path = Path(extracted_path)
        handler.temp_dir = None
        final_path = handler.save_as(str(output_path))
        
        session['output_path'] = final_path
        session['output_filename'] = output_filename
        
        flash('Projeto salvo com sucesso!', 'success')
        return redirect(url_for('sync_images_download'))
        
    except ValueError as e:
        flash(f'Erro de validação: {str(e)}', 'error')
        return redirect(url_for('sync_images_edit'))
    except Exception as e:
        flash(f'Erro ao salvar: {str(e)}', 'error')
        return redirect(url_for('sync_images_edit'))


@app.route('/sync-images/download')
def sync_images_download():
    """Página de download do arquivo processado."""
    if 'output_path' not in session:
        flash('Nenhum arquivo para baixar.', 'error')
        return redirect(url_for('sync_images'))
    
    return render_template(
        'sync_images.html',
        step='download',
        filename=session.get('output_filename', 'projeto_editado.wfp')
    )


@app.route('/sync-images/download-file')
def sync_images_download_file():
    """Faz o download do arquivo WFP editado."""
    if 'output_path' not in session:
        flash('Nenhum arquivo para baixar.', 'error')
        return redirect(url_for('sync_images'))
    
    output_path = session['output_path']
    output_filename = session.get('output_filename', 'projeto_editado.wfp')
    
    return send_file(
        output_path,
        as_attachment=True,
        download_name=output_filename,
        mimetype='application/octet-stream'
    )


@app.route('/sync-images/search-srt', methods=['POST'])
def sync_images_search_srt():
    """Busca legendas no arquivo SRT."""
    if 'srt_path' not in session or not session['srt_path']:
        return jsonify({'error': 'Nenhum arquivo SRT disponível'}), 400
    
    data = request.get_json()
    query = data.get('query', '').strip()
    
    if len(query) < 2:
        return jsonify({'error': 'Digite pelo menos 2 caracteres'}), 400
    
    try:
        srt_parser = SRTParser(session['srt_path'])
        
        # Buscar legendas que contêm o texto
        results = srt_parser.search(query, limit=10)
        
        return jsonify({
            'results': results,
            'count': len(results)
        })
        
    except FileNotFoundError:
        return jsonify({'error': 'Arquivo SRT não encontrado'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================================================
# ROTINA: Remover Gaps de Áudio (CapCut)
# =============================================================================

@app.route('/remove-audio-gaps', methods=['GET'])
def remove_audio_gaps():
    """Página inicial da rotina de remoção de gaps."""
    session.pop('capcut_path', None)
    session.pop('capcut_info', None)
    return render_template('remove_audio_gaps.html', step='upload')


@app.route('/remove-audio-gaps/upload', methods=['POST'])
def remove_gaps_upload():
    """Carrega o arquivo draft_content.json do CapCut."""
    file_path = request.form.get('file_path', '').strip()
    
    if not file_path:
        flash('Por favor, informe o caminho do arquivo.', 'error')
        return redirect(url_for('remove_audio_gaps'))
    
    try:
        handler = CapCutHandler(file_path)
        handler.load()
        info = handler.get_tracks_info()
        
        session['capcut_path'] = file_path
        session['capcut_info'] = info
        
        return render_template('remove_audio_gaps.html', step='preview', info=info)
        
    except FileNotFoundError:
        flash('Arquivo não encontrado. Verifique o caminho.', 'error')
        return redirect(url_for('remove_audio_gaps'))
    except Exception as e:
        flash(f'Erro ao carregar arquivo: {str(e)}', 'error')
        return redirect(url_for('remove_audio_gaps'))


@app.route('/remove-audio-gaps/process', methods=['POST'])
def remove_gaps_process():
    """Processa a remoção de gaps."""
    if 'capcut_path' not in session:
        flash('Nenhum projeto carregado.', 'error')
        return redirect(url_for('remove_audio_gaps'))
    
    try:
        handler = CapCutHandler(session['capcut_path'])
        handler.load()
        
        # Criar backup
        backup_path = handler.create_backup()
        
        # Processar
        result = handler.remove_audio_gaps()
        
        # Salvar
        handler.save()
        
        return render_template(
            'remove_audio_gaps.html',
            step='result',
            result=result,
            backup_path=backup_path
        )
        
    except Exception as e:
        flash(f'Erro ao processar: {str(e)}', 'error')
        return redirect(url_for('remove_audio_gaps'))


# =============================================================================
# ROTINA: Ajustar Vídeo ao Áudio (CapCut)
# =============================================================================

@app.route('/fit-video-to-audio', methods=['GET'])
def fit_video_to_audio():
    """Página inicial da rotina de ajuste de vídeo ao áudio."""
    session.pop('fit_capcut_path', None)
    session.pop('fit_capcut_info', None)
    return render_template('fit_video_to_audio.html', step='upload')


@app.route('/fit-video-to-audio/upload', methods=['POST'])
def fit_video_upload():
    """Carrega o arquivo draft_content.json e exibe preview."""
    file_path = request.form.get('file_path', '').strip()

    if not file_path:
        flash('Por favor, informe o caminho do arquivo.', 'error')
        return redirect(url_for('fit_video_to_audio'))

    try:
        handler = CapCutHandler(file_path)
        handler.load()
        info = handler.get_video_audio_info()

        session['fit_capcut_path'] = file_path
        session['fit_capcut_info'] = info

        return render_template('fit_video_to_audio.html', step='preview', info=info)

    except FileNotFoundError:
        flash('Arquivo não encontrado. Verifique o caminho.', 'error')
        return redirect(url_for('fit_video_to_audio'))
    except Exception as e:
        flash(f'Erro ao carregar arquivo: {str(e)}', 'error')
        return redirect(url_for('fit_video_to_audio'))


@app.route('/fit-video-to-audio/process', methods=['POST'])
def fit_video_process():
    """Executa o ajuste de velocidade do vídeo."""
    if 'fit_capcut_path' not in session:
        flash('Nenhum projeto carregado.', 'error')
        return redirect(url_for('fit_video_to_audio'))

    try:
        handler = CapCutHandler(session['fit_capcut_path'])
        handler.load()

        backup_path = handler.create_backup()
        result = handler.fit_video_to_audio()
        handler.save()

        return render_template(
            'fit_video_to_audio.html',
            step='result',
            result=result,
            backup_path=backup_path,
        )

    except Exception as e:
        flash(f'Erro ao processar: {str(e)}', 'error')
        return redirect(url_for('fit_video_to_audio'))


# =============================================================================
# ROTINA: PDF para Imagens
# =============================================================================

@app.route('/pdf-to-images', methods=['GET'])
def pdf_to_images():
    """Página inicial da conversão PDF para imagens."""
    session.pop('pdf_path', None)
    session.pop('pdf_info', None)
    session.pop('pdf_zip', None)
    return render_template('pdf_to_images.html', step='upload')


@app.route('/pdf-to-images/upload', methods=['POST'])
def pdf_upload():
    """Upload do arquivo PDF."""
    if 'file' not in request.files:
        flash('Nenhum arquivo selecionado', 'error')
        return redirect(url_for('pdf_to_images'))
    
    file = request.files['file']
    
    if file.filename == '':
        flash('Nenhum arquivo selecionado', 'error')
        return redirect(url_for('pdf_to_images'))
    
    if not allowed_file(file.filename, ALLOWED_EXTENSIONS_PDF):
        flash('Tipo de arquivo não permitido. Use arquivos .pdf', 'error')
        return redirect(url_for('pdf_to_images'))
    
    try:
        # Criar diretório para esta sessão
        session_id = os.urandom(8).hex()
        session_path = Path(UPLOAD_FOLDER) / session_id
        session_path.mkdir(parents=True, exist_ok=True)
        
        # Salvar o arquivo
        filename = secure_filename(file.filename)
        pdf_path = session_path / filename
        file.save(pdf_path)
        
        # Obter informações do PDF
        converter = PDFConverter(str(pdf_path))
        info = converter.get_info()
        converter.close()
        
        session['pdf_session_path'] = str(session_path)
        session['pdf_path'] = str(pdf_path)
        session['pdf_info'] = info
        
        return render_template('pdf_to_images.html', step='config', info=info)
        
    except ImportError as e:
        flash(f'Dependência não instalada: {str(e)}', 'error')
        return redirect(url_for('pdf_to_images'))
    except Exception as e:
        flash(f'Erro ao carregar PDF: {str(e)}', 'error')
        return redirect(url_for('pdf_to_images'))


@app.route('/pdf-to-images/convert', methods=['POST'])
def pdf_convert():
    """Converte o PDF para imagens."""
    if 'pdf_path' not in session:
        flash('Nenhum PDF carregado.', 'error')
        return redirect(url_for('pdf_to_images'))
    
    try:
        # Obter parâmetros
        dpi = int(request.form.get('dpi', 200))
        ratio_str = request.form.get('ratio', '16:9')
        format_str = request.form.get('format', 'PNG')
        bottom_crop = float(request.form.get('bottom_crop', 3)) / 100
        prefix = request.form.get('prefix', 'pagina_')
        
        # Converter ratio string para float
        ratio_parts = ratio_str.split(':')
        target_ratio = float(ratio_parts[0]) / float(ratio_parts[1])
        
        # Converter
        converter = PDFConverter(session['pdf_path'])
        zip_data, count = converter.convert_to_zip(
            dpi=dpi,
            target_ratio=target_ratio,
            bottom_crop_percent=bottom_crop,
            format=format_str,
            prefix=prefix
        )
        converter.close()
        
        # Salvar ZIP na sessão
        zip_filename = Path(session['pdf_info']['filename']).stem + '_imagens.zip'
        zip_path = Path(session['pdf_session_path']) / zip_filename
        
        with open(zip_path, 'wb') as f:
            f.write(zip_data)
        
        session['pdf_zip_path'] = str(zip_path)
        session['pdf_zip_filename'] = zip_filename
        
        return render_template(
            'pdf_to_images.html',
            step='download',
            result={'count': count, 'filename': zip_filename}
        )
        
    except Exception as e:
        flash(f'Erro ao converter: {str(e)}', 'error')
        return redirect(url_for('pdf_to_images'))


@app.route('/pdf-to-images/download')
def pdf_download_zip():
    """Download do ZIP com as imagens."""
    if 'pdf_zip_path' not in session:
        flash('Nenhum arquivo para baixar.', 'error')
        return redirect(url_for('pdf_to_images'))
    
    return send_file(
        session['pdf_zip_path'],
        as_attachment=True,
        download_name=session.get('pdf_zip_filename', 'imagens.zip'),
        mimetype='application/zip'
    )


# =============================================================================
# ROTINA: Texto para SRT
# =============================================================================


def _clamp(value, low, high, default, cast):
    try:
        v = cast(value)
        return max(low, min(high, v))
    except (TypeError, ValueError):
        return default


@app.route('/text-to-srt', methods=['GET', 'POST'])
def text_to_srt():
    """Conversor de texto em linhas para arquivo SRT."""
    defaults = {
        'input_text': '',
        'max_chars': 400,
        'chars_per_second': 12.0,
        'gap': 1.5,
        'min_duration': 1.0,
        'srt_output': '',
        'stats': None,
    }
    if request.method == 'GET':
        return render_template('text_to_srt.html', **defaults)

    input_text = request.form.get('input_text', '') or ''
    max_chars = _clamp(request.form.get('max_chars'), 30, 400, 400, int)
    chars_per_second = _clamp(request.form.get('chars_per_second'), 10, 25, 12.0, float)
    gap = _clamp(request.form.get('gap'), 0, 60, 1.5, float)
    min_duration = _clamp(request.form.get('min_duration'), 0.5, 3.0, 1.0, float)

    if not input_text.strip():
        flash('Insira algum texto para converter.', 'error')
        return render_template(
            'text_to_srt.html',
            input_text=input_text,
            max_chars=max_chars,
            chars_per_second=chars_per_second,
            gap=gap,
            min_duration=min_duration,
            srt_output='',
            stats=None,
        )

    srt_output, meta = text_to_srt_with_stats(
        input_text,
        max_chars=max_chars,
        chars_per_second=chars_per_second,
        gap=gap,
        min_duration=min_duration,
    )

    stats = None
    if meta:
        ts = meta['total_seconds']
        stats = {
            'subtitle_count': meta['subtitle_count'],
            'total_min': int(ts // 60),
            'total_sec': int(ts % 60),
        }

    return render_template(
        'text_to_srt.html',
        input_text=input_text,
        max_chars=max_chars,
        chars_per_second=chars_per_second,
        gap=gap,
        min_duration=min_duration,
        srt_output=srt_output,
        stats=stats,
    )


# =============================================================================
# ROTINA: SRT para TXT
# =============================================================================


def _read_srt_bytes(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


@app.route('/srt-to-txt', methods=['GET', 'POST'])
def srt_to_txt():
    """Conversor SRT → texto corrido."""
    defaults = {
        "srt_input": "",
        "txt_output": "",
        "cue_count": None,
    }
    if request.method == "GET":
        return render_template("srt_to_txt.html", **defaults)

    srt_input = (request.form.get("srt_input") or "").strip()
    uploaded = request.files.get("file")

    if uploaded and uploaded.filename and allowed_file(uploaded.filename, ALLOWED_EXTENSIONS_SRT):
        srt_input = _read_srt_bytes(uploaded.read()).strip()
    elif uploaded and uploaded.filename:
        flash("Envie um arquivo .srt ou cole o conteúdo no campo de texto.", "error")
        return render_template(
            "srt_to_txt.html",
            srt_input=request.form.get("srt_input") or "",
            txt_output="",
            cue_count=None,
        )

    if not srt_input:
        flash("Cole o conteúdo SRT ou envie um arquivo .srt.", "error")
        return render_template("srt_to_txt.html", **defaults)

    txt_output, cue_count = srt_to_flowing_txt(srt_input)
    if cue_count == 0:
        flash("Não foi possível encontrar blocos SRT válidos. Verifique o formato.", "error")
        return render_template(
            "srt_to_txt.html",
            srt_input=srt_input,
            txt_output="",
            cue_count=None,
        )

    return render_template(
        "srt_to_txt.html",
        srt_input=srt_input,
        txt_output=txt_output,
        cue_count=cue_count,
    )


# =============================================================================
# ROTINA: SRT Ajustado
# =============================================================================


@app.route('/srt-adjusted', methods=['GET', 'POST'])
def srt_adjusted():
    """Conversor SRT → SRT com blocos mesclados por limite de caracteres."""
    defaults = {
        "srt_input": "",
        "srt_output": "",
        "char_limit": 400,
        "original_count": None,
        "merged_count": None,
    }
    if request.method == "GET":
        return render_template("srt_adjusted.html", **defaults)

    srt_input = (request.form.get("srt_input") or "").strip()
    uploaded = request.files.get("file")

    try:
        char_limit = int(request.form.get("char_limit") or 400)
        char_limit = max(10, min(char_limit, 10000))
    except (ValueError, TypeError):
        char_limit = 400

    if uploaded and uploaded.filename and allowed_file(uploaded.filename, ALLOWED_EXTENSIONS_SRT):
        srt_input = _read_srt_bytes(uploaded.read()).strip()
    elif uploaded and uploaded.filename:
        flash("Envie um arquivo .srt ou cole o conteúdo no campo de texto.", "error")
        return render_template(
            "srt_adjusted.html",
            srt_input=request.form.get("srt_input") or "",
            srt_output="",
            char_limit=char_limit,
            original_count=None,
            merged_count=None,
        )

    if not srt_input:
        flash("Cole o conteúdo SRT ou envie um arquivo .srt.", "error")
        return render_template("srt_adjusted.html", **defaults)

    srt_output, original_count, merged_count = merge_srt_by_char_limit(srt_input, char_limit)
    if original_count == 0:
        flash("Não foi possível encontrar blocos SRT válidos. Verifique o formato.", "error")
        return render_template(
            "srt_adjusted.html",
            srt_input=srt_input,
            srt_output="",
            char_limit=char_limit,
            original_count=None,
            merged_count=None,
        )

    return render_template(
        "srt_adjusted.html",
        srt_input=srt_input,
        srt_output=srt_output,
        char_limit=char_limit,
        original_count=original_count,
        merged_count=merged_count,
    )


# =============================================================================
# ROTINA: Cortar Vídeo
# =============================================================================

def _serve_video_with_range(video_path: str):
    """Serve um arquivo de vídeo com suporte a Range requests (necessário para seeking no HTML5)."""
    file_size = os.path.getsize(video_path)
    ext = Path(video_path).suffix.lower()
    mime = mimetypes.guess_type(video_path)[0] or 'video/mp4'

    range_header = request.headers.get('Range')

    def stream_file(start, end):
        with open(video_path, 'rb') as f:
            f.seek(start)
            remaining = end - start + 1
            chunk = 65536
            while remaining > 0:
                data = f.read(min(chunk, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    if not range_header:
        from flask import Response
        resp = Response(stream_file(0, file_size - 1), status=200, mimetype=mime, direct_passthrough=True)
        resp.headers['Content-Length'] = file_size
        resp.headers['Accept-Ranges'] = 'bytes'
        return resp

    m = re.search(r'bytes=(\d*)-(\d*)', range_header)
    byte1 = int(m.group(1)) if m.group(1) else 0
    byte2 = int(m.group(2)) if m.group(2) else file_size - 1
    byte2 = min(byte2, file_size - 1)
    length = byte2 - byte1 + 1

    from flask import Response
    resp = Response(stream_file(byte1, byte2), status=206, mimetype=mime, direct_passthrough=True)
    resp.headers['Content-Range']  = f'bytes {byte1}-{byte2}/{file_size}'
    resp.headers['Accept-Ranges']  = 'bytes'
    resp.headers['Content-Length'] = length
    return resp


@app.route('/cortar-video', methods=['GET'])
def cut_video():
    """Página inicial — upload do vídeo e timestamps."""
    for k in ('cut_video_path', 'cut_video_info', 'cut_video_stem', 'cut_video_ext',
              'cut_initial_cuts', 'cut_zip_path', 'cut_zip_filename', 'cut_parts_info',
              'cut_video_mime'):
        session.pop(k, None)
    return render_template('cortar_video.html', step='upload', ffmpeg_ok=check_ffmpeg())


@app.route('/cortar-video/upload', methods=['POST'])
def cut_video_upload():
    """Salva o vídeo e valida os timestamps, redireciona para preview."""
    if 'file' not in request.files:
        flash('Nenhum arquivo selecionado.', 'error')
        return redirect(url_for('cut_video'))

    file = request.files['file']
    if file.filename == '':
        flash('Nenhum arquivo selecionado.', 'error')
        return redirect(url_for('cut_video'))

    if not allowed_file(file.filename, ALLOWED_EXTENSIONS_VIDEO):
        flash('Formato não suportado. Use MP4, MOV, AVI, MKV ou WebM.', 'error')
        return redirect(url_for('cut_video'))

    timestamps_raw = request.form.get('timestamps', '').strip()
    if not timestamps_raw:
        flash('Informe pelo menos um ponto de corte.', 'error')
        return redirect(url_for('cut_video'))

    if not check_ffmpeg():
        flash('FFmpeg não encontrado. Instale o FFmpeg e adicione ao PATH.', 'error')
        return redirect(url_for('cut_video'))

    try:
        cut_times = parse_timestamps_text(timestamps_raw)
    except ValueError as e:
        flash(f'Erro nos timestamps: {e}', 'error')
        return redirect(url_for('cut_video'))

    try:
        session_id  = os.urandom(8).hex()
        session_dir = Path(UPLOAD_FOLDER) / session_id
        session_dir.mkdir(parents=True, exist_ok=True)

        filename = secure_filename(file.filename)
        video_path = session_dir / filename
        file.save(video_path)

        info = get_video_info(str(video_path))

        # Filtrar cortes fora do range do vídeo
        cut_times = [t for t in cut_times if 0 < t < info['duration']]
        if not cut_times:
            flash('Todos os timestamps estão fora da duração do vídeo.', 'error')
            return redirect(url_for('cut_video'))

        ext  = Path(filename).suffix.lower()
        stem = Path(filename).stem
        mime = mimetypes.guess_type(filename)[0] or 'video/mp4'

        session['cut_video_path']  = str(video_path)
        session['cut_video_info']  = info
        session['cut_video_stem']  = stem
        session['cut_video_ext']   = ext
        session['cut_video_mime']  = mime
        session['cut_initial_cuts'] = cut_times

        return render_template(
            'cortar_video.html',
            step='preview',
            video_info=info,
            video_mime=mime,
            video_stem=stem,
            initial_cuts=cut_times,
        )

    except RuntimeError as e:
        flash(f'Erro ao ler o vídeo: {e}', 'error')
        return redirect(url_for('cut_video'))
    except Exception as e:
        flash(f'Erro inesperado: {e}', 'error')
        return redirect(url_for('cut_video'))


@app.route('/cortar-video/video')
def cut_video_stream():
    """Transmite o vídeo com suporte a Range requests para o player HTML5."""
    video_path = session.get('cut_video_path', '')
    if not video_path or not Path(video_path).exists():
        return 'Vídeo não encontrado', 404
    return _serve_video_with_range(video_path)


@app.route('/cortar-video/process', methods=['POST'])
def cut_video_process():
    """Executa os cortes via FFmpeg e empacota em ZIP."""
    video_path = session.get('cut_video_path', '')
    if not video_path or not Path(video_path).exists():
        flash('Sessão expirada. Faça o upload novamente.', 'error')
        return redirect(url_for('cut_video'))

    timestamps_raw = request.form.get('timestamps', '').strip()
    if not timestamps_raw:
        flash('Nenhum timestamp recebido.', 'error')
        return redirect(url_for('cut_video'))

    try:
        cut_times = parse_timestamps_text(timestamps_raw)
    except ValueError as e:
        flash(f'Timestamps inválidos: {e}', 'error')
        return redirect(url_for('cut_video'))

    try:
        info  = session['cut_video_info']
        stem  = session['cut_video_stem']
        ext   = session['cut_video_ext']

        # Filtrar cortes fora do range
        cut_times = [t for t in cut_times if 0 < t < info['duration']]

        output_dir = Path(video_path).parent
        parts = cut_video(video_path, cut_times, str(output_dir), stem, ext)

        zip_name = f"{stem}_cortes.zip"
        zip_path = str(output_dir / zip_name)
        zip_output_files(parts, zip_path)

        session['cut_zip_path']     = zip_path
        session['cut_zip_filename'] = zip_name
        session['cut_parts_info']   = parts

        return render_template(
            'cortar_video.html',
            step='result',
            result={
                'parts': parts,
                'original_filename': Path(video_path).name,
            },
        )

    except RuntimeError as e:
        flash(f'Erro ao processar: {e}', 'error')
        return redirect(url_for('cut_video'))
    except Exception as e:
        flash(f'Erro inesperado: {e}', 'error')
        return redirect(url_for('cut_video'))


@app.route('/cortar-video/download')
def cut_video_download():
    """Download do ZIP com as partes cortadas."""
    zip_path = session.get('cut_zip_path', '')
    if not zip_path or not Path(zip_path).exists():
        flash('Arquivo não encontrado. Processe o vídeo novamente.', 'error')
        return redirect(url_for('cut_video'))

    return send_file(
        zip_path,
        as_attachment=True,
        download_name=session.get('cut_zip_filename', 'cortes.zip'),
        mimetype='application/zip',
    )


# =============================================================================
# Error Handlers
# =============================================================================

@app.errorhandler(413)
def too_large(e):
    """Tratamento para arquivo muito grande."""
    flash('O arquivo é muito grande. O tamanho máximo é 500MB.', 'error')
    return redirect(url_for('index'))


if __name__ == '__main__':
    # use_reloader=False evita erro de socket no Windows
    app.run(debug=True, use_reloader=False, threaded=True)

