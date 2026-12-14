import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tofu_release_kit.cli import main
from tofu_release_kit.io import MAX_INPUT_BYTES

ROOT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def test_inspect_and_invalid_input_exit_codes(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            args = [
                "inspect",
                "--config",
                str(ROOT / "examples/demo/release-kit.toml"),
                "--plan",
                str(ROOT / "tests/fixtures/safe-plan.json"),
                "--output",
                str(Path(temp) / "report.json"),
            ]
            self.assertEqual(main(args), 0)
            self.assertEqual(
                json.loads((Path(temp) / "report.json").read_text())["counts"],
                {"create": 1},
            )
            args[4] = str(Path(temp) / "does-not-exist.json")
            self.assertEqual(main(args), 2)

    def test_rejected_toml_inputs_exit_two_without_touching_existing_report(self):
        demo = (ROOT / "examples/demo/release-kit.toml").read_text(encoding="utf-8")
        for label, contents, expected in (
            (
                "utf16",
                demo.encode("utf-16"),
                "Cannot read valid UTF-8 TOML configuration",
            ),
            (
                "bad_utf8",
                demo.encode() + b"\n# private-marker \xff",
                "Cannot read valid UTF-8 TOML configuration",
            ),
            (
                "too_large",
                demo.encode() + b"\n#",
                "TOML configuration exceeds the 16 MiB limit",
            ),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                config = root / "release-kit.toml"
                config.write_bytes(contents)
                if label == "too_large":
                    with config.open("r+b") as stream:
                        stream.truncate(MAX_INPUT_BYTES + 1)
                output = root / "existing-report.json"
                output.write_bytes(b'{"previous": true}\n')
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tofu_release_kit",
                        "inspect",
                        "--config",
                        str(config),
                        "--plan",
                        str(ROOT / "tests/fixtures/safe-plan.json"),
                        "--output",
                        str(output),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertEqual(proc.stderr, f"error: {expected}\n")
                self.assertEqual(proc.stdout, "")
                self.assertEqual(output.read_bytes(), b'{"previous": true}\n')

    @unittest.skipUnless(shutil.which("opa"), "OPA required")
    def test_blocked_report_has_nonzero_exit_and_artifact(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            out = Path(temp) / "report.json"
            result = main(
                [
                    "report",
                    "--config",
                    str(ROOT / "examples/demo/release-kit.toml"),
                    "--plan",
                    str(ROOT / "tests/fixtures/protected-delete.json"),
                    "--output",
                    str(out),
                ]
            )
            self.assertEqual(result, 1)
            self.assertEqual(json.loads(out.read_text())["status"], "blocked")
