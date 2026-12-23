"""Unit tests verifying package metadata and prompt distribution in sdist and wheel."""

import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import List, Set

REPO_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = REPO_ROOT / "src" / "bcp" / "prompts"
EXPECTED_PROMPT_COUNT = 36
GPT6_OVERRIDE_RELATIVE = "thirteen/overrides/gpt-6-luna/functional/business-rules.md"


def _expected_relative_prompt_paths() -> Set[str]:
    return {
        path.relative_to(PROMPTS_DIR).as_posix()
        for path in PROMPTS_DIR.rglob("*.md")
        if path.is_file()
    }


def _find_setuptools_python() -> str:
    candidates: List[str] = [sys.executable]
    for fallback_name in ("python3", "python"):
        resolved = shutil.which(fallback_name)
        if resolved and resolved not in candidates:
            candidates.append(resolved)

    for interpreter in candidates:
        probe = subprocess.run(
            [interpreter, "-c", "import setuptools.build_meta, wheel"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return interpreter

    raise RuntimeError("No Python interpreter with setuptools and wheel found for packaging test")


def test_all_prompt_files_exist_in_source_tree() -> None:
    prompt_paths = _expected_relative_prompt_paths()
    assert len(prompt_paths) == EXPECTED_PROMPT_COUNT
    assert GPT6_OVERRIDE_RELATIVE in prompt_paths


def test_manifest_and_setup_packaging_declarations() -> None:
    manifest_content = (REPO_ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert "recursive-include src/bcp/prompts *.md" in manifest_content
    assert "include .env.*.example" in manifest_content
    assert "include .env.example\n" not in manifest_content

    setup_content = (REPO_ROOT / "setup.py").read_text(encoding="utf-8")
    assert "include_package_data=True" in setup_content
    assert '"bcp": ["prompts/**/*.md"]' in setup_content
    assert '"httpx>=0.27.0"' in setup_content


def test_sdist_and_wheel_include_all_prompt_templates(tmp_path: Path) -> None:
    expected_prompts = _expected_relative_prompt_paths()
    assert len(expected_prompts) == EXPECTED_PROMPT_COUNT

    staging_dir = tmp_path / "repo"
    shutil.copytree(
        REPO_ROOT,
        staging_dir,
        ignore=shutil.ignore_patterns(
            ".venv",
            ".git",
            ".mypy_cache",
            ".pytest_cache",
            "__pycache__",
            "build",
            "dist",
            "*.egg-info",
            "*.pyc",
        ),
    )

    out_dir = tmp_path / "dist"
    out_dir.mkdir()

    interpreter = _find_setuptools_python()
    build_script = (
        "import setuptools.build_meta as bm; "
        f"bm.build_sdist({str(out_dir)!r}); "
        f"bm.build_wheel({str(out_dir)!r})"
    )
    clean_env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("COV_CORE", "COVERAGE_"))
    }
    result = subprocess.run(
        [interpreter, "-c", build_script],
        cwd=staging_dir,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"Build failed:\n{result.stdout}\n{result.stderr}"

    sdist_files = list(out_dir.glob("*.tar.gz"))
    wheel_files = list(out_dir.glob("*.whl"))
    assert len(sdist_files) == 1
    assert len(wheel_files) == 1

    with tarfile.open(sdist_files[0], "r:gz") as archive:
        sdist_members = archive.getnames()
    sdist_prompts = {
        member.split("src/bcp/prompts/", 1)[1]
        for member in sdist_members
        if "src/bcp/prompts/" in member and member.endswith(".md")
    }
    assert sdist_prompts == expected_prompts
    assert GPT6_OVERRIDE_RELATIVE in sdist_prompts

    with zipfile.ZipFile(wheel_files[0], "r") as archive:
        wheel_members = archive.namelist()
    wheel_prompts = {
        member.split("bcp/prompts/", 1)[1]
        for member in wheel_members
        if member.startswith("bcp/prompts/") and member.endswith(".md")
    }
    assert wheel_prompts == expected_prompts
    assert GPT6_OVERRIDE_RELATIVE in wheel_prompts
