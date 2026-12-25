"""Interactive Microsoft sign-in. Credentials never cross the WebView bridge."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
from minecraft_launcher_lib import microsoft_account as msa
import time
import webbrowser


def login(client, cancelled):
    result = {}

    class Receiver(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            query = parse_qs(urlparse(self.path).query)
            if query.get("state") != [state]:
                self.send_error(400)
                return
            result["code"] = query.get("code", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Вернитесь в GGLauncher. Вкладку можно закрыть.".encode())

    with HTTPServer(("127.0.0.1", 0), Receiver) as server:
        redirect = f"http://localhost:{server.server_port}/"
        url, state, verifier = msa.get_secure_login_data(client, redirect)
        if not webbrowser.open(url):
            raise ValueError("Не удалось открыть браузер")
        server.timeout = 0.4
        deadline = time.monotonic() + 180
        while not result and not cancelled() and time.monotonic() < deadline:
            server.handle_request()
    if not result.get("code") or cancelled():
        raise ValueError("Вход отменён или время ожидания истекло")
    return msa.complete_login(client, None, redirect, result["code"], verifier)
