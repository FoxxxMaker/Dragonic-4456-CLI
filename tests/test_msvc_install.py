"""Tests for the opt-in production MSVC repair path; no real process runs."""
import hashlib
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import MSVC_Download as msvc


VALID = {"status": "Valid", "type": "Authenticode", "publisher": "Microsoft Corporation",
         "chain_valid": True, "thumbprint": "A" * 40,
         "trust_policy": "WinVerifyTrust/Authenticode", "signature_requested_index": 0,
         "signature_index": 0, "secondary_signature_count": 0,
         "provider_signer_count": 1, "signature_index_evidence": "reported"}
PAYLOAD = b"verified fixture, never an executable"


class InstallRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.directory = None

    def transfer(self, path):
        self.directory = path.parent
        path.write_bytes(PAYLOAD)
        return len(PAYLOAD)

    def run_install(self, *, consent="yes", exit_code=0):
        with patch.object(msvc.platform, "system", return_value="Windows"), \
             patch.object(msvc, "_supported_windows_process", return_value=True), \
             patch.object(msvc, "_bounded_transfer", side_effect=self.transfer), \
             patch.object(msvc, "_signature_evidence", return_value=VALID), \
             patch.object(msvc, "_run_elevated_runtime_installer", return_value=exit_code) as run, \
             redirect_stdout(io.StringIO()):
            result = msvc.install_verified_runtime(confirm=Mock(return_value=consent))
        return result, run

    def test_declining_install_does_not_download(self):
        with patch.object(msvc, "_bounded_transfer") as transfer, \
             patch.object(msvc.platform, "system", return_value="Windows"), \
             patch.object(msvc, "_supported_windows_process", return_value=True):
            result = msvc.install_verified_runtime(confirm=Mock(return_value="no"))
        self.assertEqual(result["status"], "cancelled")
        transfer.assert_not_called()

    def test_verified_installer_runs_only_after_signature_validation(self):
        result, run = self.run_install()
        self.assertEqual(result["status"], "installer_completed")
        self.assertFalse(result["installed"])
        self.assertTrue(result["validation_required"])
        candidate = run.call_args.args[0]
        self.assertEqual(candidate.name, "vc_redist.x64.exe")
        self.assertEqual(result["installer_exit_code"], 0)
        self.assertFalse(self.directory.exists())

    def test_successful_existing_runtime_code_is_accepted(self):
        result, run = self.run_install(exit_code=1638)
        self.assertEqual(result["status"], "installer_completed")
        self.assertFalse(result["installed"])
        self.assertTrue(result["validation_required"])
        self.assertEqual(result["installer_exit_code"], 1638)
        run.assert_called_once()

    def test_installer_is_revalidated_after_second_consent(self):
        confirmations = 0

        def confirm(_prompt):
            nonlocal confirmations
            confirmations += 1
            if confirmations == 2:
                tampered = bytearray(PAYLOAD)
                tampered[0] ^= 1
                (self.directory / "vc_redist.x64.exe").write_bytes(tampered)
            return "yes"

        with patch.object(msvc.platform, "system", return_value="Windows"), \
             patch.object(msvc, "_supported_windows_process", return_value=True), \
             patch.object(msvc, "_bounded_transfer", side_effect=self.transfer), \
             patch.object(msvc, "_signature_evidence", return_value=VALID), \
             patch.object(msvc, "_run_elevated_runtime_installer", return_value=0) as run, \
             redirect_stdout(io.StringIO()):
            result = msvc.install_verified_runtime(confirm=confirm)

        self.assertEqual(result["status"], "failed")
        self.assertIn("changed after confirmation", result["detail"])
        run.assert_not_called()
        self.assertEqual(confirmations, 2)

    def test_signer_change_during_revalidation_is_rejected(self):
        changed = dict(VALID, thumbprint="B" * 40)
        with patch.object(msvc.platform, "system", return_value="Windows"), \
             patch.object(msvc, "_supported_windows_process", return_value=True), \
             patch.object(msvc, "_bounded_transfer", side_effect=self.transfer), \
             patch.object(msvc, "_signature_evidence", side_effect=[VALID, changed]) as signature, \
             patch.object(msvc, "_run_elevated_runtime_installer", return_value=0) as run, \
             redirect_stdout(io.StringIO()):
            result = msvc.install_verified_runtime(confirm=Mock(return_value="yes"))

        self.assertEqual(result["status"], "failed")
        self.assertIn("signer changed after confirmation", result["detail"])
        self.assertEqual(signature.call_count, 2)
        run.assert_not_called()

    def test_restart_or_failure_never_claims_installed(self):
        for exit_code, status in ((3010, "restart_required"), (1603, "installer_failed"), (1223, "installation_not_authorized")):
            with self.subTest(exit_code=exit_code):
                result, _ = self.run_install(exit_code=exit_code)
                self.assertEqual(result["status"], status)
                self.assertFalse(result["installed"])

    def test_non_windows_does_not_prompt_or_download(self):
        with patch.object(msvc.platform, "system", return_value="Linux"), \
             patch.object(msvc, "_bounded_transfer") as transfer:
            confirm = Mock()
            result = msvc.install_verified_runtime(confirm=confirm)
        self.assertEqual(result["status"], "not_applicable")
        confirm.assert_not_called()
        transfer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
