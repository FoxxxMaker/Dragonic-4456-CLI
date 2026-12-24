"""Read-only MSVC detection tests. All Windows registry/DLL access is mocked."""
import io
import types
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import Diagnostics
import MSVC_Download


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = MagicMock()
        self.registry.HKEY_LOCAL_MACHINE = object()
        self.registry.KEY_QUERY_VALUE = 1
        self.registry.KEY_WOW64_64KEY = 0x100
        self.registry.REG_DWORD = 4
        self.registry.REG_SZ = 1
        self.values = {
            "Installed": (1, 4), "Version": ("v14.44.35211.0", 1),
            "Major": (14, 4), "Minor": (44, 4), "Bld": (35211, 4), "Rbld": (0, 4),
        }
        self.key = self.registry.OpenKey.return_value.__enter__.return_value

        def query(key, name):
            if name not in self.values:
                raise FileNotFoundError(name)
            return self.values[name]

        self.registry.QueryValueEx.side_effect = query
        for p in (patch.dict(sys.modules, {"winreg": self.registry}),
                  patch.object(Diagnostics.platform, "system", return_value="Windows")):
            p.start()
            self.addCleanup(p.stop)

    def test_registered_v14_is_present_not_proven_compatible(self):
        result = Diagnostics.windows_msvc_registry()
        self.assertEqual(result["status"], "present")
        self.assertEqual(result["version"], "14.44.35211.0")
        self.assertIsNone(result["minimum_version"])
        self.registry.OpenKey.assert_called_once_with(
            self.registry.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64", 0, 0x101)
        self.registry.OpenKey.return_value.__exit__.assert_called_once()
        self.registry.SetValueEx.assert_not_called()

    def test_missing_x64(self):
        self.registry.OpenKey.side_effect = FileNotFoundError()
        report = Diagnostics.windows_msvc_registry()
        self.assertEqual(report["status"], "absent")
        self.assertFalse(report["installed"])

    def test_x86_present_is_not_x64(self):
        # x86 would succeed if queried, but the detector must never use it.
        def open_key(root, path, *args):
            if path.endswith("x86"):
                return MagicMock()
            raise FileNotFoundError(path)

        self.registry.OpenKey.side_effect = open_key
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "absent")
        self.assertEqual(self.registry.OpenKey.call_count, 1)
        self.assertTrue(self.registry.OpenKey.call_args.args[1].endswith("x64"))

    def test_installed_zero(self):
        self.values["Installed"] = (0, 4)
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "absent")

    def test_legacy_v14_is_potentially_incompatible(self):
        self.values.update(Version=("v14.0.24212.0", 1), Minor=(0, 4), Bld=(24212, 4))
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "potentially_incompatible")

    def test_older_family_is_incompatible(self):
        self.values.update(Version=("12.0.0.0", 1), Major=(12, 4), Minor=(0, 4), Bld=(0, 4))
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "incompatible")

    def test_registry_access_denied(self):
        self.registry.OpenKey.side_effect = PermissionError("access denied")
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "query_error")

    def test_registry_value_access_denied(self):
        self.registry.QueryValueEx.side_effect = PermissionError("value access denied")
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "query_error")

    def test_missing_installed_flag(self):
        del self.values["Installed"]
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "inconclusive")

    def test_missing_version_string_uses_components(self):
        del self.values["Version"]
        self.assertEqual(Diagnostics.windows_msvc_registry()["version"], "14.44.35211.0")

    def test_version_string_without_components(self):
        for name in ("Major", "Minor", "Bld", "Rbld"):
            del self.values[name]
        self.assertEqual(Diagnostics.windows_msvc_registry()["version"], "14.44.35211.0")

    def test_malformed_or_conflicting_version_is_inconclusive(self):
        for value in ("v14.44", "other", "14.43.35211.0", "14.44.9999999999.0"):
            with self.subTest(value=value):
                self.values["Version"] = (value, 1)
                self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "inconclusive")

    def test_partial_component_contradiction(self):
        del self.values["Rbld"]
        self.values["Minor"] = (43, 4)
        self.assertEqual(Diagnostics.windows_msvc_registry()["status"], "inconclusive")


class PreflightTests(unittest.TestCase):
    def test_no_registry_on_linux(self):
        with patch.object(Diagnostics.platform, "system", return_value="Linux"), \
             patch.dict(sys.modules, {"winreg": None}):
            self.assertEqual(Diagnostics.windows_runtime_preflight()["decision"], "skip")

    def test_decision_matrix(self):
        available = {item: "available" for item in
                     ("MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "VCOMP140.dll")}
        missing = dict(available, **{"VCOMP140.dll": "not loadable"})
        for status, dlls, expected in (
            ("present", available, "continue"),
            ("present", missing, "warn"),
            ("absent", missing, "warn"),
            ("absent", {}, "warn"),
            ("absent", available, "warn"),
            ("incompatible", available, "warn"),
            ("incompatible", missing, "warn"),
            ("potentially_incompatible", available, "warn"),
            ("inconclusive", available, "warn"),
            ("query_error", missing, "warn"),
        ):
            with self.subTest(status=status, dlls=dlls), \
                 patch.object(Diagnostics, "windows_msvc_registry", return_value={"status": status}), \
                 patch.object(Diagnostics, "windows_native_runtime", return_value=dlls), \
                 patch.object(Diagnostics.platform, "machine", return_value="AMD64"), \
                 patch.object(Diagnostics.struct, "calcsize", return_value=8):
                result = Diagnostics.windows_runtime_preflight()
                self.assertEqual(result["decision"], expected)
                self.assertNotEqual(result["status"], "compatible")
                self.assertEqual(result["compatibility"], "unverified")
                self.assertEqual(result["registry"]["status"], status)
                self.assertEqual(result["status"], "present" if expected == "continue" else "inconclusive")

    def test_explicit_unsupported_architecture_still_blocks(self):
        for machine, size in (("x86", 4), ("AMD64", 4), ("ARM64", 8)):
            with self.subTest(machine=machine, size=size), \
                 patch.object(Diagnostics, "windows_msvc_registry", return_value={"status": "present"}), \
                 patch.object(Diagnostics, "windows_native_runtime", return_value={}), \
                 patch.object(Diagnostics.platform, "machine", return_value=machine), \
                 patch.object(Diagnostics.struct, "calcsize", return_value=size), \
                 redirect_stdout(io.StringIO()) as stdout:
                result = Diagnostics.windows_runtime_preflight()
                self.assertEqual(result["decision"], "block")
                self.assertEqual(result["compatibility"], "incompatible")
                self.assertEqual(result["reason"], "unsupported_python_architecture")
                self.assertEqual(Diagnostics.main(["--windows-runtime-preflight"]), 2)
                self.assertIn("Unsupported Python architecture", stdout.getvalue())

    def test_unknown_architecture_is_inconclusive(self):
        with patch.object(Diagnostics, "windows_msvc_registry", return_value={"status": "present"}), \
             patch.object(Diagnostics, "windows_native_runtime", return_value={}), \
             patch.object(Diagnostics.platform, "machine", return_value="unknown"), \
             patch.object(Diagnostics.struct, "calcsize", return_value=8):
            result = Diagnostics.windows_runtime_preflight()
        self.assertEqual(result["decision"], "warn")
        self.assertEqual(result["compatibility"], "unverified")

    def test_absent_central_registration_does_not_prevent_app_local_success(self):
        with patch.object(Diagnostics, "windows_msvc_registry", return_value={"status": "absent", "installed": False}), \
             patch.object(Diagnostics, "windows_native_runtime", return_value={}), \
             patch.object(Diagnostics.platform, "machine", return_value="AMD64"), \
             patch.object(Diagnostics.struct, "calcsize", return_value=8), \
             patch.object(Diagnostics.subprocess, "run", return_value=Mock(
                 returncode=0, stdout="DRAGONIC_NATIVE_OK:0\n", stderr="")) as native:
            preflight = Diagnostics.windows_runtime_preflight()
            self.assertEqual(preflight["decision"], "warn")
            self.assertEqual(preflight["compatibility"], "unverified")
            native.assert_not_called()
            self.assertEqual(Diagnostics.native_backend_check()["status"], "passed")

    def test_preflight_cli_exit_and_official_link(self):
        for decision, expected in (("block", 2), ("warn", 0), ("continue", 0), ("skip", 0)):
            with self.subTest(decision=decision), \
                 patch.object(Diagnostics, "windows_runtime_preflight", return_value={"decision": decision}), \
                 redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(Diagnostics.main(["--windows-runtime-preflight"]), expected)
                if decision in ("block", "warn"):
                    self.assertIn(Diagnostics.MSVC_OFFICIAL_URL, stdout.getvalue())

    def test_installer_checks_before_pip_and_after_wheel(self):
        source = (Path(__file__).resolve().parents[1] / "install_windows.ps1").read_text()
        early = source.index("--windows-runtime-preflight")
        self.assertLess(early, source.index("pip install --upgrade pip"))
        self.assertLess(source.index("Installing remaining pinned dependencies"), source.index("--native-backend-check"))
        self.assertIn("$LASTEXITCODE -ne 0", source[early:source.index("Updating pip")])
        self.assertNotIn("Invoke-WebRequest", source)


class BackendTests(unittest.TestCase):
    def test_child_init_exception_does_not_emit_success(self):
        fake = types.SimpleNamespace(
            Llama=Mock(), llama_backend_init=Mock(side_effect=RuntimeError("init failed")),
            llama_backend_free=Mock(), llama_supports_gpu_offload=Mock(return_value=False))
        with patch.dict(sys.modules, {"llama_cpp": fake}), redirect_stdout(io.StringIO()) as stdout:
            with self.assertRaises(RuntimeError):
                exec(Diagnostics._NATIVE_PROBE, {})
        self.assertNotIn("DRAGONIC_NATIVE_OK:", stdout.getvalue())

    def test_child_frees_backend_after_gpu_check_error(self):
        fake = types.SimpleNamespace(
            Llama=Mock(), llama_backend_init=Mock(), llama_backend_free=Mock(),
            llama_supports_gpu_offload=Mock(side_effect=RuntimeError("gpu check failed")))
        with patch.dict(sys.modules, {"llama_cpp": fake}), redirect_stdout(io.StringIO()) as stdout:
            with self.assertRaises(RuntimeError):
                exec(Diagnostics._NATIVE_PROBE, {})
        fake.llama_backend_init.assert_called_once()
        fake.llama_backend_free.assert_called_once()
        self.assertNotIn("DRAGONIC_NATIVE_OK:", stdout.getvalue())

    def test_native_init_and_free_success(self):
        with patch.object(Diagnostics.subprocess, "run", return_value=Mock(
                returncode=0, stdout="DRAGONIC_NATIVE_OK:0\n", stderr="")) as run:
            result = Diagnostics.native_backend_check("CPU")
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["gpu_offload"])
        args = run.call_args.args[0]
        self.assertEqual(args[:3], [sys.executable, "-I", "-c"])
        self.assertIn("llama_backend_init()", args[3])
        self.assertIn("llama_backend_free()", args[3])
        self.assertEqual(run.call_args.kwargs["timeout"], 60)

    def test_backend_failure_or_crash_even_with_marker(self):
        for code in (1, 3221225477, -11):
            with self.subTest(code=code), patch.object(Diagnostics.subprocess, "run", return_value=Mock(
                    returncode=code, stdout="DRAGONIC_NATIVE_OK:0\n", stderr="WinError 126")):
                result = Diagnostics.native_backend_check()
                self.assertEqual(result["status"], "failed")
                self.assertIn("WinError 126", result["detail"])

    def test_zero_exit_without_marker_is_failure(self):
        with patch.object(Diagnostics.subprocess, "run", return_value=Mock(
                returncode=0, stdout="", stderr="")):
            self.assertEqual(Diagnostics.native_backend_check()["status"], "failed")

    def test_timeout(self):
        with patch.object(Diagnostics.subprocess, "run", side_effect=subprocess.TimeoutExpired("python", 60)):
            self.assertEqual(Diagnostics.native_backend_check()["status"], "timeout")

    def test_gpu_mismatch(self):
        with patch.object(Diagnostics.subprocess, "run", return_value=Mock(
                returncode=0, stdout="DRAGONIC_NATIVE_OK:0\n", stderr="")):
            self.assertEqual(Diagnostics.native_backend_check("Vulkan")["status"], "failed")

    def test_gpu_success(self):
        with patch.object(Diagnostics.subprocess, "run", return_value=Mock(
                returncode=0, stdout="DRAGONIC_NATIVE_OK:1\n", stderr="")):
            result = Diagnostics.native_backend_check("CUDA")
        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["gpu_offload"])

    def test_report_only_labels_backend_cpu_after_success(self):
        for installed, native, expected, backend_status, classification in (
            (True, {"status": "passed", "gpu_offload": False}, "CPU", "passed", "initialized"),
            (True, {"status": "passed", "gpu_offload": True}, "GPU enabled", "passed", "initialized"),
            (True, {"status": "failed", "gpu_offload": None}, "llama-cpp-python initialization failed", "failed", "initialization_failed"),
            (True, {"status": "timeout", "gpu_offload": None}, "llama-cpp-python diagnosis inconclusive", "timeout", "inconclusive"),
            (True, {"status": "failed", "gpu_offload": None, "failure_kind": "probe_launch"}, "llama-cpp-python diagnosis inconclusive", "failed", "inconclusive"),
            (True, {"status": "failed", "gpu_offload": None, "failure_kind": "probe_protocol"}, "llama-cpp-python diagnosis inconclusive", "failed", "inconclusive"),
            (False, None, "llama-cpp-python not installed", "not_installed", "not_installed"),
        ):
            for system in ("Windows", "Linux"):
                with self.subTest(installed=installed, expected=expected, system=system), \
                     patch.object(Diagnostics.platform, "system", return_value=system), \
                     patch.object(Diagnostics, "_gpu_nvidia", return_value=[]), \
                     patch.object(Diagnostics, "_system_gpus", return_value=[]), \
                     patch.object(Diagnostics, "_memory_bytes", return_value=None), \
                     patch.object(Diagnostics, "_processor_name", return_value="test"), \
                     patch.object(Diagnostics, "_dependency_versions", return_value={"llama_cpp_python": "0.3.36" if installed else None}), \
                     patch.object(Diagnostics.importlib.util, "find_spec", return_value=None), \
                     patch.object(Diagnostics, "windows_msvc_registry", return_value={"status": "present"}), \
                     patch.object(Diagnostics, "windows_native_runtime", return_value={}), \
                     patch.object(Diagnostics, "native_backend_check", return_value=native) as check:
                    report = Diagnostics.generate_report()
                    self.assertEqual(report["backend_inferencia"], expected)
                    self.assertEqual(report["backend_status"], classification)
                    self.assertEqual(report["backend_check"]["status"], classification)
                    self.assertEqual(report["backend_check"]["installed"], installed)
                    self.assertEqual(report["windows_msvc_registry"]["status"], "present")
                    self.assertEqual(report["dependencias"]["llama_cpp_python"], "0.3.36" if installed else None)
                    if system == "Windows":
                        self.assertEqual(report["windows_backend_check"]["status"], backend_status)
                    else:
                        self.assertIsNone(report["windows_backend_check"])
                    if not installed:
                        check.assert_not_called()
                    else:
                        check.assert_called_once()

    def test_module_discoverable_without_metadata_is_inconclusive(self):
        with patch.object(Diagnostics.importlib.util, "find_spec", return_value=object()), \
             patch.object(Diagnostics, "native_backend_check") as probe:
            result = Diagnostics.backend_diagnostic(None)
        self.assertEqual(result["status"], "inconclusive")
        self.assertIsNone(result["installed"])
        probe.assert_not_called()

    def test_module_discovery_failure_is_inconclusive(self):
        with patch.object(Diagnostics.importlib.util, "find_spec", side_effect=ValueError("invalid spec")):
            self.assertEqual(Diagnostics.backend_diagnostic(None)["status"], "inconclusive")

    def test_probe_launch_error_is_inconclusive_but_cli_rejects(self):
        with patch.object(Diagnostics.subprocess, "run", side_effect=OSError("cannot start")), \
             redirect_stdout(io.StringIO()) as stdout:
            raw = Diagnostics.native_backend_check()
            report = Diagnostics.backend_diagnostic("0.3.36")
            self.assertEqual(Diagnostics.main(["--native-backend-check", "CPU"]), 1)
        self.assertEqual(raw["failure_kind"], "probe_launch")
        self.assertEqual(report["status"], "inconclusive")
        self.assertIn("cannot start", stdout.getvalue())

    def test_missing_protocol_marker_is_inconclusive_but_cli_rejects(self):
        with patch.object(Diagnostics.subprocess, "run", return_value=Mock(returncode=0, stdout="", stderr="")), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(Diagnostics.backend_diagnostic("0.3.36")["status"], "inconclusive")
            self.assertEqual(Diagnostics.main(["--native-backend-check", "CPU"]), 1)

    def test_proven_backend_failure_still_blocks_cli(self):
        with patch.object(Diagnostics.subprocess, "run", return_value=Mock(returncode=1, stdout="", stderr="WinError 126")), \
             redirect_stdout(io.StringIO()):
            result = Diagnostics.backend_diagnostic("0.3.36")
            self.assertEqual(result["status"], "initialization_failed")
            self.assertEqual(Diagnostics.main(["--native-backend-check", "CPU"]), 1)

    def test_native_check_cli_error(self):
        with patch.object(Diagnostics, "native_backend_check", return_value={"status": "failed"}), \
             redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(Diagnostics.main(["--native-backend-check", "CPU"]), 1)
        self.assertEqual(json.loads(stdout.getvalue())["status"], "failed")


class InstallFlowTests(unittest.TestCase):
    PREFLIGHT = {
        "decision": "warn",
        "reason": "central_runtime_unverified",
        "registry": {"status": "absent"},
        "dlls": {"MSVCP140.dll": "not loadable"},
    }
    INITIAL_FAILURE = {"status": "failed", "failure_kind": "native_process", "gpu_offload": None}

    def run_install_flow(self, post_install_native):
        with patch.object(Diagnostics, "native_backend_check",
                          side_effect=[self.INITIAL_FAILURE, post_install_native]) as check, \
             patch.object(Diagnostics, "windows_runtime_preflight", return_value=self.PREFLIGHT), \
             patch.object(MSVC_Download, "install_verified_runtime", return_value={
                 "status": "installer_completed", "installer_exit_code": 1638, "installed": False,
             }) as install, \
             redirect_stdout(io.StringIO()) as stdout:
            code = Diagnostics.main(["--install-msvc-runtime", "CPU"])
        return code, json.loads(stdout.getvalue()), check, install

    def test_exit_1638_is_success_only_after_native_validation(self):
        code, result, check, install = self.run_install_flow({"status": "passed", "gpu_offload": False})
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "installed_and_validated")
        self.assertTrue(result["installed"])
        self.assertEqual(result["post_install_native"]["status"], "passed")
        self.assertEqual(check.call_count, 2)
        install.assert_called_once()

    def test_installer_success_without_native_validation_remains_failure(self):
        post = {"status": "failed", "failure_kind": "native_process", "gpu_offload": None}
        code, result, check, _ = self.run_install_flow(post)
        self.assertEqual(code, 1)
        self.assertEqual(result["status"], "post_install_validation_failed")
        self.assertFalse(result["installed"])
        self.assertEqual(result["post_install_native"], post)
        self.assertEqual(check.call_count, 2)


if __name__ == "__main__":
    unittest.main()
