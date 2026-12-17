import json
import os
import logging
from flask import (Flask, render_template, request, session, jsonify,
                   Response, send_from_directory, stream_with_context, abort)
from flask_sqlalchemy import SQLAlchemy
from config import Config
from services import session_manager, export_engine, file_manager
from agents import orchestrator

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(name)s: %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config.from_object(Config)

db = SQLAlchemy(app)

os.makedirs(Config.EXPORT_FOLDER, exist_ok=True)


# ── Pages ─────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('chat.html')


@app.route('/chat')
def chat():
    return render_template('chat.html')


# ── Session API ───────────────────────────────────────────────────────────────

@app.route('/api/session/new', methods=['POST'])
def new_session():
    sid = session_manager.create_session()
    session['session_id'] = sid
    return jsonify({'session_id': sid})


@app.route('/api/session/history', methods=['GET'])
def get_history():
    sid = request.args.get('session_id') or session.get('session_id')
    if not sid:
        return jsonify({'messages': []})
    history = session_manager.get_history(sid)
    return jsonify({'messages': history})


@app.route('/api/session/clear', methods=['POST'])
def clear_session():
    data = request.get_json(silent=True) or {}
    sid = data.get('session_id') or session.get('session_id')
    if sid:
        session_manager.clear_session(sid)
    return jsonify({'ok': True})


@app.route('/api/settings', methods=['GET', 'POST'])
def settings():
    sid = (request.get_json(silent=True) or {}).get('session_id') or session.get('session_id')
    if request.method == 'GET':
        if not sid:
            return jsonify({'grade': 'Form 4', 'subject': '', 'language': 'English', 'curriculum': 'ZIMSEC'})
        s = session_manager.get_session(sid)
        return jsonify({
            'grade': s.get('grade', 'Form 4'),
            'subject': s.get('subject', ''),
            'language': s.get('language', 'English'),
            'curriculum': s.get('curriculum', 'ZIMSEC'),
        } if s else {})
    else:
        data = request.get_json(silent=True) or {}
        if sid:
            session_manager.update_session(sid, {
                'grade': data.get('grade', 'Form 4'),
                'subject': data.get('subject', ''),
                'language': data.get('language', 'English'),
                'curriculum': data.get('curriculum', 'ZIMSEC'),
            })
        return jsonify({'ok': True})


# ── Message / Streaming ───────────────────────────────────────────────────────

@app.route('/api/message', methods=['POST'])
def message():
    data = request.get_json(silent=True) or {}
    user_message = (data.get('message') or '').strip()
    sid = data.get('session_id') or session.get('session_id')

    if not user_message:
        return jsonify({'error': 'Empty message'}), 400

    if not sid:
        sid = session_manager.create_session()
        session['session_id'] = sid

    # Load or create session data
    sess_data = session_manager.get_session(sid)
    if not sess_data:
        session_manager.create_session()
        sess_data = session_manager.get_session(sid) or {
            'id': sid, 'messages': [],
            'grade': 'Form 4', 'subject': '', 'language': 'English', 'curriculum': 'ZIMSEC',
        }

    # Merge any settings from the request
    for key in ('grade', 'subject', 'language', 'curriculum'):
        if data.get(key):
            sess_data[key] = data[key]

    # Sanitize input
    if len(user_message) > 10000:
        user_message = user_message[:10000]

    def generate():
        try:
            full_assistant_text = []
            for event in orchestrator.process(user_message, sess_data):
                if event['type'] in ('text', 'svg', 'error'):
                    if event['type'] in ('text', 'svg'):
                        full_assistant_text.append(event.get('content', ''))
                    yield f"data: {json.dumps(event)}\n\n"
            # Persist updated history back to session store
            session_manager.update_session(sid, {
                'messages': sess_data.get('messages', []),
            })
        except Exception as e:
            logger.exception('Error in message stream')
            yield f"data: {json.dumps({'type': 'error', 'content': f'Error: {type(e).__name__}: {e}'})}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
            'Connection': 'keep-alive',
        },
    )


# ── Export API ────────────────────────────────────────────────────────────────

@app.route('/api/export/pdf', methods=['POST'])
def export_pdf():
    data = request.get_json(silent=True) or {}
    content = data.get('content', '')
    title = data.get('title', 'EduForge AI')
    if not content:
        return jsonify({'error': 'No content provided'}), 400
    try:
        result = export_engine.export_text_to_pdf(content, title)
        result['url'] = f"/exports/{result['filename']}?t={result['token']}"
        return jsonify(result)
    except Exception as e:
        logger.exception('PDF export error')
        return jsonify({'error': str(e)}), 500


@app.route('/api/export/svg-pdf', methods=['POST'])
def export_svg_pdf():
    data = request.get_json(silent=True) or {}
    svg = data.get('svg', '')
    title = data.get('title', 'Diagram')
    if not svg:
        return jsonify({'error': 'No SVG provided'}), 400
    try:
        result = export_engine.export_svg_to_pdf(svg, title)
        result['url'] = f"/exports/{result['filename']}?t={result['token']}"
        return jsonify(result)
    except Exception as e:
        logger.exception('SVG-PDF export error')
        return jsonify({'error': str(e)}), 500


@app.route('/api/export/png', methods=['POST'])
def export_png():
    data = request.get_json(silent=True) or {}
    svg = data.get('svg', '')
    if not svg:
        return jsonify({'error': 'No SVG provided'}), 400
    try:
        result = export_engine.export_svg_to_png(svg)
        result['url'] = f"/exports/{result['filename']}?t={result['token']}"
        return jsonify(result)
    except RuntimeError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        logger.exception('PNG export error')
        return jsonify({'error': str(e)}), 500


@app.route('/api/export/svg', methods=['POST'])
def export_svg():
    data = request.get_json(silent=True) or {}
    svg = data.get('svg', '')
    if not svg:
        return jsonify({'error': 'No SVG provided'}), 400
    try:
        result = export_engine.export_svg_raw(svg)
        result['url'] = f"/exports/{result['filename']}?t={result['token']}"
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/export/docx', methods=['POST'])
def export_docx():
    data = request.get_json(silent=True) or {}
    content = data.get('content', '')
    title = data.get('title', 'EduForge AI')
    if not content:
        return jsonify({'error': 'No content provided'}), 400
    try:
        result = export_engine.export_text_to_docx(content, title)
        result['url'] = f"/exports/{result['filename']}?t={result['token']}"
        return jsonify(result)
    except Exception as e:
        logger.exception('DOCX export error')
        return jsonify({'error': str(e)}), 500


@app.route('/exports/<filename>')
def serve_export(filename):
    token = request.args.get('t', '')
    if not file_manager.verify_token(filename, token):
        abort(403)
    return send_from_directory(Config.EXPORT_FOLDER, filename, as_attachment=True)


# ── Error handlers ────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(500)
def server_error(e):
    return jsonify({'error': 'Internal server error'}), 500


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
