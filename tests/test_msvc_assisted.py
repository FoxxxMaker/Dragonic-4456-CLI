"""B1 simulated installation tests; no network, native installer, UAC or registry."""
import hashlib
import io
import os
import stat
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import MSVC_Assisted as assisted
import MSVC_Download as download
import package_project


PAYLOAD = b"dummy bytes; not an executable"
VALID = {"status": "Valid", "type": "Authenticode", "publisher": "Microsoft Corporation",
         "chain_valid": True, "thumbprint": "A" * 40, "trust_policy": "WinVerifyTrust/Authenticode",
         "signature_requested_index": 0, "signature_index": None, "secondary_signature_count": 0,
         "provider_signer_count": 1, "signature_index_evidence": "single_signature"}
WARN = {"status": "inconclusive", "decision": "warn", "reason": "central_runtime_unverified",
        "registry": {"status": "absent"}, "dlls": {"MSVCP140.dll": "not loadable"}}
NATIVE_FAIL = {"status": "failed", "failure_kind": "native_process", "gpu_offload": None}
PRESENT = {"status": "present", "decision": "continue", "reason": "central_runtime_detected",
           "registry": {"status": "present"}, "dlls": dict.fromkeys(
               ("MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "VCOMP140.dll"), "available")}
NATIVE_OK = {"status": "passed", "gpu_offload": False}


class ConsentTests(unittest.TestCase):
    def test_bilingual_affirmative_and_negative_exact_tokens(self):
        for text in ("s", " S ", "sim", "SIM", " y ", " Yes\t", "YES"):
            self.assertTrue(download.request_consent(Mock(return_value=text), "prompt"), text)
        for text in ("n", "NÃO", " nao ", " NO ", "", " \t", "yes please", "s/n", "1", None, True, 1):
            self.assertFalse(download.request_consent(Mock(return_value=text), "prompt"), repr(text))
        for error in (EOFError(), KeyboardInterrupt(), OSError("console")):
            self.assertFalse(download.request_consent(Mock(side_effect=error), "prompt"))


class AssistedTests(unittest.TestCase):
    def setUp(self):
        self.directory = None
        self.candidate = None
        self.transfer = Mock(side_effect=self.transfer_fixture)
        self.signature = Mock(side_effect=self.signature_fixture)
        self.exit = Mock(return_value=0)
        self.runtime = Mock(return_value=PRESENT)
        self.backend = Mock(return_value=NATIVE_OK)
        self.services = assisted.SimulationServices(self.transfer, self.signature, self.exit, self.runtime, self.backend)

    def transfer_fixture(self, path):
        self.directory = path.parent
        with path.open("xb") as file:
            file.write(PAYLOAD)
        return len(PAYLOAD)

    def signature_fixture(self, path):
        self.candidate = path
        self.assertEqual(path.read_bytes(), PAYLOAD)
        return dict(VALID)

    def run_flow(self, answers=("sim", "yes"), preflight=WARN, native=NATIVE_FAIL, services=None, confirm=None):
        if confirm is None:
            confirm = Mock(side_effect=answers)
        with redirect_stdout(io.StringIO()) as stdout:
            result = assisted.simulate_assisted_install(preflight, native, services=self.services if services is None else services,
                                                       confirm=confirm)
        self.assertFalse(result["installed"])
        self.assertFalse(result["executed"])
        self.assertFalse(result["restarted"])
        self.assertFalse(result["real_execution_enabled"])
        self.assertEqual(result["mode"], "simulation")
        if self.directory is not None:
            self.assertFalse(self.directory.exists(), f"only owned temp directory must be cleaned: {result['detail']}")
        return result, confirm, stdout.getvalue()

    def test_no_services_hard_block_before_prompt_or_io(self):
        confirm = Mock()
        with patch.object(assisted.tempfile, "mkdtemp") as tmp, \
             patch.object(download, "_bounded_transfer") as real_download, \
             patch.object(download, "_signature_evidence") as real_signature, \
             patch("subprocess.Popen") as process:
            result = assisted.simulate_assisted_install(WARN, NATIVE_FAIL, confirm=confirm)
        self.assertEqual(result["status"], "execution_blocked")
        self.assertFalse(result["installed"])
        self.assertFalse(result["real_execution_enabled"])
        for mock in (confirm, tmp, real_download, real_signature, process):
            mock.assert_not_called()

    def test_existing_functioning_backend_no_intervention(self):
        result, prompt, _ = self.run_flow(native=NATIVE_OK)
        self.assertEqual(result["status"], "not_needed")
        prompt.assert_not_called(); self.transfer.assert_not_called(); self.exit.assert_not_called()

    def test_inconclusive_or_linux_diagnostic_no_intervention(self):
        for preflight in ({"decision": "skip", "status": "not_applicable"}, PRESENT,
                          dict(WARN, registry={"status": "query_error"}), {"decision": "block", "reason": "unsupported_python_architecture"}):
            with self.subTest(preflight=preflight):
                result, prompt, _ = self.run_flow(preflight=preflight)
                self.assertEqual(result["status"], "not_offered")
                prompt.assert_not_called()
        self.transfer.assert_not_called(); self.exit.assert_not_called()

    def test_download_declined_empty_invalid_no_io_or_install_prompt(self):
        for no in ("n", " NÃO ", "nao", " no ", "", "garbage", "yes please"):
            with self.subTest(no=no):
                result, prompt, _ = self.run_flow(answers=(no, "yes"))
                self.assertEqual(result["status"], "download_declined")
                prompt.assert_called_once()
        self.transfer.assert_not_called(); self.signature.assert_not_called(); self.exit.assert_not_called()

    def test_installation_decline_is_independent_and_cleans_mock_artifact(self):
        for no in ("N", "não", "", "?", "yes please"):
            with self.subTest(no=no):
                result, prompt, _ = self.run_flow(answers=("yes", no))
                self.assertEqual(result["status"], "installation_declined")
                self.assertEqual(prompt.call_count, 2)
        self.exit.assert_not_called(); self.runtime.assert_not_called(); self.backend.assert_not_called()
        self.assertEqual(self.signature.call_count, 5)  # only first validation for each

    def test_second_prompt_eof_or_interrupt_declines_and_cleans(self):
        for error in (EOFError(), KeyboardInterrupt()):
            with self.subTest(error=error):
                prompt = Mock(side_effect=("sim", error))
                result, _, _ = self.run_flow(confirm=prompt)
                self.assertEqual(result["status"], "installation_declined")
                self.assertEqual(prompt.call_count, 2)
        self.exit.assert_not_called()

    def test_success_requires_two_consents_two_validations_and_readonly_postchecks(self):
        events = []
        self.transfer.side_effect = lambda p: (events.append("transfer"), self.transfer_fixture(p))[1]
        self.signature.side_effect = lambda p: (events.append("verify"), self.signature_fixture(p))[1]
        def confirm(prompt):
            if "download" in prompt:
                events.append("consent_download")
                return " SiM "
            self.assertTrue(self.candidate.is_file())
            events.append("consent_install")
            return " Y "
        def simulate(plan):
            events.append("exit")
            self.assertTrue(self.candidate.is_file())
            self.assertEqual(plan.sha256, hashlib.sha256(PAYLOAD).hexdigest())
            self.assertEqual(plan.size, len(PAYLOAD))
            self.assertEqual(plan.publisher, "Microsoft Corporation")
            self.assertEqual(plan.arguments, ("/install", "/passive", "/norestart"))
            self.assertTrue(plan.requires_administrator_consent)
            self.assertTrue(plan.simulation_only)
            self.assertFalse(plan.restart_allowed)
            self.assertFalse(hasattr(plan, "path")); self.assertFalse(hasattr(plan, "file"))
            with self.assertRaises(FrozenInstanceError):
                plan.restart_allowed = True
            return 0
        self.exit.side_effect = simulate
        self.runtime.side_effect = lambda: (events.append("runtime"), PRESENT)[1]
        self.backend.side_effect = lambda: (events.append("backend"), NATIVE_OK)[1]
        result, _, stdout = self.run_flow(confirm=confirm)
        self.assertEqual(result["status"], "simulated_ready")
        self.assertTrue(result["simulated_ready"])
        self.assertEqual(events, ["consent_download", "transfer", "verify", "consent_install", "verify", "exit", "runtime", "backend"])
        self.assertIn("SIMULATION ONLY", stdout)
        self.assertIn(download.OFFICIAL_URL, stdout)
        self.assertIn("UAC", stdout)

    def test_invalid_download_size_or_failure_never_verifies_or_prompts_install(self):
        for size in (0, True, -1, download.MAX_BYTES + 1, len(PAYLOAD) + 1):
            def wrong(path):
                self.transfer_fixture(path)
                return size
            with self.subTest(size=size):
                self.transfer.side_effect = wrong
                result, prompt, _ = self.run_flow()
                self.assertEqual(result["status"], "simulation_failed")
                prompt.assert_called_once()
        self.transfer.side_effect = TimeoutError("fixture transfer timeout")
        result, prompt, _ = self.run_flow()
        self.assertEqual(result["status"], "simulation_failed")
        prompt.assert_called_once()
        self.signature.assert_not_called(); self.exit.assert_not_called()

    def test_initial_invalid_signature_or_unexpected_publisher_no_install(self):
        for changed in ({"status": "NotTrusted"}, {"publisher": "Other Vendor"}, {"chain_valid": False},
                        {"type": "Catalog"}, {"secondary_signature_count": 1}, {"provider_signer_count": 2}):
            with self.subTest(changed=changed):
                self.signature.side_effect = lambda path: dict(VALID, **changed)
                result, prompt, _ = self.run_flow()
                self.assertEqual(result["status"], "simulation_failed")
                prompt.assert_called_once()
        self.exit.assert_not_called()

    def test_modified_during_first_verification_never_prompts_installation(self):
        def mutate(path):
            path.write_bytes(b"X" * len(PAYLOAD))
            return dict(VALID)
        self.signature.side_effect = mutate
        result, prompt, _ = self.run_flow()
        self.assertEqual(result["status"], "simulation_failed")
        prompt.assert_called_once()
        self.exit.assert_not_called()

    def test_modified_after_initial_verification_or_during_confirmation_rejected(self):
        def confirm(prompt):
            if "instalação" in prompt:
                try:
                    self.candidate.write_bytes(b"X" * len(PAYLOAD))
                except OSError as error:
                    raise download.DownloadError("Mock mutation was blocked by OS") from error
            return "yes"
        result, _, _ = self.run_flow(confirm=confirm)
        self.assertEqual(result["status"], "simulation_failed")
        self.exit.assert_not_called()
        self.assertEqual(self.signature.call_count, 1)

    def test_replaced_file_identical_bytes_detected(self):
        def confirm(prompt):
            if "instalação" in prompt:
                other = self.candidate.with_name("other.tmp")
                other.write_bytes(PAYLOAD)
                try:
                    os.replace(other, self.candidate)
                except OSError as error:
                    raise download.DownloadError("Mock replacement was blocked by OS") from error
            return "yes"
        result, _, _ = self.run_flow(confirm=confirm)
        self.assertEqual(result["status"], "simulation_failed")
        self.exit.assert_not_called()

    def test_changed_during_second_verification_rejected(self):
        def verify_again(path):
            path.write_bytes(b"X" * len(PAYLOAD))
            return dict(VALID)
        calls = 0
        def verify(path):
            nonlocal calls
            self.candidate = path
            calls += 1
            return dict(VALID) if calls == 1 else verify_again(path)
        self.signature.side_effect = verify
        result, _, _ = self.run_flow()
        self.assertEqual(result["status"], "simulation_failed")
        self.exit.assert_not_called()
        self.assertEqual(calls, 2)

    def test_second_signature_invalid_editor_or_changed_signer_rejected(self):
        for changed in ({"status": "HashMismatch"}, {"publisher": "Other Vendor"}, {"chain_valid": False},
                        {"thumbprint": "B" * 40}):
            with self.subTest(changed=changed):
                self.signature.side_effect = [dict(VALID), dict(VALID, **changed)]
                result, prompt, _ = self.run_flow()
                self.assertEqual(result["status"], "simulation_failed")
                self.assertEqual(prompt.call_count, 2)
        self.exit.assert_not_called()

    def test_missing_temporary_file_after_consent_rejected(self):
        def confirm(prompt):
            if "instalação" in prompt:
                try:
                    self.candidate.unlink()
                except OSError as error:
                    raise download.DownloadError("Mock deletion was blocked by OS") from error
            return "yes"
        result, _, _ = self.run_flow(confirm=confirm)
        self.assertEqual(result["status"], "simulation_failed")
        self.exit.assert_not_called()

    def test_missing_download_fixture_is_rejected_before_first_signature(self):
        self.transfer.side_effect = lambda path: len(PAYLOAD)
        result, prompt, _ = self.run_flow()
        self.assertEqual(result["status"], "simulation_failed")
        prompt.assert_called_once()
        self.signature.assert_not_called(); self.exit.assert_not_called()

    def test_inaccessible_temporary_file_rejected(self):
        real_open = os.open
        def guarded_open(path, *args, **kwargs):
            if str(path).endswith("vc_redist.x64.exe"):
                raise PermissionError("cannot read fixture")
            return real_open(path, *args, **kwargs)
        with patch.object(assisted.os, "open", side_effect=guarded_open):
            result, _, _ = self.run_flow()
        self.assertEqual(result["status"], "simulation_failed")
        self.exit.assert_not_called()

    def test_linked_file_rejected_and_personal_target_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "Config.json"
            original.write_bytes(PAYLOAD)
            def link_fixture(path):
                self.directory = path.parent
                try:
                    os.link(original, path)
                except (OSError, NotImplementedError):
                    self.skipTest("Hardlinks unavailable on this filesystem")
                return len(PAYLOAD)
            self.transfer.side_effect = link_fixture
            result, _, _ = self.run_flow()
            self.assertEqual(result["status"], "simulation_failed")
            self.assertEqual(original.read_bytes(), PAYLOAD)
        self.signature.assert_not_called(); self.exit.assert_not_called()

    def test_symbolic_link_fixture_rejected_without_touching_target(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "personal.gguf"
            original.write_bytes(PAYLOAD)
            def link_fixture(path):
                self.directory = path.parent
                try:
                    path.symlink_to(original)
                except (OSError, NotImplementedError):
                    self.skipTest("Symbolic links unavailable or prohibited on this filesystem")
                return len(PAYLOAD)
            self.transfer.side_effect = link_fixture
            result, _, _ = self.run_flow()
            self.assertEqual(result["status"], "simulation_failed")
            self.assertEqual(original.read_bytes(), PAYLOAD)
        self.signature.assert_not_called(); self.exit.assert_not_called()

    def test_exit_codes_restart_busy_fatal_and_cancellation_never_claim_ready(self):
        for code, expected in ((3010, "simulated_restart_required"), (1641, "simulated_unexpected_restart"),
                               (1603, "simulated_fatal_error"), (1618, "simulated_installer_busy"),
                               (1223, "simulated_uac_cancelled"), (1602, "simulated_install_cancelled"),
                               (740, "simulated_elevation_required"), (5, "simulated_access_denied"),
                               (0x80070000, "simulated_unknown_exit"), (42, "simulated_unknown_exit")):
            with self.subTest(code=code):
                self.exit.return_value = code
                result, _, _ = self.run_flow()
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["simulated_exit_code"], code)
                self.assertFalse(result["simulated_ready"])
                self.assertEqual(result["simulated_restart_required"], code == 3010)
                self.assertEqual(result["simulated_restart_reported"], code == 1641)
        self.runtime.assert_not_called(); self.backend.assert_not_called()

    def test_hresult_wrapped_exit_codes_and_invalid_types(self):
        for raw, expected in ((0x80070643, 1603), (-2147023293, 1603), (0x80070652, 1618),
                              (0x80070666, 1638), (0x80070bc2, 3010)):
            with self.subTest(raw=raw):
                self.assertEqual(assisted._normalize_exit(raw), expected)
        self.assertEqual(assisted._normalize_exit(0x80070000), 0x80070000)
        for code in (None, True, "0", -0x80000001, 0x100000000):
            with self.subTest(code=code):
                self.exit.return_value = code
                result, _, _ = self.run_flow()
                self.assertEqual(result["status"], "simulation_failed")
        self.runtime.assert_not_called(); self.backend.assert_not_called()

    def test_simulated_uac_error_exception_not_retried(self):
        for code, expected in ((1223, "simulated_uac_cancelled"), (740, "simulated_elevation_required"), (5, "simulated_access_denied")):
            with self.subTest(code=code):
                error = OSError("mock UAC")
                error.winerror = code
                self.exit.side_effect = error
                self.exit.reset_mock()
                result, _, _ = self.run_flow()
                self.assertEqual(result["status"], expected)
                self.exit.assert_called_once()
        self.runtime.assert_not_called(); self.backend.assert_not_called()

    def test_1638_existing_runtime_validates_but_never_installs(self):
        self.exit.return_value = 1638
        result, _, _ = self.run_flow()
        self.assertEqual(result["status"], "simulated_existing_runtime_validated")
        self.assertTrue(result["simulated_ready"])
        self.runtime.assert_called_once(); self.backend.assert_called_once(); self.exit.assert_called_once()
        self.runtime.return_value = WARN
        result, _, _ = self.run_flow()
        self.assertEqual(result["status"], "simulated_runtime_unverified")
        self.assertFalse(result["simulated_ready"])
        self.runtime.return_value = PRESENT
        self.backend.return_value = NATIVE_FAIL
        result, _, _ = self.run_flow()
        self.assertEqual(result["status"], "simulated_backend_failed")
        self.assertFalse(result["simulated_ready"])

    def test_post_runtime_or_backend_failure_not_ready_even_on_exit_zero(self):
        for runtime, backend, expected in ((WARN, NATIVE_OK, "simulated_runtime_unverified"),
                                           (PRESENT, NATIVE_FAIL, "simulated_backend_failed"),
                                           (PRESENT, {"status": "passed"}, "simulated_backend_failed"),
                                           (dict(PRESENT, dlls={}), NATIVE_OK, "simulated_runtime_unverified")):
            with self.subTest(runtime=runtime, backend=backend):
                self.runtime.return_value = runtime
                self.backend.return_value = backend
                result, _, _ = self.run_flow()
                self.assertEqual(result["status"], expected)
                self.assertFalse(result["simulated_ready"])

    def test_post_diagnostic_exception_is_failure_and_cleans(self):
        self.runtime.side_effect = OSError("mock diagnosis inaccessible")
        result, _, _ = self.run_flow()
        self.assertEqual(result["status"], "simulation_failed")
        self.assertFalse(result["simulated_ready"])

    def test_cleanup_failure_not_success(self):
        with tempfile.TemporaryDirectory() as parent:
            with patch.object(assisted.tempfile, "tempdir", parent), \
                 patch.object(assisted.shutil, "rmtree", side_effect=PermissionError("mock cleanup")), redirect_stdout(io.StringIO()):
                result = assisted.simulate_assisted_install(WARN, NATIVE_FAIL, services=self.services, confirm=Mock(return_value="yes"))
            self.assertTrue(self.directory.exists())  # real cleanup is restored by the outer context
            self.assertEqual(result["status"], "simulation_failed")
            self.assertFalse(result["simulated_ready"])
            self.assertFalse(result["installed"])

    def test_replaced_temp_directory_is_not_deleted(self):
        with tempfile.TemporaryDirectory() as parent:
            parent = Path(parent)
            parked = parent / "original-fixture-directory"
            def confirm(prompt):
                if "instalação" in prompt:
                    try:
                        self.directory.rename(parked)
                    except OSError as error:
                        raise download.DownloadError("Mock directory replacement was blocked by OS") from error
                    self.directory.mkdir()
                    (self.directory / "personal.txt").write_text("preserve")
                return "yes"
            with patch.object(assisted.tempfile, "tempdir", str(parent)), redirect_stdout(io.StringIO()):
                result = assisted.simulate_assisted_install(WARN, NATIVE_FAIL, services=self.services, confirm=confirm)
            # Windows may deny the rename while our read handle is open; either
            # that fails closed or the changed identity triggers cleanup refusal.
            self.assertEqual(result["status"], "simulation_failed")
            if parked.exists():
                self.assertEqual((self.directory / "personal.txt").read_text(), "preserve")
            self.exit.assert_not_called()

    def test_successful_simulation_never_invokes_real_network_or_process(self):
        with patch.object(download, "_bounded_transfer") as network, \
             patch.object(download, "_signature_evidence") as native, \
             patch("subprocess.Popen") as process, patch("subprocess.run") as run:
            result, _, _ = self.run_flow()
        self.assertEqual(result["status"], "simulated_ready")
        for action in (network, native, process, run):
            action.assert_not_called()

    def test_personal_model_config_history_not_modified(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Models").mkdir(); (root / "backups_chats").mkdir()
            personal = {root / "Config.json": b"personal config", root / "Models" / "personal.gguf": b"model bytes",
                        root / "backups_chats" / "history.json": b"private history"}
            for path, blob in personal.items():
                path.write_bytes(blob)
            # Use an artificial temp parent containing personal data; only the
            # newly allocated child is removed even on a failed simulation.
            with patch.object(assisted.tempfile, "tempdir", str(root)):
                self.exit.return_value = 1603
                result, _, _ = self.run_flow()
                self.assertEqual(result["status"], "simulated_fatal_error", result["detail"])
                self.assertEqual(result["simulated_exit_code"], 1603)
                self.signature.assert_has_calls([call(self.candidate)] * 2)
                self.exit.assert_called_once()
                self.assertEqual({path: path.read_bytes() for path in personal}, personal)
                self.assertEqual(set(root.iterdir()), {root / "Config.json", root / "Models", root / "backups_chats"})

    def _windows_stat_fixtures(self, *, change=None):
        # Python 3.12/3.13 Windows exposes creation time via lstat().st_ctime_ns
        # and may expose change time via fstat().st_ctime_ns. Model both APIs
        # with the same real file ID/size/mtime but different timestamps.
        real_lstat, real_fstat = Path.lstat, os.fstat

        def snapshot(info, **overrides):
            attributes = {key: getattr(info, key) for key in dir(info) if key.startswith("st_")}
            return SimpleNamespace(**dict(attributes, **overrides))

        def by_path(path):
            info = real_lstat(path)
            if path.name in ("runtime.part", "vc_redist.x64.exe"):
                return snapshot(info, st_ctime_ns=100, st_birthtime_ns=100)
            return info

        def by_fd(fd):
            info = real_fstat(fd)
            if stat.S_ISREG(info.st_mode):
                changes = {"st_ctime_ns": 200, "st_birthtime_ns": 100}
                if change is not None:
                    changes.update(change(info))
                return snapshot(info, **changes)
            return info

        return (patch.object(assisted, "_WINDOWS", True),
                patch.object(Path, "lstat", by_path),
                patch.object(assisted.os, "fstat", by_fd))

    def test_windows_distinct_creation_and_change_time_preserves_fatal_exit(self):
        platform, path_stat, fd_stat = self._windows_stat_fixtures()
        with platform, path_stat, fd_stat:
            self.test_personal_model_config_history_not_modified()
        self.assertEqual(self.signature.call_count, 2)
        self.runtime.assert_not_called(); self.backend.assert_not_called()

    def test_windows_handle_change_time_drift_after_consent_blocks_dispatch(self):
        changed = False

        def confirm(prompt):
            nonlocal changed
            if "instalação" in prompt:
                changed = True
            return "yes"

        platform, path_stat, fd_stat = self._windows_stat_fixtures(
            change=lambda info: {"st_ctime_ns": 300} if changed else {})
        with platform, path_stat, fd_stat:
            result, _, _ = self.run_flow(confirm=confirm)
        self.assertEqual(result["status"], "simulation_failed", result["detail"])
        self.assertIn("Retained file handle identity changed (fstat)", result["detail"])
        self.assertEqual(self.signature.call_count, 1)
        self.exit.assert_not_called()

    def test_windows_mismatched_common_identity_blocks_dispatch(self):
        for field, value in (("st_ino", 0), ("st_ino", -1), ("st_dev", -1),
                             ("st_size", 0), ("st_mtime_ns", 0),
                             ("st_birthtime_ns", 101), ("st_birthtime_ns", None)):
            with self.subTest(field=field, value=value):
                platform, path_stat, fd_stat = self._windows_stat_fixtures(
                    change=lambda info: {field: value})
                with platform, path_stat, fd_stat:
                    result, _, _ = self.run_flow()
                self.assertEqual(result["status"], "simulation_failed", result["detail"])
        self.signature.assert_not_called(); self.exit.assert_not_called()

    def test_no_real_execution_entrypoint_and_package_inclusion(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "MSVC_Assisted.py").read_text(encoding="utf-8")
        self.assertNotIn("subprocess.Popen", source)
        self.assertNotIn("subprocess.run", source)
        self.assertNotIn("ShellExecute", source)
        self.assertNotIn("os.system(", source)
        self.assertNotIn("MSVC_Assisted", (root / "Diagnostics.py").read_text(encoding="utf-8"))
        self.assertNotIn("MSVC_Assisted", (root / "install_windows.ps1").read_text(encoding="utf-8"))
        self.assertIn("MSVC_Assisted.py", package_project._project_files())


if __name__ == "__main__":
    unittest.main()
