import os
import subprocess
import sys

import pytest


class _StandaloneTestItem(pytest.Item):
    def runtest(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        try:
            result = subprocess.run(
                [sys.executable, str(self.path)],
                cwd=str(self.config.rootpath),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise pytest.fail.Exception(
                f"standalone test timed out after 300 seconds: {self.path}"
            ) from exc

        if result.returncode != 0:
            output = "\n".join(part.rstrip()
                              for part in (result.stdout, result.stderr)
                              if part.rstrip())
            raise pytest.fail.Exception(
                f"standalone test exited {result.returncode}\n{output[-12000:]}"
            )

    def repr_failure(self, excinfo, style=None):
        return str(excinfo.value)

    def reportinfo(self):
        return self.path, 0, f"standalone {self.path.name}"


class _StandaloneTestFile(pytest.File):
    def collect(self):
        yield _StandaloneTestItem.from_parent(
            self,
            name=self.path.stem,
        )


@pytest.hookimpl(tryfirst=True)
def pytest_pycollect_makemodule(module_path, parent):
    if (module_path.suffix == ".py"
            and module_path.name.startswith("test_")
            and module_path.parent.name == "tests"):
        return _StandaloneTestFile.from_parent(parent, path=module_path)
    return None
