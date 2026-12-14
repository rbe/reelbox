"""Shared HTTP contract. `make test` loads this module, and `python3 shared/contract_test.py` runs it."""

from __future__ import annotations

import json
import os
import ssl
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.api import PATH_COMMAND, make_server  # noqa: E402
from server.tls import certificate_files, server_context  # noqa: E402
from shared.validate_openapi import (  # noqa: E402
    load_cases,
    load_spec,
    validate_instance,
    validate_request,
    validate_response,
)


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = load_spec()
        cls.cases = load_cases()
        cls._tls = tempfile.TemporaryDirectory()
        cert, key = certificate_files(Path(cls._tls.name))
        cls.client = ssl.create_default_context(cafile=str(cert))
        cls.httpd = make_server("127.0.0.1", 0, server_context(cert, key))
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.httpd.server_address[:2]
        cls.host = host
        cls.port = port
        cls.base = f"https://{host}:{port}"
        cls._home = tempfile.TemporaryDirectory()
        cls._saved_env = {
            key: os.environ.get(key)
            for key in (
                "HOME",
                "XDG_CONFIG_HOME",
                "XDG_DATA_HOME",
                "XDG_CACHE_HOME",
                "COOKIES",
            )
        }
        home = cls._home.name
        os.environ["HOME"] = home
        os.environ["XDG_CONFIG_HOME"] = os.path.join(home, "config")
        os.environ["XDG_DATA_HOME"] = os.path.join(home, "data")
        os.environ["XDG_CACHE_HOME"] = os.path.join(home, "cache")
        os.environ["COOKIES"] = os.path.join(home, "missing-cookies.txt")

    @classmethod
    def tearDownClass(cls) -> None:
        for key, value in cls._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        cls._home.cleanup()
        cls._tls.cleanup()
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)

    def test_every_path_has_a_valid_request_and_response(self) -> None:
        """id: ADR-0004"""
        request_paths = {
            case["path"] for case in self.cases["requests"] if case["valid"]
        }
        response_paths = {
            case["path"]
            for case in self.cases["responses"]
            if case["valid"] and case["status"] in ("200", "202")
        }
        self.assertEqual(request_paths, set(self.spec["paths"]))
        self.assertEqual(response_paths, set(self.spec["paths"]))
        self.assertLessEqual(set(PATH_COMMAND), set(self.spec["paths"]))

    def test_request_cases(self) -> None:
        """id: ADR-0004"""
        for case in self.cases["requests"]:
            errors = validate_request(
                self.spec, case["path"], case["method"], case["body"]
            )
            if case["valid"]:
                self.assertEqual(errors, [], case["name"])
            else:
                self.assertNotEqual(errors, [], case["name"])

    def test_response_cases(self) -> None:
        """id: ADR-0004"""
        for case in self.cases["responses"]:
            errors = validate_response(
                self.spec,
                case["path"],
                case["method"],
                case["status"],
                case["body"],
            )
            if case["valid"]:
                self.assertEqual(errors, [], case["name"])
            else:
                self.assertNotEqual(errors, [], case["name"])

    def test_generated_types_are_committed(self) -> None:
        """id: ADR-0004"""
        text = (ROOT / "shared" / "types.ts").read_text(encoding="utf-8")
        self.assertIn("DoctorRequest", text)
        self.assertIn("instagram-check-cookies", text)

    def test_live_cases(self) -> None:
        """id: ADR-0004"""
        previous = os.environ.get("COOKIES")
        os.environ["COOKIES"] = os.path.join(os.environ["HOME"], "missing-cookies.txt")
        try:
            for case in self.cases["live"]:
                status, payload = self.post(case["path"], case["body"])
                self.assertEqual(status, case["status"], case["name"])
                errors = validate_response(
                    self.spec, case["path"], "post", status, payload
                )
                self.assertEqual(errors, [], case["name"])
                if "command" in case:
                    self.assertEqual(payload["command"], case["command"], case["name"])
                if "exit_code" in case:
                    self.assertEqual(
                        payload["exit_code"], case["exit_code"], case["name"]
                    )
                if "stdout_contains" in case:
                    self.assertIn(
                        case["stdout_contains"], payload["stdout"], case["name"]
                    )
                if "stderr_contains" in case:
                    self.assertIn(
                        case["stderr_contains"], payload["stderr"], case["name"]
                    )
                if case["status"] == 400:
                    self.assertNotIn("secret", json.dumps(payload))
        finally:
            if previous is None:
                os.environ.pop("COOKIES", None)
            else:
                os.environ["COOKIES"] = previous

    def test_unknown_path_and_method(self) -> None:
        """id: ADR-0004"""
        status, payload = self.post("/nope", {})
        self.assertEqual(status, 404)
        self.assertEqual(
            validate_instance(
                self.spec, {"$ref": "#/components/schemas/Error"}, payload
            ),
            [],
        )
        status, payload = self.request("GET", "/download")
        self.assertEqual(status, 405)
        self.assertEqual(payload["code"], "method_not_allowed")

    def test_rejects_a_body_that_is_not_json(self) -> None:
        """id: ADR-0004"""
        status, payload = self.post(
            "/download",
            None,
            raw=b"{",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "bad_request")
        status, payload = self.post(
            "/download",
            None,
            raw=b'{"url":"https://example.com/video.mp4"}',
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "bad_request")

    def test_cookie_values_stay_out_of_the_response(self) -> None:
        """id: ADR-0001"""
        previous = os.environ.get("COOKIES")
        with tempfile.TemporaryDirectory() as directory:
            jar = Path(directory) / "cookies.txt"
            jar.write_text(
                "# Netscape HTTP Cookie File\n"
                ".instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tsuper-secret-session\n"
                ".instagram.com\tTRUE\t/\tTRUE\t0\tcsrftoken\tsuper-secret-csrf\n"
                ".instagram.com\tTRUE\t/\tTRUE\t0\tds_user_id\t123456\n",
                encoding="utf-8",
            )
            jar.chmod(0o600)
            os.environ["COOKIES"] = str(jar)
            try:
                status, payload = self.post("/instagram/cookies", {})
            finally:
                if previous is None:
                    os.environ.pop("COOKIES", None)
                else:
                    os.environ["COOKIES"] = previous
        self.assertEqual(status, 200)
        self.assertEqual(payload["command"], "instagram-check-cookies")
        self.assertEqual(payload["exit_code"], 0)
        rendered = json.dumps(payload)
        self.assertIn("sessionid, csrftoken, ds_user_id present", payload["stdout"])
        self.assertNotIn("super-secret-session", rendered)
        self.assertNotIn("super-secret-csrf", rendered)

    def post(
        self,
        path: str,
        body: dict[str, Any] | None,
        headers: dict[str, str] | None = None,
        raw: bytes | None = None,
    ) -> tuple[int, dict[str, Any]]:
        return self.request("POST", path, body, headers, raw)

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        raw: bytes | None = None,
    ) -> tuple[int, dict[str, Any]]:
        if raw is None:
            data = (
                None
                if body is None and method == "GET"
                else json.dumps(body or {}).encode("utf-8")
            )
        else:
            data = raw
        header_map = {}
        if data is not None and method != "GET":
            header_map["Content-Type"] = "application/json"
        if headers:
            header_map.update(headers)
        request = urllib.request.Request(
            self.base + path, data=data, headers=header_map, method=method
        )
        try:
            with urllib.request.urlopen(request, context=self.client) as response:
                status = response.status
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            status = err.code
            payload = json.loads(err.read().decode("utf-8"))
        return status, payload


if __name__ == "__main__":
    unittest.main()
