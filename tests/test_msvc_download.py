"""P0.2-A security and installer-policy tests; no real network or executable."""
import ctypes
import hashlib
import http.client
import io
import json
import ssl
import subprocess
import sys
import time
import tempfile
import unittest
from contextlib import redirect_stdout
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import Diagnostics
import MSVC_Download as msvc


VALID = {"status": "Valid", "type": "Authenticode", "publisher": "Microsoft Corporation",
         "chain_valid": True, "thumbprint": "A" * 40, "trust_policy": "WinVerifyTrust/Authenticode",
         "signature_requested_index": 0, "signature_index": 0, "secondary_signature_count": 0,
         "provider_signer_count": 1, "signature_index_evidence": "reported"}
PAYLOAD = b"mock data, never an executable"
CENTRAL_WARN = {"decision": "warn", "reason": "central_runtime_unverified",
                "registry": {"status": "absent"}, "dlls": {"MSVCP140.dll": "not loadable from System32"}}
NATIVE_FAILURE = {"status": "failed", "failure_kind": "native_process", "gpu_offload": None}


def response(status=200, body=PAYLOAD, headers=None):
    h = Message()
    for key, value in (headers if headers is not None else [("Content-Length", str(len(body)))]):
        h[key] = value
    return Mock(status=status, headers=h, read1=io.BytesIO(body).read1)


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "new.part"
        patcher = patch.object(msvc.http.client, "HTTPSConnection")
        self.connection = patcher.start()
        self.addCleanup(patcher.stop)
        self.conn = self.connection.return_value
        self.conn.getresponse.return_value = response()

    def test_complete_official_https_download(self):
        self.assertEqual(msvc._transfer(self.path), len(PAYLOAD))
        self.assertEqual(self.path.read_bytes(), PAYLOAD)
        args = self.connection.call_args
        self.assertEqual(args.args, ("aka.ms",))
        self.assertEqual(args.kwargs["port"], 443)
        self.assertEqual(args.kwargs["timeout"], msvc.IO_TIMEOUT)
        self.assertTrue(args.kwargs["context"].check_hostname)
        self.assertEqual(args.kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(self.conn.request.call_args.args[:2], ("GET", "/vc14/vc_redist.x64.exe"))
        self.conn.close.assert_called_once()

    def test_official_redirects_checked_before_connection(self):
        self.conn.getresponse.side_effect = [
            response(302, headers=[("Location", "https://download.visualstudio.microsoft.com/download/pr/example/vc_redist.x64.exe")]),
            response()]
        self.assertEqual(msvc._transfer(self.path), len(PAYLOAD))
        self.assertEqual([call.args[0] for call in self.connection.call_args_list],
                         ["aka.ms", "download.visualstudio.microsoft.com"])
        self.assertEqual(self.conn.close.call_count, 2)

    def test_documented_microsoft_resolver_and_download_hosts(self):
        self.conn.getresponse.side_effect = [
            response(302, headers=[("Location", "https://go.microsoft.com/fwlink/?linkid=1")]),
            response(302, headers=[("Location", "https://download.visualstudio.com/download/pr/example/vc_redist.x64.exe")]),
            response()]
        self.assertEqual(msvc._transfer(self.path), len(PAYLOAD))
        self.assertEqual([call.args[0] for call in self.connection.call_args_list],
                         ["aka.ms", "go.microsoft.com", "download.visualstudio.com"])

    def test_rejects_untrusted_redirects(self):
        for url in ("http://download.microsoft.com/redist.exe", "https://example.com/redist.exe",
                    "https://download.microsoft.com.evil.example/redist.exe",
                    "https://evil.example@download.microsoft.com/redist.exe",
                    "https://download.microsoft.com:8443/redist.exe", "https://download.microsoft.com/redist.exe#x",
                    "https://download.microsoft.com\\@evil.example/x", "https://download.microsoft.com/\nx"):
            with self.subTest(url=url):
                self.connection.reset_mock()
                self.conn.getresponse.return_value = response(302, headers=[("Location", url)])
                with self.assertRaises(msvc.DownloadError):
                    msvc._transfer(self.path)
                self.assertEqual(self.connection.call_count, 1)
                self.assertFalse(self.path.exists())

    def test_redirect_loop_and_multiple_locations(self):
        for headers in ([("Location", msvc.OFFICIAL_URL)], [("Location", "/one"), ("Location", "/two")], []):
            with self.subTest(headers=headers):
                self.conn.getresponse.return_value = response(302, headers=headers)
                with self.assertRaises(msvc.DownloadError):
                    msvc._transfer(self.path)
                self.assertFalse(self.path.exists())

    def test_redirect_limit(self):
        self.conn.getresponse.side_effect = [response(302, headers=[("Location", f"/r{i}")])
                                             for i in range(msvc.MAX_REDIRECTS + 1)]
        with self.assertRaises(msvc.DownloadError):
            msvc._transfer(self.path)
        self.assertEqual(self.connection.call_count, msvc.MAX_REDIRECTS + 1)

    def test_network_and_timeout_propagate_to_worker(self):
        for error in (ConnectionError("offline"), TimeoutError("slow"), ssl.SSLError("bad certificate"),
                      http.client.IncompleteRead(b"partial")):
            with self.subTest(error=error):
                self.conn.request.side_effect = error
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(msvc._worker_main("transfer", str(self.path)), 1)
                self.assertIs(json.loads(output.getvalue())["ok"], False)
                self.assertFalse(self.path.exists())

    def test_incomplete_or_excess_bytes(self):
        for size in (len(PAYLOAD) + 1, len(PAYLOAD) - 1):
            with self.subTest(size=size):
                self.conn.getresponse.return_value = response(headers=[("Content-Length", str(size))])
                with self.assertRaises(msvc.DownloadError):
                    msvc._transfer(self.path)
                self.path.unlink()

    def test_unacceptable_response_headers_and_sizes(self):
        for headers in ([], [("Content-Length", "0")], [("Content-Length", str(msvc.MAX_BYTES + 1))],
                        [("Content-Length", "3"), ("Content-Length", "3")], [("Content-Length", "-1")],
                        [("Content-Length", "5"), ("Transfer-Encoding", "chunked")],
                        [("Content-Length", "5"), ("Content-Encoding", "gzip")],
                        [("Content-Length", "5"), ("Content-Range", "bytes 0-4/9")]):
            with self.subTest(headers=headers):
                self.conn.getresponse.return_value = response(headers=headers)
                with self.assertRaises(msvc.DownloadError):
                    msvc._transfer(self.path)
                self.assertFalse(self.path.exists())

    def test_malformed_header_defects_refused_before_file_creation(self):
        res = response()
        res.headers.defects.append(ValueError("malformed header"))
        self.conn.getresponse.return_value = res
        with self.assertRaisesRegex(msvc.DownloadError, "Malformed HTTP"):
            msvc._transfer(self.path)
        self.assertFalse(self.path.exists())
        res.close.assert_called_once()

    def test_non_200_rejected(self):
        for status in (206, 404, 500):
            with self.subTest(status=status):
                self.conn.getresponse.return_value = response(status)
                with self.assertRaises(msvc.DownloadError):
                    msvc._transfer(self.path)
                self.assertFalse(self.path.exists())

    def test_exclusive_write_does_not_overwrite_existing_file(self):
        self.path.write_bytes(b"personal")
        with self.assertRaises(FileExistsError):
            msvc._transfer(self.path)
        self.assertEqual(self.path.read_bytes(), b"personal")

    def test_worker_deadline_kills_before_cleanup(self):
        child = MagicMock()
        child.communicate.side_effect = [subprocess.TimeoutExpired("worker", 180), ("", "")]
        child.poll.side_effect = [None, -9]
        with patch.object(msvc.subprocess, "Popen", return_value=child):
            with self.assertRaisesRegex(msvc.DownloadError, "timed out"):
                msvc._bounded_transfer(self.path)
        child.kill.assert_called_once()
        child.wait.assert_called_once_with(timeout=msvc.WORKER_CLEANUP_TIMEOUT)
        child.stdout.close.assert_called_once()
        child.stderr.close.assert_called_once()

    def test_worker_protocol_and_start_failure(self):
        for exitcode, evidence, expected in ((0, {"ok": True, "result": len(PAYLOAD)}, len(PAYLOAD)),
                                             (1, {"ok": True, "result": len(PAYLOAD)}, None),
                                             (0, {"ok": False, "detail": "network failure"}, None),
                                             (0, {"ok": True, "result": msvc.MAX_BYTES + 1}, None),
                                             (0, {"ok": True, "result": True}, None),
                                             (0, {"ok": 1, "result": len(PAYLOAD)}, None),
                                             (0, [], None), (0, {"ok": True}, None)):
            with self.subTest(exitcode=exitcode, evidence=evidence), \
                 patch.object(msvc, "_capture_worker", return_value=(exitcode, json.dumps(evidence))):
                if expected is None:
                    with self.assertRaises(msvc.DownloadError):
                        msvc._bounded_transfer(self.path)
                else:
                    self.assertEqual(msvc._bounded_transfer(self.path), expected)
        with patch.object(msvc.subprocess, "Popen", side_effect=PermissionError("unavailable")):
            with self.assertRaisesRegex(msvc.DownloadError, "Could not run"):
                msvc._bounded_transfer(self.path)

    def test_worker_interrupt_kills_and_reaps_before_return(self):
        child = MagicMock()
        child.communicate.side_effect = [KeyboardInterrupt(), ("", "")]
        child.poll.side_effect = [None, -9]
        with patch.object(msvc.subprocess, "Popen", return_value=child):
            with self.assertRaises(KeyboardInterrupt):
                msvc._bounded_transfer(self.path)
        child.kill.assert_called_once()
        child.wait.assert_called_once_with(timeout=msvc.WORKER_CLEANUP_TIMEOUT)
        child.stdout.close.assert_called_once()

    def test_worker_cleanup_failure_never_returns_evidence(self):
        child = MagicMock()
        child.communicate.side_effect = subprocess.TimeoutExpired("worker", 180)
        child.poll.return_value = None
        child.wait.side_effect = subprocess.TimeoutExpired("worker", 5)
        with patch.object(msvc.subprocess, "Popen", return_value=child):
            with self.assertRaisesRegex(msvc.DownloadError, "termination"):
                msvc._bounded_transfer(self.path)
        child.kill.assert_called_once()

    def test_worker_binary_capture_bad_utf8_rejected(self):
        child = MagicMock()
        child.returncode = 0
        child.poll.return_value = 0
        child.communicate.return_value = (b"\xff", b"")
        with patch.object(msvc.subprocess, "Popen", return_value=child):
            with self.assertRaises(msvc.DownloadError):
                msvc._bounded_transfer(self.path)
        child.stdout.close.assert_called_once()

    def test_real_private_worker_import_and_protocol_without_network(self):
        with self.assertRaisesRegex(msvc.DownloadError, "Unknown worker operation"):
            msvc._run_worker("not-an-operation", self.path, 5)
        self.assertFalse(self.path.exists())

    def test_real_isolated_worker_timeout_without_network(self):
        # Substitute a harmless local child, never a downloader. If the child
        # survives timeout, it writes a marker later and the test fails.
        command = "import pathlib, sys, time; time.sleep(0.5); pathlib.Path(sys.argv[3]).write_text('late')"
        with patch.object(msvc, "_WORKER_CODE", command):
            with self.assertRaisesRegex(msvc.DownloadError, "timed out"):
                msvc._run_worker("transfer", self.path, 0.1)
        time.sleep(0.6)
        self.assertFalse(self.path.exists())

    def chunked_response(self, wire, headers=b"Transfer-Encoding: chunked\r\n"):
        # Actual CPython HTTPResponse parser over in-memory wire bytes, not a
        # real socket, avoiding mocks for chunk delimiting/trailer behavior.
        sock = Mock()
        sock.makefile.return_value = io.BytesIO(b"HTTP/1.1 200 OK\r\n" + headers + b"\r\n" + wire)
        res = http.client.HTTPResponse(sock)
        res.begin()
        self.conn.getresponse.return_value = res
        return res

    def test_chunked_complete_with_extensions_and_trailer(self):
        res = self.chunked_response(b"3;foo=bar\r\nabc\r\n2\r\nde\r\n0\r\nX-Trace: ok\r\n\r\n")
        self.assertEqual(msvc._transfer(self.path), 5)
        self.assertEqual(self.path.read_bytes(), b"abcde")
        self.assertTrue(res.isclosed())

    def test_chunked_incomplete_or_invalid_delimiters_never_succeed(self):
        for wire in (b"3\r\nabc\r\n", b"3\r\nab", b"3\r\nabcXX0\r\n\r\n",
                     b"3\r\nabc\r\n0\r\n", b"3\r\nabc\r\n0\r\nX-Foo: x\r\n",
                     b"3\nabc\r\n0\r\n\r\n", b"xyz\r\n", b"0\r\n\r\n",
                     b"1\r\na\r\n0\r\nContent-Length: 9\r\n\r\n"):
            with self.subTest(wire=wire):
                res = self.chunked_response(wire)
                with self.assertRaises(msvc.DownloadError):
                    msvc._transfer(self.path)
                self.assertTrue(res.isclosed())
                self.path.unlink(missing_ok=True)

    def test_chunked_limits_and_ambiguous_framing(self):
        with patch.object(msvc, "MAX_BYTES", 4):
            self.chunked_response(b"3\r\nabc\r\n2\r\nde\r\n0\r\n\r\n")
            with self.assertRaises(msvc.DownloadError):
                msvc._transfer(self.path)
        self.path.unlink()
        with patch.object(msvc, "MAX_TRAILERS", 5):
            self.chunked_response(b"1\r\na\r\n0\r\nX-Foo: x\r\n\r\n")
            with self.assertRaises(msvc.DownloadError):
                msvc._transfer(self.path)
        self.path.unlink()
        for headers in (b"Transfer-Encoding: chunked\r\nContent-Length: 3\r\n",
                        b"Transfer-Encoding: gzip, chunked\r\n", b"Transfer-Encoding: chunked\r\nTransfer-Encoding: chunked\r\n"):
            with self.subTest(headers=headers):
                self.chunked_response(b"3\r\nabc\r\n0\r\n\r\n", headers)
                with self.assertRaises(msvc.DownloadError):
                    msvc._transfer(self.path)
                self.assertFalse(self.path.exists())


class VerificationTests(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(msvc.platform, "system", return_value="Windows"),
                  patch.object(msvc.platform, "machine", return_value="AMD64")):
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(msvc, "_bounded_transfer", side_effect=self.fake_transfer)
        self.transfer = p.start()
        self.addCleanup(p.stop)
        self.signature_patcher = patch.object(msvc, "_signature_evidence", return_value=VALID)
        self.signature = self.signature_patcher.start()
        self.addCleanup(self.signature_patcher.stop)
        self.directory = None

    def fake_transfer(self, path):
        self.directory = path.parent
        path.write_bytes(PAYLOAD)
        return len(PAYLOAD)

    def request(self, consent="YES"):
        with redirect_stdout(io.StringIO()) as output:
            result = msvc.download_verified_runtime(confirm=Mock(return_value=consent))
        self.assertIn(msvc.OFFICIAL_URL, output.getvalue())
        if self.directory is not None:
            self.assertFalse(self.directory.exists(), "owned temp directory must be cleaned")
        return result

    def test_consent_denied_does_not_create_temp_or_connect(self):
        for no in ("", "   ", "n", " NÃO ", "nao", " NO ", "YES please", "s im", None):
            with self.subTest(no=no), patch.object(msvc.tempfile, "TemporaryDirectory") as tmp:
                self.assertEqual(self.request(no)["status"], "cancelled")
                tmp.assert_not_called()
        self.transfer.assert_not_called()
        self.signature.assert_not_called()

    def test_bilingual_affirmative_download_consent(self):
        for yes in ("s", " SIM ", "y", " YeS ", "yes"):
            with self.subTest(yes=yes):
                self.assertEqual(self.request(yes)["status"], "verified")

    def test_eof_or_interrupt_declines(self):
        for error in (EOFError(), KeyboardInterrupt()):
            with self.subTest(error=error), redirect_stdout(io.StringIO()):
                self.assertEqual(msvc.download_verified_runtime(confirm=Mock(side_effect=error))["status"], "cancelled")
        self.transfer.assert_not_called()

    def test_non_windows_skips_consent_and_download(self):
        with patch.object(msvc.platform, "system", return_value="Linux"):
            confirm = Mock()
            self.assertEqual(msvc.download_verified_runtime(confirm=confirm)["status"], "not_applicable")
            confirm.assert_not_called()
        self.transfer.assert_not_called()

    def test_valid_download_records_hash_and_cleans_without_running(self):
        result = self.request()
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["sha256"], hashlib.sha256(PAYLOAD).hexdigest())
        self.assertEqual(result["bytes"], len(PAYLOAD))
        self.assertEqual(result["signature"], VALID)
        self.assertFalse(result["installed"])
        self.assertNotIn("path", result)
        self.assertEqual(self.signature.call_args.args[0].name, "vc_redist.x64.exe")

    def test_single_signature_evidence_records_null_index_without_installing(self):
        self.signature.return_value = dict(VALID, signature_index=None, signature_index_evidence="single_signature")
        result = self.request()
        self.assertEqual(result["status"], "verified")
        self.assertIsNone(result["signature"]["signature_index"])
        self.assertEqual(result["signature"]["signature_index_evidence"], "single_signature")
        self.assertFalse(result["installed"])
        self.assertNotIn("path", result)
        self.signature.return_value = dict(self.signature.return_value, secondary_signature_count=1)
        result = self.request()
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["installed"])

    def test_all_signature_failures_are_rejected_and_cleaned(self):
        for changed in ({"status": "NotSigned"}, {"status": "HashMismatch"}, {"status": "NotTrusted"},
                        {"type": "Catalog"}, {"publisher": "Other Vendor"},
                        {"publisher": "Microsoft Corporation Evil"}, {"chain_valid": False},
                        {"chain_valid": "True"}, {"thumbprint": None}):
            with self.subTest(changed=changed):
                self.signature.return_value = dict(VALID, **changed)
                self.assertEqual(self.request()["status"], "failed")

    def test_missing_verifier_evidence_is_rejected(self):
        self.signature.side_effect = msvc.DownloadError("signature validation unavailable")
        self.assertEqual(self.request()["status"], "failed")

    def test_tampered_after_signature_is_rejected(self):
        for evidence in (VALID, dict(VALID, signature_index=None, signature_index_evidence="single_signature")):
            with self.subTest(evidence=evidence):
                def mutate(path):
                    path.write_bytes(b"x" * len(PAYLOAD))
                    return evidence
                self.signature.side_effect = mutate
                result = self.request()
                self.assertEqual(result["status"], "failed")
                self.assertFalse(result["installed"])

    def test_partial_and_write_failure_cleanup(self):
        for error in (PermissionError("no write"), OSError("disk full"), TimeoutError("network"),
                      msvc.DownloadError("incomplete")):
            def write_then_fail(path):
                self.directory = path.parent
                path.write_bytes(b"partial")
                raise error
            with self.subTest(error=error):
                self.transfer.side_effect = write_then_fail
                self.assertEqual(self.request()["status"], "failed")
        self.signature.assert_not_called()

    def test_mismatched_size_never_checks_signature(self):
        def short(path):
            self.fake_transfer(path)
            return len(PAYLOAD) + 1
        self.transfer.side_effect = short
        self.assertEqual(self.request()["status"], "failed")
        self.signature.assert_not_called()

    def test_temp_creation_failure_is_reported(self):
        with patch.object(msvc.tempfile, "TemporaryDirectory", side_effect=PermissionError("denied")):
            self.assertEqual(self.request()["status"], "failed")
        self.transfer.assert_not_called()

    def test_cleanup_failure_cannot_report_verified(self):
        for evidence in (VALID, dict(VALID, signature_index=None, signature_index_evidence="single_signature")):
            with self.subTest(evidence=evidence):
                real_temp = tempfile.TemporaryDirectory()
                self.addCleanup(real_temp.cleanup)
                manager = MagicMock()
                manager.__enter__.return_value = real_temp.name
                manager.__exit__.side_effect = PermissionError("cannot clean temp")
                self.signature.return_value = evidence
                with patch.object(msvc.tempfile, "TemporaryDirectory", return_value=manager), redirect_stdout(io.StringIO()):
                    result = msvc.download_verified_runtime(confirm=Mock(return_value="YES"))
                self.assertEqual(result["status"], "failed")
                self.assertFalse(result["installed"])
                self.assertIn("cleanup", result["detail"])

    def test_signature_command_is_static_and_never_executes_candidate(self):
        self.signature_patcher.stop()
        path = Path("C:/temp/with spaces ' São Paulo/vc_redist.x64.exe")
        output = json.dumps({"ok": True, "result": VALID})
        with patch.object(msvc, "_capture_worker", return_value=(0, output)) as run:
            self.assertEqual(msvc._signature_evidence(path), VALID)
        command, timeout = run.call_args.args
        self.assertEqual(command[0], sys.executable)
        self.assertEqual(command[1:3], ["-I", "-c"])
        self.assertEqual(command[-2:], ["signature", str(path)])
        self.assertNotIn(str(path), command[3])
        self.assertEqual(timeout, msvc.SIGNATURE_TIMEOUT)
        self.assertNotIn("powershell", command[0].lower())

    def test_signature_timeout_and_bad_protocol(self):
        self.signature_patcher.stop()
        for result in ((1, json.dumps({"ok": True, "result": VALID})), (0, "garbage"),
                       (0, "[]"), (0, json.dumps({"ok": True, "result": None})),
                       (0, " " * (msvc.MAX_WORKER_OUTPUT + 1)), (0, "")):
            with self.subTest(result=result), patch.object(msvc, "_capture_worker", return_value=result):
                with self.assertRaises(msvc.DownloadError):
                    msvc._signature_evidence(Path("candidate.exe"))
        with patch.object(msvc, "_capture_worker", side_effect=subprocess.TimeoutExpired("verify", 90)):
            with self.assertRaises(msvc.DownloadError):
                msvc._signature_evidence(Path("candidate.exe"))

    def test_wrong_process_architecture_fails_before_consent(self):
        for machine, bits in (("AMD64", 4), ("ARM64", 8), ("unknown", 8)):
            with self.subTest(machine=machine, bits=bits), patch.object(msvc.platform, "machine", return_value=machine), \
                 patch.object(msvc.struct, "calcsize", return_value=bits):
                consent = Mock(return_value="YES")
                self.assertEqual(msvc.download_verified_runtime(confirm=consent)["status"], "failed")
                consent.assert_not_called()
        self.transfer.assert_not_called()

    def test_interrupt_after_consent_cleans_partial_and_does_not_verify(self):
        def interrupt(path):
            self.fake_transfer(path)
            raise KeyboardInterrupt()
        self.transfer.side_effect = interrupt
        self.assertEqual(self.request()["status"], "failed")
        self.signature.assert_not_called()

    def test_signature_evidence_without_native_policy_is_rejected(self):
        self.signature.return_value = {key: value for key, value in VALID.items() if key != "trust_policy"}
        self.assertEqual(self.request()["status"], "failed")


class NativeTrustPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "with spaces ' São Paulo.exe"
        self.path.write_bytes(PAYLOAD)  # dummy, never a PE or real signature
        self.blob = ctypes.create_string_buffer(b"fake DER")
        self.context = msvc._CERT_CONTEXT_PREFIX(1, ctypes.addressof(self.blob), len(b"fake DER"))
        self.leaf = msvc._CRYPT_PROVIDER_CERT_PREFIX(ctypes.sizeof(msvc._CRYPT_PROVIDER_CERT_PREFIX), ctypes.addressof(self.context))
        self.signer_state = msvc._CRYPT_PROVIDER_SGNR_PREFIX()
        self.signer_state.cbStruct = ctypes.sizeof(self.signer_state)
        self.signer_state.csCertChain = 1
        self.signer_state.pasCertChain = ctypes.addressof(self.leaf)
        self.provider_state = msvc._CRYPT_PROVIDER_DATA_PREFIX()
        self.provider_state.cbStruct = ctypes.sizeof(self.provider_state)
        self.provider_state.csSigners = 1
        self.provider_state.pasSigners = ctypes.addressof(self.signer_state)
        self.verify_status = 0
        self.state_handle = 33
        self.verified_index = 0
        self.secondary_count = 0
        self.close_status = 0
        self.states = []
        self.publisher = "Microsoft Corporation"
        self.provider = Mock(return_value=ctypes.addressof(self.provider_state))
        self.signer = Mock(return_value=ctypes.addressof(self.signer_state))
        self.certificate = Mock(return_value=ctypes.pointer(self.leaf))
        self.verify = Mock(side_effect=self.fake_verify)
        self.name = Mock(side_effect=self.fake_name)

    def fake_verify(self, hwnd, guid, data):
        value = ctypes.cast(data, ctypes.POINTER(msvc._WINTRUST_DATA)).contents
        self.states.append(value.dwStateAction)
        self.assertEqual(hwnd.value, ctypes.c_void_p(-1).value)
        self.assertEqual(value.cbStruct, ctypes.sizeof(msvc._WINTRUST_DATA))
        self.assertEqual(value.dwUIChoice, 2)
        self.assertEqual(value.fdwRevocationChecks, 1)
        self.assertEqual(value.dwUnionChoice, 1)
        self.assertEqual(value.dwProvFlags, 0x6080)
        self.assertFalse(value.dwProvFlags & 0x800)  # not lifetime signing; native timestamp policy
        self.assertFalse(value.dwProvFlags & 0x1000)  # not cache-only
        self.assertEqual(value.pFile.contents.pcwszFilePath, str(self.path.resolve()))
        action = ctypes.cast(guid, ctypes.POINTER(msvc._GUID)).contents
        self.assertEqual(action.Data1, 0x00AAC56B)
        self.assertEqual(bytes(action.Data4), bytes.fromhex("8cc200c04fc295ee"))
        if value.dwStateAction == 1:
            settings = value.pSignatureSettings.contents
            self.assertEqual(settings.cbStruct, ctypes.sizeof(msvc._WINTRUST_SIGNATURE_SETTINGS))
            self.assertEqual((settings.dwIndex, settings.dwFlags, settings.cSecondarySigs, settings.dwVerifiedSigIndex),
                             (0, 3, 0xffffffff, 0xffffffff))
            if self.verified_index is not None:
                settings.dwVerifiedSigIndex = self.verified_index
            if self.secondary_count is not None:
                settings.cSecondarySigs = self.secondary_count
            value.hWVTStateData = self.state_handle
            return self.verify_status
        return self.close_status

    def fake_name(self, cert, kind, flags, reserved, buffer, count):
        self.assertEqual(cert, ctypes.addressof(self.context))
        self.assertEqual((kind, flags), (4, 0))
        size = len(self.publisher) + 1
        if buffer is not None:
            buffer.value = self.publisher
        return size

    def native(self):
        with patch.object(msvc, "_signature_api", return_value=(self.verify, self.provider, self.signer, self.certificate, self.name)):
            return msvc._native_signature(self.path)

    def test_native_trust_timestamp_policy_and_same_signer_identity(self):
        evidence = self.native()
        msvc._validate_evidence(evidence)
        self.assertEqual(evidence["trust_policy"], "WinVerifyTrust/Authenticode")
        self.assertEqual(evidence["thumbprint"], hashlib.sha1(b"fake DER", usedforsecurity=False).hexdigest().upper())
        self.assertEqual(self.states, [1, 2])
        self.provider.assert_called_once_with(33)
        self.signer.assert_called_once_with(ctypes.addressof(self.provider_state), 0, 0, 0)
        self.certificate.assert_called_once_with(ctypes.addressof(self.signer_state), 0)

    def test_native_nonzero_statuses_are_never_success(self):
        # Positive LONGs, bad digest, invalid timestamp, revocation unavailable,
        # expired unsigned timestamp and untrusted publisher must all fail.
        for status in (1, 0x80096010, 0x80096005, 0x80092013, 0x800B0101, 0x800B0004):
            with self.subTest(status=status):
                self.states.clear()
                self.verify_status = status
                with self.assertRaisesRegex(msvc.DownloadError, "trust check failed"):
                    self.native()
                self.assertEqual(self.states, [1, 2])
        self.provider.assert_not_called()

    def test_native_wrong_signer_or_missing_provider_state_rejected(self):
        self.publisher = "Other Vendor"
        with self.assertRaises(msvc.DownloadError):
            self.native()
        self.assertEqual(self.states, [1, 2])
        self.provider.return_value = None
        with self.assertRaises(msvc.DownloadError):
            self.native()
        self.assertEqual(self.states, [1, 2, 1, 2])

    def test_native_wrong_or_ambiguous_missing_signature_index_rejected(self):
        for index, count in ((1, 0), (1, 1), (None, 1), (None, None), (None, 0xffffffff)):
            with self.subTest(index=index, count=count):
                self.verified_index = index
                self.secondary_count = count
                self.states.clear()
                with self.assertRaisesRegex(msvc.DownloadError, "signature index.*reported=0x"):
                    self.native()
                self.assertEqual(self.states, [1, 2])
        self.provider.assert_not_called()

    def test_unwritten_index_only_accepted_with_proven_unique_signature(self):
        self.verified_index = None  # API does not modify the sentinel
        self.secondary_count = 0    # explicitly writes the requested count
        evidence = self.native()
        self.assertIsNone(evidence["signature_index"])
        self.assertEqual(evidence["signature_requested_index"], 0)
        self.assertEqual(evidence["secondary_signature_count"], 0)
        self.assertEqual(evidence["provider_signer_count"], 1)
        self.assertEqual(evidence["signature_index_evidence"], "single_signature")
        msvc._validate_evidence(evidence)
        self.assertEqual(self.states, [1, 2])

    def test_reported_primary_with_secondary_signatures_is_not_a_fallback(self):
        self.verified_index = 0
        self.secondary_count = 2
        result = self.native()
        self.assertEqual(result["signature_index"], 0)
        self.assertEqual(result["secondary_signature_count"], 2)
        self.assertEqual(result["signature_index_evidence"], "reported")
        self.assertEqual(self.states, [1, 2])  # no secondary signature retry
        msvc._validate_evidence(result)

    def test_unwritten_index_with_ambiguous_provider_signers_is_rejected(self):
        self.verified_index = None
        for count in (0, 2):
            with self.subTest(count=count):
                self.provider_state.csSigners = count
                self.states.clear()
                with self.assertRaisesRegex(msvc.DownloadError, "signer state"):
                    self.native()
                self.assertEqual(self.states, [1, 2])
        self.signer.assert_not_called()

    def test_signer_error_or_missing_chain_rejected_even_with_zero_native_status(self):
        self.verified_index = None
        for error, count, kind in ((1, 1, 0), (0, 0, 0), (0, 1, 0x10)):
            with self.subTest(error=error, count=count, kind=kind):
                self.signer_state.dwError = error
                self.signer_state.csCertChain = count
                self.signer_state.dwSignerType = kind
                self.states.clear()
                with self.assertRaisesRegex(msvc.DownloadError, "signer or certificate chain"):
                    self.native()
                self.assertEqual(self.states, [1, 2])
        self.certificate.assert_not_called()

    def test_unwritten_index_with_inconsistent_signer_or_certificate_pointer_fails(self):
        self.verified_index = None
        self.signer.return_value = ctypes.addressof(self.leaf)
        with self.assertRaisesRegex(msvc.DownloadError, "inconsistent Authenticode provider signer"):
            self.native()
        self.signer.return_value = ctypes.addressof(self.signer_state)
        unrelated = msvc._CRYPT_PROVIDER_CERT_PREFIX(ctypes.sizeof(self.leaf), self.leaf.pCert)
        self.certificate.return_value = ctypes.pointer(unrelated)
        with self.assertRaisesRegex(msvc.DownloadError, "Missing verified signing certificate"):
            self.native()
        self.assertEqual(self.states, [1, 2, 1, 2])

    def test_unwritten_index_cannot_override_native_failure_or_other_publisher(self):
        self.verified_index = None
        for status in (0x80092013, 0x80096010, 0x800B0100, 0x800B0109, 0x800B010C):
            # Offline revocation, bad digest, no signature, untrusted root, revoked cert.
            with self.subTest(status=status):
                self.states.clear()
                self.verify_status = status
                with self.assertRaisesRegex(msvc.DownloadError, "trust check failed"):
                    self.native()
                self.assertEqual(self.states, [1, 2])
        self.provider.assert_not_called()
        self.verify_status = 0
        self.publisher = "Other Vendor"
        with self.assertRaisesRegex(msvc.DownloadError, "Unexpected signing publisher"):
            self.native()
        self.assertEqual(self.states, [1, 2, 1, 2])

    def test_parent_rejects_unconfirmed_or_forged_index_evidence(self):
        for changes in ({"signature_index": None}, {"signature_index": False},
                        {"signature_index": None, "signature_index_evidence": "single_signature", "secondary_signature_count": None},
                        {"signature_index": None, "signature_index_evidence": "single_signature", "secondary_signature_count": 1},
                        {"signature_index": None, "signature_index_evidence": "single_signature", "provider_signer_count": 2},
                        {"signature_index": None, "signature_index_evidence": "single_signature", "secondary_signature_count": False},
                        {"signature_requested_index": 1}, {"provider_signer_count": True}):
            with self.subTest(changes=changes), self.assertRaises(msvc.DownloadError):
                msvc._validate_evidence(dict(VALID, **changes))
        evidence = dict(VALID, signature_index=None, signature_index_evidence="single_signature")
        msvc._validate_evidence(evidence)
        evidence.pop("signature_index")
        with self.assertRaises(msvc.DownloadError):
            msvc._validate_evidence(evidence)

    def test_count_boundaries_do_not_relax_single_signature_evidence(self):
        # Counts are DWORD output metadata, never a loop or allocation size.
        for count in (None, 0, 1, 0xfffffffe):
            with self.subTest(count=count):
                msvc._validate_evidence(dict(VALID, secondary_signature_count=count))
        for count in (-1, 0xffffffff, 0x100000000, True, 0.0, "0"):
            with self.subTest(count=count), self.assertRaises(msvc.DownloadError):
                msvc._validate_evidence(dict(VALID, secondary_signature_count=count))
        single = dict(VALID, signature_index=None, signature_index_evidence="single_signature")
        for count in (None, 1, 0xfffffffe):
            with self.subTest(count=count), self.assertRaises(msvc.DownloadError):
                msvc._validate_evidence(dict(single, secondary_signature_count=count))
        for count in (None, 0, 2, -1, 0xffffffff, True, 1.0, "1"):
            with self.subTest(provider_count=count), self.assertRaises(msvc.DownloadError):
                msvc._validate_evidence(dict(single, provider_signer_count=count))

    def test_null_index_without_native_state_is_rejected(self):
        self.verified_index = None
        self.state_handle = 0
        with self.assertRaisesRegex(msvc.DownloadError, "Missing Authenticode provider state"):
            self.native()
        self.provider.assert_not_called()
        self.assertEqual(self.states, [1, 2])

    def test_invalid_primary_with_secondary_signatures_never_retries(self):
        self.secondary_count = 2
        self.verified_index = 0
        self.verify_status = 0x80096010
        with self.assertRaisesRegex(msvc.DownloadError, "trust check failed"):
            self.native()
        self.provider.assert_not_called()
        self.assertEqual(self.states, [1, 2])

    def test_partial_result_without_thumbprint_remains_invalid(self):
        # A copied report excerpt is not the complete worker protocol.
        evidence = dict(VALID, signature_index=None, signature_index_evidence="single_signature")
        evidence.pop("thumbprint")
        with self.assertRaisesRegex(msvc.DownloadError, "thumbprint"):
            msvc._validate_evidence(evidence)

    def test_native_state_cleanup_failure_prevents_verified_evidence(self):
        self.close_status = 1
        with self.assertRaisesRegex(msvc.DownloadError, "release"):
            self.native()
        self.assertEqual(self.states, [1, 2])

    @unittest.skipUnless(ctypes.sizeof(ctypes.c_void_p) == 8, "ABI x64 layout")
    def test_x64_windows_abi_layout(self):
        self.assertEqual(ctypes.sizeof(msvc._GUID), 16)
        self.assertEqual(ctypes.sizeof(msvc._WINTRUST_FILE_INFO), 32)
        self.assertEqual(ctypes.sizeof(msvc._WINTRUST_SIGNATURE_SETTINGS), 32)
        self.assertEqual(ctypes.sizeof(msvc._WINTRUST_DATA), 88)
        self.assertEqual(msvc._WINTRUST_DATA.pFile.offset, 40)
        self.assertEqual(msvc._WINTRUST_DATA.hWVTStateData.offset, 56)
        self.assertEqual(msvc._WINTRUST_DATA.pSignatureSettings.offset, 80)
        self.assertEqual(msvc._WINTRUST_SIGNATURE_SETTINGS.cSecondarySigs.offset, 12)
        self.assertEqual(msvc._WINTRUST_SIGNATURE_SETTINGS.dwVerifiedSigIndex.offset, 16)
        self.assertEqual(msvc._WINTRUST_SIGNATURE_SETTINGS.pCryptoPolicy.offset, 24)
        self.assertEqual(ctypes.sizeof(msvc._CRYPT_PROVIDER_DATA_PREFIX), 136)
        self.assertEqual(msvc._CRYPT_PROVIDER_DATA_PREFIX.csSigners.offset, 120)
        self.assertEqual(msvc._CRYPT_PROVIDER_DATA_PREFIX.pasSigners.offset, 128)
        self.assertEqual(ctypes.sizeof(msvc._CRYPT_PROVIDER_SGNR_PREFIX), 48)
        self.assertEqual(msvc._CRYPT_PROVIDER_SGNR_PREFIX.dwError.offset, 40)

    def test_native_system_dll_resolution_uses_system32_only(self):
        dlls = Mock(side_effect=[MagicMock(), MagicMock()])
        with patch.object(msvc, "_supported_windows_process", return_value=True), \
             patch.object(msvc.ctypes, "WinDLL", dlls, create=True):
            verify, *_ = msvc._signature_api()
        self.assertEqual([(call.args[0], call.kwargs["winmode"]) for call in dlls.call_args_list],
                         [("wintrust.dll", 0x800), ("crypt32.dll", 0x800)])
        self.assertIs(verify.restype, ctypes.c_int32)


class IntegrationTests(unittest.TestCase):
    def test_only_native_process_failure_with_central_evidence_offers(self):
        self.assertTrue(msvc.should_offer_download(CENTRAL_WARN, NATIVE_FAILURE))
        for native in ({"status": "passed", "gpu_offload": False}, {"status": "timeout"},
                       {"status": "failed", "failure_kind": "probe_launch"},
                       {"status": "failed", "failure_kind": "probe_protocol"},
                       {"status": "failed", "gpu_offload": False}):
            self.assertFalse(msvc.should_offer_download(CENTRAL_WARN, native))
        for other in (dict(CENTRAL_WARN, decision="block"), dict(CENTRAL_WARN, registry={"status": "query_error"}),
                      dict(CENTRAL_WARN, registry={"status": "inconclusive"}),
                      dict(CENTRAL_WARN, dlls={}), dict(CENTRAL_WARN, dlls={"MSVCP140.dll": "available"})):
            self.assertFalse(msvc.should_offer_download(other, NATIVE_FAILURE))

    def run_check(self, native, preflight=CENTRAL_WARN, offer=True, system="Windows"):
        args = ["--native-backend-check", "CPU"] + (["--offer-msvc-download"] if offer else [])
        with patch.object(Diagnostics.platform, "system", return_value=system), \
             patch.object(Diagnostics, "native_backend_check", return_value=native), \
             patch.object(Diagnostics, "windows_runtime_preflight", return_value=preflight) as pre, \
             patch.object(msvc, "download_verified_runtime", return_value={"status": "verified"}) as download, \
             redirect_stdout(io.StringIO()) as output:
            result = Diagnostics.main(args)
        return result, pre.call_count, download.call_count, output.getvalue()

    def test_functional_backend_no_prompt_even_when_central_absent(self):
        self.assertEqual(self.run_check({"status": "passed", "gpu_offload": False})[:3], (0, 0, 0))

    def test_verified_download_still_returns_failure(self):
        code, pre, count, output = self.run_check(NATIVE_FAILURE)
        self.assertEqual((code, pre, count), (1, 1, 1))
        self.assertIn("cause is unverified", output)
        self.assertIn('"verified"', output)

    def test_declined_or_failed_download_never_turns_native_failure_into_success(self):
        for status in ("cancelled", "failed"):
            with self.subTest(status=status), patch.object(Diagnostics.platform, "system", return_value="Windows"), \
                 patch.object(Diagnostics, "native_backend_check", return_value=NATIVE_FAILURE), \
                 patch.object(Diagnostics, "windows_runtime_preflight", return_value=CENTRAL_WARN), \
                 patch.object(msvc, "download_verified_runtime", return_value={"status": status}), \
                 redirect_stdout(io.StringIO()) as output:
                self.assertEqual(Diagnostics.main(["--native-backend-check", "CPU", "--offer-msvc-download"]), 1)
                self.assertIn(f'"status": "{status}"', output.getvalue())

    def test_inconclusive_and_non_windows_no_download(self):
        self.assertEqual(self.run_check({"status": "timeout"})[:3], (1, 1, 0))
        self.assertEqual(self.run_check(NATIVE_FAILURE, dict(CENTRAL_WARN, registry={"status": "query_error"}))[:3], (1, 1, 0))
        self.assertEqual(self.run_check(NATIVE_FAILURE, system="Linux")[:3], (1, 0, 0))
        self.assertEqual(self.run_check(NATIVE_FAILURE, offer=False)[:3], (1, 0, 0))

    def test_report_and_read_only_preflight_never_offer_download(self):
        with patch.object(msvc, "download_verified_runtime") as download, \
             patch.object(Diagnostics, "generate_report", return_value={"backend_status": "inconclusive"}), \
             patch.object(Diagnostics, "windows_runtime_preflight", return_value=CENTRAL_WARN), \
             redirect_stdout(io.StringIO()):
            Diagnostics.main([])
            Diagnostics.main(["--windows-runtime-preflight"])
        download.assert_not_called()

    def test_installer_order_and_packaging(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "install_windows.ps1").read_text()
        check = script.index("$nativeArgs = @($diagnostics, '--native-backend-check', $effectiveBackend)")
        self.assertLess(script.index("--windows-runtime-preflight"), script.index("pip install --upgrade pip"))
        self.assertLess(script.index("-m pip check"), check)
        self.assertLess(check, script.index("import Main"))
        self.assertIn("throw 'Native backend check failed", script[check:script.index("import Main")])
        self.assertNotIn("Start-Process", script[script.index("--windows-runtime-preflight"):])
        self.assertIn("$InstallMSVCRedist", script)
        self.assertIn("--install-msvc-runtime", script)
        self.assertIn("-SkipMSVCDownloadOffer", (root / "tests/windows_clean_install.ps1").read_text())
        import package_project
        self.assertIn("MSVC_Download.py", package_project._project_files())
        self.assertIn("Instalar_Dragonic_Windows.cmd", package_project._project_files())
        self.assertIn("Abrir_Dragonic_Windows.cmd", package_project._project_files())


if __name__ == "__main__":
    unittest.main()
