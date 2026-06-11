import os
import ssl
import socket
import hashlib
from flask import Flask, request, Response, redirect, make_response, render_template
from werkzeug.exceptions import BadRequest

# Environment variables
FLASK_PORT = int(os.environ.get("FLASK_PORT", "443"))
FLAG = os.environ.get("FLAG", "FLAG{beast_attack_recovered_cookie}")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "adminpass")
TLS_CERT_PATH = os.environ.get("TLS_CERT_PATH", "/etc/ssl/beast/cert.pem")
TLS_KEY_PATH = os.environ.get("TLS_KEY_PATH", "/etc/ssl/beast/key.pem")
TLS_CIPHERS = os.environ.get("TLS_CIPHERS", "AES128-SHA:AES256-SHA:DES-CBC3-SHA")

# WebSocket frame type constants
WS_FRAME_TEXT = 0x00
WS_FRAME_CLOSE = 0xFF
WS_FRAME_BINARY = 0x80

# WebSocket configuration
WS_SOCKET_TIMEOUT = 1.0
WS_IDLE_TIMEOUT = 60
WS_RECV_CHUNK = 1024


# In-memory data store
users = {
    "admin": {"password": ADMIN_PASSWORD, "role": "admin"},
}
sessions = {}  # token → username
ws_active_count = 0

app = Flask(__name__)


# WSGI Middleware to handle hixie-76 /beast before Flask request parser
class _EmptyIterator:
    """Return this after handling raw socket to satisfy WSGI without triggering write()."""
    def __iter__(self):
        return self
    
    def __next__(self):
        raise StopIteration


class Hixie76Middleware:
    def __init__(self, flask_app):
        self.flask_app = flask_app
    
    def __call__(self, environ, start_response):
        """Handle raw hixie-76 handshake for /beast and pass through others."""
        path = environ.get("PATH_INFO", "")
        query_string = environ.get("QUERY_STRING", "")
        method = environ.get("REQUEST_METHOD", "")
        
        if path == "/beast" and method == "GET":
            if query_string:
                print(f"[DEBUG] /beast called with query params: {query_string}")
            return self.handle_beast_raw(environ, start_response)

        return self.flask_app(environ, start_response)
    
    def handle_beast_raw(self, environ, start_response):
        """Raw hixie-76 handler that bypasses Flask request parser."""
        try:
            upgrade = environ.get("HTTP_UPGRADE", "").lower()
            connection = environ.get("HTTP_CONNECTION", "").lower()
            key1 = environ.get("HTTP_SEC_WEBSOCKET_KEY1", "")
            key2 = environ.get("HTTP_SEC_WEBSOCKET_KEY2", "")
            host = environ.get("HTTP_HOST", "")
            origin = environ.get("HTTP_ORIGIN", "")
            query_string = environ.get("QUERY_STRING", "")
            request_uri = environ.get("RAW_URI", "") or environ.get("REQUEST_URI", "")
            
            is_secure = environ.get("wsgi.url_scheme") == "https" or environ.get("HTTPS") == "on"
            ws_scheme = "wss" if is_secure else "ws"

            print(
                "[DEBUG] Hixie request | "
                f"uri={request_uri or '/beast'} "
                f"upgrade={upgrade} connection={connection} "
                f"has_key1={bool(key1)} has_key2={bool(key2)}"
            )
            
            if upgrade != "websocket" or "upgrade" not in connection:
                print("[DEBUG] Hixie reject: invalid upgrade/connection headers")
                start_response("400 Bad Request", [("Content-Type", "text/plain")])
                return [b"Bad request"]
            
            if not key1 or not key2:
                print("[DEBUG] Hixie76 missing key1/key2 - client may be RFC6455")
                start_response("400 Bad Request", [("Content-Type", "text/plain")])
                return [b"Missing key"]

            sock = environ.get("werkzeug.socket")
            if not sock:
                print("[DEBUG] Hixie reject: werkzeug.socket missing")
                start_response("400 Bad Request", [("Content-Type", "text/plain")])
                return [b"No socket"]
            
            wsgi_input = environ.get("wsgi.input")
            if not wsgi_input:
                print("[DEBUG] Hixie reject: wsgi.input missing")
                start_response("400 Bad Request", [("Content-Type", "text/plain")])
                return [b"No input"]
            
            challenge = wsgi_input.read(8)

            # Some WSGI stacks may not expose all 8 bytes of key3 via wsgi.input.
            if len(challenge) < 8:
                try:
                    sock.settimeout(1.0)
                    missing = 8 - len(challenge)
                    extra = sock.recv(missing)
                    challenge += extra
                    print(f"[DEBUG] Hixie key3 supplemented from raw socket: +{len(extra)} bytes")
                except Exception as exc:
                    print(f"[DEBUG] Hixie key3 socket read failed: {exc}")
            
            if len(challenge) != 8:
                print(f"[DEBUG] Hixie reject: bad key3 challenge length={len(challenge)}")
                start_response("400 Bad Request", [("Content-Type", "text/plain")])
                return [b"Bad challenge"]
            
            def parse_key(k):
                try:
                    spaces = k.count(' ')
                    digits = ''.join(c for c in k if c.isdigit())
                    if spaces == 0 or not digits:
                        return None
                    num = int(digits) // spaces
                    return num.to_bytes(4, "big")
                except:
                    return None
            
            k1 = parse_key(key1)
            k2 = parse_key(key2)
            
            if not k1 or not k2:
                print("[DEBUG] Hixie reject: key1/key2 parse failed")
                start_response("400 Bad Request", [("Content-Type", "text/plain")])
                return [b"Bad key"]
            
            response_body = hashlib.md5(k1 + k2 + challenge).digest()
            
            try:
                sock.setblocking(True)
                sock.settimeout(None)
            except:
                pass
            
            request_target = "/beast"
            if query_string:
                request_target = f"/beast?{query_string}"
            ws_location = f"{ws_scheme}://{host}{request_target}".encode()
            print(f"[DEBUG] Hixie handshake location: {ws_location.decode(errors='ignore')}")
            handshake = (
                b"HTTP/1.1 101 WebSocket Protocol Handshake\r\n" +
                b"Upgrade: WebSocket\r\n" +
                b"Connection: Upgrade\r\n" +
                b"Sec-WebSocket-Origin: " + origin.encode() + b"\r\n" +
                b"Sec-WebSocket-Location: " + ws_location + b"\r\n" +
                b"\r\n" +
                response_body
            )
            
            sock.sendall(handshake)
            print("[DEBUG] Hixie handshake sent successfully")
            
            start_response("101 Switching Protocols", [
                ("Upgrade", "WebSocket"),
                ("Connection", "Upgrade"),
            ])
            
            global ws_active_count
            ws_active_count += 1
            
            try:
                frame_count = 0
                idle_count = 0
                
                while idle_count < WS_IDLE_TIMEOUT:
                    try:
                        sock.settimeout(WS_SOCKET_TIMEOUT)
                        frame = sock.recv(1)
                        
                        if not frame:
                            idle_count += 1
                            continue
                        
                        idle_count = 0
                        frame_count += 1
                    except socket.timeout:
                        idle_count += 1
                        continue
                    except:
                        break
                    
                    ftype = frame[0]
                    
                    if ftype == WS_FRAME_TEXT:
                        payload = b""
                        while True:
                            try:
                                sock.settimeout(WS_SOCKET_TIMEOUT)
                                b = sock.recv(1)
                                if not b:
                                    break
                                if b[0] == WS_FRAME_CLOSE:
                                    payload += b
                                    break
                                payload += b
                            except socket.timeout:
                                break
                            except:
                                break
                        
                        complete_message = frame + payload
                        
                        try:
                            sock.sendall(b"\x00ok\xff")
                        except:
                            break
                    
                    elif ftype == WS_FRAME_CLOSE:
                        try:
                            sock.settimeout(WS_SOCKET_TIMEOUT)
                            b = sock.recv(1)
                            if b and b[0] == 0x00:
                                break
                        except:
                            break
                    
                    elif ftype >= WS_FRAME_BINARY:
                        length = 0
                        try:
                            while True:
                                sock.settimeout(WS_SOCKET_TIMEOUT)
                                b = sock.recv(1)
                                if not b:
                                    break
                                length = (length << 7) | (b[0] & 0x7F)
                                if (b[0] & 0x80) == 0:
                                    break
                            payload = sock.recv(length)
                            
                            complete_message = frame + payload
                            
                            sock.sendall(b"\x00ok\xff")
                        except:
                            break
            
            finally:
                ws_active_count -= 1
                try:
                    sock.close()
                except:
                    pass
            
            return _EmptyIterator()
        
        except Exception as exc:
            print(f"[DEBUG] Hixie internal error: {exc}")
            start_response("500 Internal Server Error", [("Content-Type", "text/plain")])
            return [b"Error"]


# Wrap Flask app with middleware
app.wsgi_app = Hixie76Middleware(app.wsgi_app)


# Helper functions
def make_session(username):
    """Generate session token - always 32 hex chars (16 bytes)"""
    token = os.urandom(16).hex()
    sessions[token] = username
    return token


def get_user(req):
    """Get username from session cookie"""
    try:
        token = req.cookies.get("session")
        return sessions.get(token) if token else None
    except:
        return None


def set_session_cookie(response, token):
    """
    Set session cookie with correct flags.
    HttpOnly=True, Secure=True, Path="/"
    NO SameSite - WS Upgrade from attacker-server needs cross-origin cookie
    """
    response.set_cookie(
        "session", token,
        httponly=True,
        secure=True,
        path="/",
        samesite=None
    )
    return response



@app.errorhandler(BadRequest)
def handle_bad_request(error):
    return Response("Bad Request", status=400, mimetype="text/plain")


# Routes
@app.route("/", methods=["GET"])
def index():
    return redirect("/dashboard")

@app.route("/login", methods=["GET"])
def login_get():
    username = get_user(request)
    if username:
        return redirect("/dashboard")
    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login_post():
    username = request.form.get("username")
    password = request.form.get("password")
    
    user_data = users.get(username)
    if not user_data or user_data["password"] != password:
        return redirect("/login")
    
    token = make_session(username)
    resp = make_response(redirect("/dashboard"))
    set_session_cookie(resp, token)
    return resp


@app.route("/logout", methods=["GET"])
def logout():
    token = request.cookies.get("session")
    if token in sessions:
        del sessions[token]
    
    resp = make_response(redirect("/login"))
    resp.set_cookie("session", "", expires=0)
    return resp


@app.route("/dashboard", methods=["GET"])
def dashboard():
    username = get_user(request)
    if not username:
        return redirect("/login")
    
    user_data = users[username]
    role = user_data["role"]
    
    return render_template("dashboard.html", username=username, role=role)


@app.route("/register", methods=["GET"])
def register_get():
    return render_template("register.html")


@app.route("/register", methods=["POST"])
def register_post():
    username = request.form.get("username")
    password = request.form.get("password")
    
    if username in users:
        return redirect("/register")
    
    users[username] = {"password": password, "role": "user"}
    token = make_session(username)
    resp = make_response(redirect("/dashboard"))
    set_session_cookie(resp, token)
    return resp


@app.route("/secret", methods=["GET"])
def secret():
    # If error param exists, just render the error page (DOM-based XSS)
    error_msg = request.args.get('error')
    if error_msg:
        return render_template("secret.html", error=error_msg, is_admin=False, secret="")
    
    username = get_user(request)
    
    # Check if user is not logged in (401)
    if not username:
        return redirect("/secret?error=Unauthorized%20-%20Please%20login%20first")
    
    # Check if user is not admin (403)
    user_data = users.get(username, {})
    if user_data.get("role") != "admin":
        return redirect("/secret?error=Forbidden%20-%20Admin%20access%20required")
    
    # User is admin, show secret flag
    return render_template("secret.html", error=None, is_admin=True, secret=FLAG)


@app.route("/ws-status", methods=["GET"])
def ws_status():
    return {"connections": ws_active_count}


@app.route("/beast-client", methods=["GET"])
def beast_client():
    """WebSocket client page for testing"""
    host = request.headers.get("Host", "localhost")
    return render_template("beast_client.html", host=host)


if __name__ == "__main__":
    ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ssl_context.minimum_version = ssl.TLSVersion.TLSv1
    ssl_context.maximum_version = ssl.TLSVersion.TLSv1
    ssl_context.set_ciphers(TLS_CIPHERS)
    ssl_context.options |= ssl.OP_NO_TICKET
    ssl_context.load_cert_chain(certfile=TLS_CERT_PATH, keyfile=TLS_KEY_PATH)

    print(f"Server started on 0.0.0.0:{FLASK_PORT}")
    app.run(
        host="0.0.0.0",
        port=FLASK_PORT,
        threaded=True,
        ssl_context=ssl_context
    )
