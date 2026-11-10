from datetime import datetime
from functools import wraps
import uuid

from flask import Flask, render_template, request, jsonify, session
from werkzeug.exceptions import HTTPException

from config import (
    SECRET_KEY, SESSION_LIFETIME, MAX_CONVERSATION_HISTORY, MAX_INPUT_LENGTH,
    RATE_LIMIT_ENABLED, MAX_REQUESTS_PER_MINUTE, DEBUG, TESTING, HOST, PORT,
)
from logger_config import logger
from utils import match_category, generate_response

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.permanent_session_lifetime = SESSION_LIFETIME
app.config["TESTING"] = TESTING

if SECRET_KEY == 'dev-secret-key-change-in-production' and not DEBUG:
    logger.warning("SECRET_KEY masih default! Set environment variable SECRET_KEY untuk produksi.")

# Store conversation history in memory (untuk development)
conversation_history = {}
request_log = {}  # untuk rate limiting: ip -> [datetime, ...]


def rate_limit(max_requests=MAX_REQUESTS_PER_MINUTE, time_window=60):
    """Decorator untuk rate limiting sederhana berbasis IP (sliding window)"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not RATE_LIMIT_ENABLED:
                return f(*args, **kwargs)

            client_ip = request.remote_addr or "unknown"
            now = datetime.now()

            # Buang request lama, termasuk milik IP lain agar dict tidak terus membesar
            for ip in list(request_log):
                recent = [t for t in request_log[ip] if (now - t).total_seconds() < time_window]
                if recent:
                    request_log[ip] = recent
                else:
                    del request_log[ip]

            timestamps = request_log.setdefault(client_ip, [])
            if len(timestamps) >= max_requests:
                logger.warning(f"Rate limit exceeded for IP: {client_ip}")
                return jsonify({"error": "Terlalu banyak permintaan. Coba lagi nanti."}), 429

            timestamps.append(now)
            return f(*args, **kwargs)

        return decorated_function
    return decorator


@app.before_request
def before_request():
    """Pastikan setiap pengunjung punya session_id"""
    session.permanent = True
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
        logger.info(f"New session created: {session['session_id']}")


@app.route("/", methods=["GET"])
def index():
    """Render halaman utama"""
    logger.info(f"Index page accessed from {request.remote_addr}")
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
@rate_limit()
def chat():
    """Endpoint untuk chat dengan bot"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        logger.warning("Invalid or missing JSON in chat request")
        return jsonify({"error": "Request harus berupa JSON yang valid"}), 400

    user_msg = data.get("message", "")
    if not isinstance(user_msg, str):
        return jsonify({"error": "Pesan harus berupa teks"}), 400
    user_msg = user_msg.strip()

    session_id = session['session_id']

    if not user_msg:
        logger.warning(f"[{session_id}] Empty message received")
        return jsonify({"error": "Pesan tidak boleh kosong"}), 400

    if len(user_msg) > MAX_INPUT_LENGTH:
        logger.warning(f"[{session_id}] Message too long: {len(user_msg)}")
        return jsonify({"error": f"Pesan terlalu panjang (maksimal {MAX_INPUT_LENGTH} karakter)"}), 400

    logger.info(f"[{session_id}] User message: {user_msg}")

    category = match_category(user_msg)
    bot_response = generate_response(category, user_msg)
    logger.info(f"[{session_id}] Bot response category: {category}")

    history = conversation_history.setdefault(session_id, [])
    history.append({
        "user": user_msg,
        "bot": bot_response,
        "category": category,
        "timestamp": datetime.now().isoformat(),
    })
    if len(history) > MAX_CONVERSATION_HISTORY:
        del history[:-MAX_CONVERSATION_HISTORY]

    return jsonify({
        "response": bot_response,
        "category": category,
        "success": True,
    }), 200


@app.route("/history", methods=["GET"])
@rate_limit()
def get_history():
    """Endpoint untuk mendapatkan history percakapan"""
    session_id = session.get('session_id')
    return jsonify({"history": conversation_history.get(session_id, [])}), 200


@app.route("/clear", methods=["POST"])
@rate_limit()
def clear_history():
    """Endpoint untuk clear history percakapan"""
    session_id = session.get('session_id')
    if conversation_history.pop(session_id, None) is not None:
        logger.info(f"[{session_id}] Conversation history cleared")
    return jsonify({"success": True}), 200


@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "active_sessions": len(conversation_history),
    }), 200


@app.errorhandler(HTTPException)
def handle_http_exception(e):
    """404, 405, 400, dst. tetap dikembalikan dengan kode aslinya"""
    logger.warning(f"{e.code} {e.name}: {request.method} {request.path}")
    messages = {
        404: "Endpoint tidak ditemukan",
        405: "Metode tidak diizinkan",
        429: "Terlalu banyak permintaan",
    }
    return jsonify({"error": messages.get(e.code, e.name)}), e.code


@app.errorhandler(Exception)
def handle_exception(e):
    logger.error(f"Unhandled exception: {e}", exc_info=True)
    return jsonify({"error": "Maaf, terjadi kesalahan server."}), 500


if __name__ == "__main__":
    logger.info(f"Starting Flask application on {HOST}:{PORT} (debug={DEBUG})...")
    app.run(debug=DEBUG, host=HOST, port=PORT, use_reloader=DEBUG)
