import os
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory, send_file, render_template_string
from flask_cors import CORS

from .utils import logger, get_config, ensure_dirs, BASE_DIR, load_json, save_json
from .emotion_analyzer import EmotionAnalyzer
from .chat_engine import ChatEngine
from .storage import RecordManager, AudioFeatureExtractor


ensure_dirs()

app = Flask(
    __name__,
    static_folder=str(BASE_DIR / 'static'),
    static_url_path='/static',
    template_folder=str(BASE_DIR / 'templates')
)
CORS(app)

app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

emotion_analyzer = EmotionAnalyzer()
chat_engine = ChatEngine()
record_manager = RecordManager()
audio_extractor = AudioFeatureExtractor()


@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


@app.route('/admin')
def admin():
    return send_from_directory(app.static_folder, 'admin.html')


@app.route('/api/health')
def health_check():
    return jsonify({
        'status': 'ok',
        'service': '智能语音处理服务',
        'port': get_config().get('server', {}).get('port', 8604)
    })


@app.route('/api/config', methods=['GET'])
def get_system_config():
    config = get_config()
    return jsonify({
        'sensitivity': config.get('emotion', {}).get('sensitivity', 0.6),
        'emotions': config.get('emotion', {}).get('emotions', []),
        'supported_emotions': chat_engine.get_supported_emotions(),
        'scene_modes': chat_engine.get_scene_modes(),
        'stats': record_manager.get_statistics()
    })


@app.route('/api/config/sensitivity', methods=['POST'])
def update_sensitivity():
    data = request.get_json() or {}
    value = float(data.get('value', 0.6))
    emotion_analyzer.set_sensitivity(value)

    config = load_json(str(BASE_DIR / 'config.json'), {})
    if 'emotion' not in config:
        config['emotion'] = {}
    config['emotion']['sensitivity'] = value
    save_json(str(BASE_DIR / 'config.json'), config)

    return jsonify({'success': True, 'sensitivity': value})


@app.route('/api/speech/analyze', methods=['POST'])
def analyze_speech():
    try:
        data = request.get_json() or {}
        text = (data.get('text') or '').strip()
        audio_features = data.get('audio_features')
        scene_mode = data.get('scene_mode', 'casual_chitchat')
        original_text = data.get('original_text', '')
        edited_text = data.get('edited_text', '')

        if not text:
            return jsonify({'error': '文本内容不能为空'}), 400

        emotion, scores = emotion_analyzer.combined_analysis(text, audio_features)
        confidence = scores.get(emotion, 0.0)

        reply = chat_engine.get_reply(emotion, text, scene_mode)

        record = {
            'user_text': text,
            'original_text': original_text or text,
            'edited_text': edited_text or text,
            'emotion': emotion,
            'emotion_label': EmotionAnalyzer.get_label(emotion),
            'emotion_emoji': EmotionAnalyzer.get_emoji(emotion),
            'confidence': round(confidence, 3),
            'emotion_scores': scores,
            'reply_text': reply.get('text', ''),
            'audio_file': '',
            'audio_features': audio_features or {},
            'scene_mode': scene_mode
        }
        record_id = record_manager.add_record(record)

        result = {
            'record_id': record_id,
            **record,
            'reply': reply
        }

        return jsonify(result)

    except Exception as e:
        logger.error(f'语音分析出错: {e}')
        return jsonify({'error': str(e)}), 500


@app.route('/api/speech/full-process', methods=['POST'])
def full_process():
    try:
        text = (request.form.get('text') or '').strip()
        audio_file = request.files.get('audio')
        scene_mode = request.form.get('scene_mode', 'casual_chitchat')
        original_text = request.form.get('original_text', '')
        edited_text = request.form.get('edited_text', '')

        if not text and not audio_file:
            return jsonify({'error': '文本或音频至少提供一项'}), 400

        audio_features = {}
        audio_filename = ''

        if audio_file:
            audio_bytes = audio_file.read()
            audio_filename = record_manager.save_audio(audio_bytes)
            try:
                import numpy as np
                import io
                import wave
                with wave.open(io.BytesIO(audio_bytes), 'rb') as wf:
                    raw = wf.readframes(wf.getnframes())
                    sr = wf.getframerate()
                    sw = wf.getsampwidth()
                if sw == 2:
                    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                else:
                    samples = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 255.0
                audio_features = audio_extractor.extract_from_float_array(samples, sr)
            except Exception as ae:
                logger.warning(f'音频特征提取失败: {ae}')

        if not text:
            text = '[语音消息]'

        emotion, scores = emotion_analyzer.combined_analysis(text, audio_features if audio_features else None)
        confidence = scores.get(emotion, 0.0)
        reply = chat_engine.get_reply(emotion, text, scene_mode)

        record = {
            'user_text': text,
            'original_text': original_text or text,
            'edited_text': edited_text or text,
            'emotion': emotion,
            'emotion_label': EmotionAnalyzer.get_label(emotion),
            'emotion_emoji': EmotionAnalyzer.get_emoji(emotion),
            'confidence': round(confidence, 3),
            'emotion_scores': scores,
            'reply_text': reply.get('text', ''),
            'audio_file': audio_filename,
            'audio_features': audio_features,
            'scene_mode': scene_mode
        }
        record_id = record_manager.add_record(record)

        return jsonify({
            'record_id': record_id,
            **record
        })

    except Exception as e:
        logger.error(f'完整处理流程出错: {e}')
        return jsonify({'error': str(e)}), 500


@app.route('/api/records', methods=['GET'])
def list_records():
    limit = int(request.args.get('limit', 100))
    emotion = request.args.get('emotion')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    records = record_manager.get_records(limit, emotion, start_date, end_date)
    return jsonify({
        'total': len(records),
        'records': records
    })


@app.route('/api/records/<record_id>', methods=['GET'])
def get_record(record_id):
    record = record_manager.get_record(record_id)
    if not record:
        return jsonify({'error': '记录不存在'}), 404
    return jsonify(record)


@app.route('/api/records/<record_id>', methods=['DELETE'])
def delete_record(record_id):
    success = record_manager.delete_record(record_id)
    return jsonify({'success': success})


@app.route('/api/records', methods=['DELETE'])
def clear_records():
    count = record_manager.delete_all_records()
    return jsonify({'success': True, 'deleted_count': count})


@app.route('/api/records/export', methods=['GET'])
def export_records():
    format_type = request.args.get('format', 'json')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    filename, mime, content = record_manager.export_records(format_type, start_date, end_date)

    from io import BytesIO
    return send_file(
        BytesIO(content),
        mimetype=mime,
        as_attachment=True,
        download_name=filename
    )


@app.route('/api/audio/<filename>')
def get_audio(filename):
    audio_path = record_manager.get_audio_path(filename)
    if not audio_path:
        return jsonify({'error': '音频文件不存在'}), 404
    return send_file(audio_path, mimetype='audio/wav')


@app.route('/api/scripts', methods=['GET'])
def get_scripts():
    return jsonify(chat_engine.get_all_scripts())


@app.route('/api/scripts', methods=['POST'])
def add_script():
    data = request.get_json() or {}
    emotion = data.get('emotion', '')
    text = data.get('text', '')
    if not emotion or not text:
        return jsonify({'error': '参数不完整'}), 400
    success = chat_engine.add_script(emotion, text)
    return jsonify({'success': success})


@app.route('/api/scripts/<emotion>', methods=['PUT'])
def update_scripts(emotion):
    data = request.get_json() or {}
    scripts = data.get('scripts', [])
    success = chat_engine.update_scripts(emotion, scripts)
    return jsonify({'success': success})


@app.route('/api/scripts/<emotion>/<int:index>', methods=['PUT'])
def update_single_script(emotion, index):
    data = request.get_json() or {}
    new_text = data.get('text', '').strip()
    if not new_text:
        return jsonify({'error': '话术内容不能为空'}), 400
    success = chat_engine.update_single_script(emotion, index, new_text)
    return jsonify({'success': success})


@app.route('/api/scripts/<emotion>/<int:index>', methods=['DELETE'])
def delete_script(emotion, index):
    success = chat_engine.delete_script(emotion, index)
    return jsonify({'success': success})


@app.route('/api/emotion/keywords', methods=['GET'])
def get_keywords():
    config = get_config()
    return jsonify(config.get('emotion', {}).get('keywords', {}))


@app.route('/api/emotion/keywords/<emotion>', methods=['PUT'])
def update_keywords(emotion):
    data = request.get_json() or {}
    keywords = data.get('keywords', [])
    emotion_analyzer.update_keywords(emotion, keywords)

    config = load_json(str(BASE_DIR / 'config.json'), {})
    if 'emotion' not in config:
        config['emotion'] = {}
    if 'keywords' not in config['emotion']:
        config['emotion']['keywords'] = {}
    config['emotion']['keywords'][emotion] = keywords
    save_json(str(BASE_DIR / 'config.json'), config)

    return jsonify({'success': True})


@app.route('/api/scripts/test', methods=['POST'])
def test_script():
    try:
        data = request.get_json() or {}
        text = (data.get('text') or '').strip()
        scene_mode = data.get('scene_mode', 'casual_chitchat')

        if not text:
            return jsonify({'error': '测试文本不能为空'}), 400

        emotion, scores, detail = emotion_analyzer.analyze_text(text, return_detail=True)
        confidence = scores.get(emotion, 0.0)
        reply = chat_engine.get_reply(emotion, text, scene_mode)

        hit_keywords_list = []
        for emo, kws in detail.get('hit_keywords', {}).items():
            for kw_item in kws:
                hit_keywords_list.append({
                    'emotion': emo,
                    'emotion_label': EmotionAnalyzer.get_label(emo),
                    'keyword': kw_item['keyword'],
                    'count': kw_item['count']
                })

        return jsonify({
            'input_text': text,
            'emotion': emotion,
            'emotion_label': EmotionAnalyzer.get_label(emotion),
            'emotion_emoji': EmotionAnalyzer.get_emoji(emotion),
            'confidence': round(confidence, 3),
            'emotion_scores': scores,
            'reply_text': reply.get('text', ''),
            'hit_keywords': hit_keywords_list,
            'detail': detail,
            'scene_mode': scene_mode
        })

    except Exception as e:
        logger.error(f'话术测试出错: {e}')
        return jsonify({'error': str(e)}), 500


def main():
    config = get_config()
    server_cfg = config.get('server', {})
    host = server_cfg.get('host', '127.0.0.1')
    port = server_cfg.get('port', 8604)
    debug = server_cfg.get('debug', False)

    logger.info('=' * 50)
    logger.info(f'智能语音处理服务启动')
    logger.info(f'地址: http://{host}:{port}')
    logger.info(f'管理后台: http://{host}:{port}/admin')
    logger.info('=' * 50)

    app.run(host=host, port=port, debug=debug, threaded=True)


if __name__ == '__main__':
    main()
