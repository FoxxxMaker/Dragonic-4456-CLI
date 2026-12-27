import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WindowsInstallerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.installer = (ROOT / "install_windows.ps1").read_text(encoding="utf-8")
        cls.clean_test = (ROOT / "tests" / "windows_clean_install.ps1").read_text(encoding="utf-8")
        cls.install_cmd = (ROOT / "Instalar_Dragonic_Windows.cmd").read_text(encoding="utf-8")
        cls.open_cmd = (ROOT / "Abrir_Dragonic_Windows.cmd").read_text(encoding="utf-8")

    def test_detects_only_supported_x64_python_versions(self):
        self.assertIn("[ValidateSet('3.12')]", self.installer)
        self.assertIn("$versions = @('3.12')", self.installer)
        self.assertNotIn("'3.13'", self.installer)
        self.assertIn("-Command 'py'", self.installer)
        self.assertIn('@("-$version-64")', self.installer)
        self.assertIn("struct.calcsize('P') == 8", self.installer)
        self.assertIn("platform.machine().lower() in ('amd64','x86_64')", self.installer)
        self.assertIn("[ValidateSet('3.12')]", self.clean_test)

    def test_missing_or_incompatible_python_offers_official_install(self):
        self.assertIn("if (-not $python) { $python = Install-CompatiblePython", self.installer)
        self.assertIn("Deseja baixar e instalar automaticamente o Python 3.12? [S/N]", self.installer)
        self.assertIn("https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe", self.installer)
        self.assertIn("python-3.12.10-amd64.exe", self.installer)
        self.assertIn("Get-AuthenticodeSignature", self.installer)
        self.assertIn("Python Software Foundation", self.installer)
        self.assertIn("InstallAllUsers=0", self.installer)
        self.assertIn("Python installation was cancelled", self.installer)
        self.assertIn("Could not prepare Python automatically", self.installer)
        self.assertIn("downloads/release/python-31210", self.installer)

    def test_consent_and_detection_precede_download(self):
        flow = self.installer[self.installer.index("function Install-CompatiblePython"):]
        self.assertLess(flow.index("Read-Host"), flow.index("$webClient.DownloadFile"))
        self.assertLess(flow.index("$answer.Trim() -notmatch"), flow.index("$webClient.DownloadFile"))
        self.assertLess(self.installer.index("$python = Get-CompatiblePython"),
                        self.installer.index("$python = Install-CompatiblePython"))
        self.assertIn("if (-not $python)", self.installer)

    def test_failure_and_post_install_checks_are_present(self):
        flow = self.installer[self.installer.index("function Install-CompatiblePython"):]
        for text in ("Could not prepare Python automatically", "signature could not be verified",
                     "Python installer failed or was cancelled", "requires a restart",
                     "Python was installed, but a compatible x64 interpreter could not be located"):
            self.assertIn(text, flow)
        self.assertLess(flow.index("Test-PythonCandidate -Command $localPython"),
                        flow.index("return [pscustomobject]@{ Command = $localPython"))

    def test_venv_is_reused_and_incomplete_venv_is_not_overwritten(self):
        self.assertIn("if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf))", self.installer)
        self.assertIn("An incomplete .venv already exists", self.installer)
        self.assertIn("The existing .venv uses an incompatible Python", self.installer)

    def test_python_installer_failure_is_reported(self):
        start = self.installer.index("$installer = Start-Process -FilePath $download")
        flow = self.installer[start:self.installer.index("Remove-Item -LiteralPath $tempDir", start)]
        self.assertIn("-ArgumentList $installerArgs -Wait -PassThru", flow)
        self.assertIn("$installerExitCode = $installer.ExitCode", flow)
        self.assertIn("$installerExitCode -eq 3010", flow)
        self.assertIn("$installerExitCode -ne 0", flow)
        self.assertNotIn("$LASTEXITCODE", flow)
        self.assertIn("Python installer failed or was cancelled", self.installer)

    def test_download_and_existing_installations_are_handled_conservatively(self):
        self.assertIn("[IO.Path]::GetRandomFileName()", self.installer)
        self.assertIn("X509NameType]::SimpleName", self.installer)
        self.assertIn("-cne 'Python Software Foundation'", self.installer)
        self.assertIn("Include_launcher=0", self.installer)
        self.assertIn("PrependPath=0", self.installer)
        self.assertIn("The default Python 3.12 folder already exists", self.installer)
        self.assertIn("($answer.Trim() -notmatch", self.installer)
        self.assertIn("Python was installed, but a compatible x64 interpreter could not be located", self.installer)

    def test_installer_does_not_execute_dragonic_implicitly(self):
        self.assertNotRegex(self.install_cmd, r"install_windows\.ps1.*-Launch")
        self.assertIn("Abrir_Dragonic_Windows.cmd", self.install_cmd)

    def test_open_entrypoint_reuses_venv_without_activation(self):
        self.assertIn(r".venv\Scripts\python.exe", self.open_cmd)
        self.assertIn('"%~dp0.venv\\Scripts\\python.exe" "%~dp0Main.py"', self.open_cmd)
        self.assertNotIn("activate", self.open_cmd.lower())

    def test_failed_setup_stops_the_launcher(self):
        # cmd expands %errorlevel% before executing the parenthesized block.
        after_call = self.open_cmd.split('call "%~dp0Instalar_Dragonic_Windows.cmd"', 1)[1]
        self.assertEqual(after_call.strip().splitlines()[0].strip(), "if errorlevel 1 exit /b 1")

    def test_python_installer_is_verified_before_execution(self):
        verify = self.installer.index("Get-AuthenticodeSignature")
        execute = self.installer.index("Start-Process -FilePath $download")
        self.assertLess(verify, execute)


if __name__ == "__main__":
    unittest.main()
