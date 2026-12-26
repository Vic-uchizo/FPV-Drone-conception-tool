"""Architecture, packaging and documentation acceptance tests (§8, §9.5-9.7)."""

from __future__ import annotations

import ast
import importlib.util
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from drone_tool import formulas, ui

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def runtime_source_files() -> list[Path]:
    files = [PROJECT_ROOT / "main.py"]
    files.extend(sorted((PROJECT_ROOT / "drone_tool").glob("*.py")))
    return files


@pytest.mark.parametrize("path", runtime_source_files(), ids=lambda p: str(p.relative_to(PROJECT_ROOT)))
def test_runtime_imports_only_stdlib(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:  # package-relative import within drone_tool
                continue
            if node.module:
                imported.add(node.module.split(".")[0])
    stdlib = set(sys.stdlib_module_names)
    project_packages = {"drone_tool"}
    non_stdlib = imported - stdlib - project_packages
    assert not non_stdlib, f"{path.name} imports non-stdlib modules: {sorted(non_stdlib)}"


def test_main_py_import_has_no_side_effects():
    source = PROJECT_ROOT / "main.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    guard = [
        n for n in tree.body
        if isinstance(n, ast.If)
        and ast.dump(n.test).find("__name__") != -1
        and ast.dump(n.test).find("__main__") != -1
    ]
    assert guard, "main.py should guard main() with if __name__ == '__main__'"

    with patch.object(ui, "main") as mocked_main:
        spec = importlib.util.spec_from_file_location("main_import_probe", source)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        assert module.main is mocked_main
        mocked_main.assert_not_called()


def test_ui_main_starts_tk_mainloop_once():
    fake_root = MagicMock()
    with (
        patch.object(ui.tk, "Tk", return_value=fake_root) as tk_cls,
        patch.object(ui.ttk, "Style") as style_cls,
        patch.object(ui, "App") as app_cls,
    ):
        style_cls.return_value.theme_names.return_value = ["clam", "default"]
        ui.main()
        tk_cls.assert_called_once_with()
        app_cls.assert_called_once_with(fake_root)
        assert fake_root.mainloop.call_count == 1


def _expected_pyinstaller_cmd():
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "FPVDroneConceptionTool",
        "--add-data",
        f"docs{os.pathsep}docs",
        "main.py",
    ]


def test_build_exe_invokes_pyinstaller_with_documented_flags():
    import build_exe

    with (
        patch("build_exe.importlib.util.find_spec", return_value=object()),
        patch("build_exe.subprocess.run") as run_mock,
    ):
        build_exe.main()

    assert run_mock.call_count == 1
    args, kwargs = run_mock.call_args
    assert args[0] == _expected_pyinstaller_cmd()
    assert kwargs["check"] is True
    assert Path(kwargs["cwd"]) == PROJECT_ROOT


def test_build_exe_auto_installs_pyinstaller_when_missing():
    import build_exe

    with (
        patch("build_exe.importlib.util.find_spec", return_value=None),
        patch("build_exe.subprocess.run") as run_mock,
    ):
        build_exe.main()

    assert run_mock.call_count == 2
    install_cmd, install_kwargs = run_mock.call_args_list[0]
    assert install_cmd[0] == [
        sys.executable, "-m", "pip", "install", "-r", str(PROJECT_ROOT / "requirements.txt")
    ]
    assert install_kwargs["check"] is True
    build_cmd, build_kwargs = run_mock.call_args_list[1]
    assert build_cmd[0] == _expected_pyinstaller_cmd()
    assert build_kwargs["check"] is True


def test_requirements_txt_declares_pyinstaller():
    content = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "pyinstaller>=5.0" in content


def test_every_public_formula_is_documented_by_name_and_equation():
    doc = (PROJECT_ROOT / "docs" / "FORMULAS.md").read_text(encoding="utf-8")
    public_funcs = [
        name for name, obj in vars(formulas).items()
        if not name.startswith("_")
        and callable(obj)
        and getattr(obj, "__module__", None) == formulas.__name__
    ]
    assert len(public_funcs) == 20  # ARCHITECTURE.md §5 lists 20 public formulas
    for name in public_funcs:
        assert name in doc, f"{name} missing from docs/FORMULAS.md"
        assert f"{name}(" in doc, f"Equation/signature for {name} missing from docs/FORMULAS.md"


def test_readme_documents_run_build_and_formulas():
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    for phrase in ("python main.py", "python build_exe.py", "FPVDroneConceptionTool.exe", "docs/FORMULAS.md"):
        assert phrase in readme
