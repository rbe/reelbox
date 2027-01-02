"""The sign-in at the login service rbe/orgme-login, with a stand-in for that service."""

import base64
import hashlib
import http.client
import http.server
import json
import ssl
import sys
import tempfile
import threading
import unittest
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import api, subsystem  # noqa: E402
from server.login_gate import LoginGate, step_cookie  # noqa: E402
from server.login_service import LoginService, login_service_from  # noqa: E402
from server.tls import certificate_files, server_context  # noqa: E402
from shared.validate_openapi import load_spec, validate_response  # noqa: E402

SECRET = "5" * 64
TOKEN = "f" * 64
DATA = "/settings/allowed-hosts"
HTML = {"Accept": "text/html"}


class FakeLogin(http.server.BaseHTTPRequestHandler):
    """The login service as reelbox sees it. It takes one code and gives one token."""

    def do_GET(self):
        self.send(200, {"name": "login"})

    def do_POST(self):
        text = self.rfile.read(int(self.headers["Content-Length"])).decode()
        form = dict(urllib.parse.parse_qsl(text))
        name = base64.b64encode(f"reelbox:{SECRET}".encode()).decode()
        if self.headers["Authorization"] != f"Basic {name}":
            self.send(401, {"error": "invalid_client"})
        elif self.path == "/introspection":
            self.server.questions += 1
            is_known = form["token"] == "the-token"
            self.send(200, {"active": is_known and self.server.active})
        else:
            self.server.exchanges.append(form)
            if form["code"] == "the-code":
                self.send(200, {"access_token": self.server.token})
            else:
                self.send(400, {"error": "invalid_grant"})

    def send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


class Answer:
    def __init__(self, answer):
        self.status = answer.status
        self.headers = answer.headers
        self.text = answer.read().decode()
        self.location = answer.headers.get("Location", "")
        self.set_cookies = answer.headers.get_all("Set-Cookie", [])

    def json(self):
        return json.loads(self.text)

    def cookie(self):
        """What the browser sends next."""
        return {"Cookie": "; ".join(line.split(";")[0] for line in self.set_cookies)}

    def query(self):
        return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.location).query))


class LoginCase(unittest.TestCase):
    token = ""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.tls = server_context(*certificate_files(self.folder))
        (self.folder / "secret").write_text(f"{SECRET}\n")
        self.start_login_service()
        self.now = 0.0
        self.log = []
        login_port = self.login.server_address[1]
        service = LoginService(
            self.folder, f"https://127.0.0.1:{login_port}", clock=lambda: self.now
        )
        gate = LoginGate(service, self.log.append)
        folders = subsystem.pod_folders(self.folder / "data")
        httpd = api.make_server(
            "127.0.0.1", 0, self.tls, api.Service(folders, self.token, gate)
        )
        self.serve(httpd)
        self.port = httpd.server_address[1]
        self.base = f"https://127.0.0.1:{self.port}"
        self.trusted = ssl.create_default_context(cafile=str(self.folder / "cert.pem"))

    def start_login_service(self):
        self.login = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeLogin)
        self.login.socket = self.tls.wrap_socket(self.login.socket, server_side=True)
        self.login.active, self.login.questions, self.login.exchanges = True, 0, []
        self.login.token = "the-token"
        self.serve(self.login)

    def serve(self, httpd):
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

    def ask(self, path, headers=None, method="GET", body=None):
        connection = http.client.HTTPSConnection(
            "127.0.0.1", self.port, timeout=20, context=self.trusted
        )
        headers = dict(headers or {})
        if body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body)
        try:
            connection.request(method, path, body, headers)
            return Answer(connection.getresponse())
        finally:
            connection.close()

    def sign_in(self, to="/"):
        start = self.ask("/login?" + urllib.parse.urlencode({"to": to}))
        back = self.come_back(start)
        return start, back, back.cookie()

    def come_back(self, start, code="the-code", cookies=None):
        query = urllib.parse.urlencode({"code": code, "state": start.query()["state"]})
        own = start.cookie() if cookies is None else cookies
        return self.ask(f"/login/callback?{query}", own)


class SignInTests(LoginCase):
    def test_a_sign_in_opens_the_wanted_page_with_a_token_as_a_cookie(self):
        """id: ADR-2026-12-23-8ka"""
        start, back, signed_in = self.sign_in("/media?q=a%20b&limit=2")
        self.assertEqual(start.status, 303)
        self.assertTrue(start.location.startswith("https://localhost:8453/auth?"))
        query = start.query()
        self.assertEqual(query["client_id"], "reelbox")
        self.assertEqual(query["redirect_uri"], f"{self.base}/login/callback")
        self.assertEqual((back.status, back.location), (303, "/media?q=a%20b&limit=2"))
        sent = self.login.exchanges[0]
        self.assertEqual(sent["redirect_uri"], query["redirect_uri"])
        digest = hashlib.sha256(sent["code_verifier"].encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        self.assertEqual(challenge, query["code_challenge"])
        cookie = next(line for line in back.set_cookies if "the-token" in line)
        self.assertTrue(cookie.startswith("__Host-reelbox-login-token=the-token; "))
        for part in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/"):
            self.assertIn(part, cookie)
        self.assertEqual(self.ask(DATA, signed_in).status, 200)

    def test_it_goes_back_only_to_a_page_of_this_api(self):
        """id: ADR-2026-12-23-8ka"""
        for to in (
            "https://example.org",
            "//example.org",
            "/\\example.org",
            "/.//example.org",
            "/a/..//example.org",
            "/a\r\nX-Header: b",
            "/login?to=/login",
            "/" + "a" * 200,
        ):
            with self.subTest(to=to):
                self.assertEqual(self.sign_in(to)[1].location, "/")

        for to in ("/media?q=https://a.b/c", "/media/file?path=x/.y.mp4"):
            with self.subTest(to=to):
                self.assertEqual(self.sign_in(to)[1].location, to)

    def test_localhost_leads_to_the_address_that_the_service_knows(self):
        """id: ADR-2026-12-23-8ka"""
        answer = self.ask("/login?to=/media", {"Host": f"localhost:{self.port}"})
        self.assertEqual(answer.location, f"{self.base}/login?to=%2Fmedia")

    def test_an_answer_that_this_browser_did_not_ask_for_is_refused(self):
        """id: ADR-2026-12-23-8ka"""
        start = self.ask("/login")
        state = start.query()["state"]
        refused = [
            self.come_back(start, cookies={}),
            self.ask("/login/callback?code=the-code&state=other", start.cookie()),
            self.ask(f"/login/callback?error=denied&state={state}", start.cookie()),
            self.come_back(start, code="old"),
        ]
        for answer in refused:
            self.assertEqual(answer.status, 400)
            self.assertNotIn("the-token", str(answer.set_cookies))
        unknown = "login: 400 no sign-in of this browser"
        old = "login: 400 the login service refused the code"
        self.assertEqual(self.log, [unknown, unknown, unknown, old])

    def test_a_damaged_cookie_starts_the_sign_in_again(self):
        """id: ADR-2026-12-23-8ka"""
        for step in ("[" * 2500, '{"state": "\\ud800", "verifier": "v", "page": "/"}'):
            cookie = base64.urlsafe_b64encode(step.encode()).decode().rstrip("=")
            name = step_cookie("the-state")
            back = "/login/callback?code=the-code&state=the-state"
            answer = self.ask(back, {"Cookie": f"{name}={cookie}"})
            self.assertEqual(answer.status, 400)

    def test_a_token_that_is_no_token_goes_into_no_header(self):
        """id: ADR-2026-12-23-8ka"""
        self.login.token = "a\r\nX-Evil: 1"
        answer = self.come_back(self.ask("/login"))
        self.assertEqual((answer.status, answer.headers["X-Evil"]), (503, None))

    def test_two_tabs_sign_in_and_only_three_open_sign_ins_stay(self):
        """id: ADR-2026-12-23-8ka"""
        tabs = [self.ask("/login?to=/media"), self.ask("/login?to=/jobs")]
        both = {"Cookie": "; ".join(tab.cookie()["Cookie"] for tab in tabs)}
        pages = [self.come_back(tab, cookies=both).location for tab in tabs]
        self.assertEqual(pages, ["/media", "/jobs"])
        steps = "; ".join(f"__Host-reelbox-login-step-{n}=x" for n in range(4))
        cookies = self.ask("/login", {"Cookie": steps}).set_cookies
        dropped = [line.split("=")[0][-1] for line in cookies if "Max-Age=0" in line]
        self.assertEqual(dropped, ["0", "1"])


class RequestTests(LoginCase):
    def test_a_request_needs_a_sign_in_except_for_the_health(self):
        """id: ADR-2026-12-23-8ka"""
        refused = self.ask(DATA)
        self.assertEqual(
            (refused.status, refused.json()["code"]), (401, "unauthorized")
        )
        self.assertEqual(
            validate_response(load_spec(), DATA, "get", "401", refused.json()), []
        )
        wrong = {"Cookie": "__Host-reelbox-login-token=other"}
        self.assertEqual(self.ask(DATA, wrong).status, 401)
        self.assertEqual(self.ask("/media/file?path=a.mp4").status, 401)
        self.assertEqual(self.ask("/health").status, 200)
        self.assertEqual(self.ask("/health", method="POST").status, 401)
        page = self.ask("/media?q=a", HTML)
        self.assertEqual(page.location, "/login?to=%2Fmedia%3Fq%3Da")
        self.assertEqual(self.ask("/login", method="POST").status, 405)

    def test_the_start_page_links_to_the_sign_out(self):
        """id: ADR-2026-12-23-8ka"""
        _start, _back, signed_in = self.sign_in()
        page = self.ask("/", signed_in)
        self.assertEqual(page.status, 200)
        self.assertIn('<a href="https://localhost:8453">', page.text)

    def test_another_site_cannot_send_a_request(self):
        """id: ADR-2026-12-23-8ka"""
        _start, _back, signed_in = self.sign_in()
        body = {"hosts": ["example.org"]}
        for origin in ("https://127.0.0.1:1", "https://example.org", "null"):
            headers = {**signed_in, "Origin": origin}
            answer = self.ask(DATA, headers, "PUT", body)
            self.assertEqual(
                (answer.status, answer.json()["code"]), (403, "foreign_origin")
            )
        own = {**signed_in, "Origin": self.base}
        self.assertEqual(self.ask(DATA, own, "PUT", body).status, 200)
        foreign = {**signed_in, "Host": "example.org"}
        for path in (DATA, "/login"):
            answer = self.ask(path, foreign)
            self.assertEqual(
                (answer.status, answer.json()["code"]), (403, "foreign_host")
            )

    def test_a_sign_out_counts_within_a_minute_and_one_question_serves_a_minute(self):
        """id: ADR-2026-12-23-8ka"""
        _start, _back, signed_in = self.sign_in()
        with ThreadPoolExecutor(3) as pool:
            answers = list(pool.map(lambda _: self.ask(DATA, signed_in), range(3)))
        self.assertEqual([answer.status for answer in answers], [200, 200, 200])
        self.assertEqual(self.login.questions, 1)
        self.login.active = False
        self.now = 59.0
        self.assertEqual(self.ask(DATA, signed_in).status, 200)
        self.now = 60.0
        self.assertEqual(self.ask(DATA, signed_in).status, 401)

    def test_made_up_cookies_do_not_fill_the_memory(self):
        """id: ADR-2026-12-23-8ka"""
        service = LoginService(self.folder, "https://127.0.0.1:1")
        service._ask_is_active = lambda token: False
        for number in range(250):
            service.is_active(str(number))
        self.assertEqual(len(service._kept), 200)

    def test_a_silent_service_lets_nobody_in_and_says_so(self):
        """id: ADR-2026-12-23-8ka"""
        _start, _back, signed_in = self.sign_in()
        self.login.shutdown()
        self.login.server_close()
        answer = self.ask(DATA, signed_in)
        self.assertEqual(
            (answer.status, answer.json()["code"]), (503, "login_service_silent")
        )
        self.assertEqual(self.ask("/login", HTML).status, 503)
        page = self.ask("/", {**signed_in, **HTML})
        self.assertEqual((page.status, "make run" in page.text), (503, True))
        silent = "login service: no answer (ConnectionRefusedError)"
        self.assertEqual(self.log, [silent] * 3)


class TokenFileTests(LoginCase):
    token = TOKEN

    def test_a_program_uses_the_token_and_a_browser_the_sign_in(self):
        """id: ADR-2026-12-23-8ka"""
        bearer = {"Authorization": f"Bearer {TOKEN}"}
        self.assertEqual(self.ask(DATA, bearer).status, 200)
        self.assertEqual(self.ask(DATA, {"Authorization": "Bearer x"}).status, 401)
        self.assertEqual(self.ask(DATA, self.sign_in()[2]).status, 200)


class EnvironmentTests(unittest.TestCase):
    def test_only_an_api_that_runs_alone_has_a_sign_in(self):
        """id: ADR-2026-12-23-8ka"""
        env = {"HOME": "/home/me", "ORGME_LOGIN_CLIENT_DIR": "/login-client"}
        alone = subsystem.folders_from(env)
        self.assertIsNotNone(api.login_gate_from(env, alone))
        self.assertIsNone(api.login_gate_from({}, alone))
        pod = subsystem.folders_from({**env, "ORGME_SUBSYSTEM_DIR": "/data"})
        self.assertIsNone(api.login_gate_from(env, pod))

    def test_the_service_has_an_https_address(self):
        """id: ADR-2026-12-23-8ka"""
        env = {"ORGME_LOGIN_CLIENT_DIR": "/x", "ORGME_LOGIN_URL": "http://127.0.0.1:1"}
        with self.assertRaisesRegex(ValueError, "not an https address"):
            login_service_from(env)
