# SPDX-License-Identifier: MIT
"""Scaffold through public init and refer to family routes (AR-2, AR-7)."""

import json
import os
import re
import sys

import pytest

from tests.conftest import commit, dev, git, run, scaffold

ROUTES = [
    ("Flashing a board", "infra/guides/device.md"),
    (
        "Firmware, footprint, allocation and sizing profiles",
        "infra/guides/constrained-targets/SKILL.md",
    ),
    ("Building, the family bootstrap and firmware gates", "infra/docs/build.md"),
    ("Starting a new library", "infra/docs/new-library.md"),
]
ROWS = [f"| {work} | `{path}` |" for work, path in ROUTES]
ROUTE = ROWS[0]


def test_scaffold_passes_ci_with_the_family_route(library, infra_source):
    # synced-files fails here if the workflow predates the sanitizer call.
    checked = dev(library, "check", "--ci")
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "family-files [standards/repository/default]: PASS" in checked.stdout
    text = (library / "AGENTS.md").read_text()
    assert "Before work, read `infra/agents/AGENTS.md`;" in text
    assert all(row in (library / "infra/agents/AGENTS.md").read_text() for row in ROWS)
    assert len(text.encode()) < 4096  # the instruction file stays under 4 KiB
    assert git(library, "status", "--porcelain") == ""
    assert git(library / "infra", "rev-parse", "HEAD") == git(
        infra_source, "rev-parse", "HEAD",
    )
    modules = (library / ".gitmodules").read_text()
    assert f"url = {infra_source}" in modules
    context = json.loads(dev(library, "context", "--json").stdout)
    assert any(
        "infra/house/guides/engineering-standard" in str(value).replace("\\", "/")
        for value in json.dumps(context).split('"')
    )


def test_a_hardcoded_platform_template_refuses_the_scaffold(tmp_path, infra_source):
    agents = infra_source / "house/templates/family/AGENTS.md"
    agents.write_text(agents.read_text() + "| Extra | `platform/extra.md` |\n")
    commit(infra_source / "house", "docs: add a route")
    commit(infra_source, "deps: move the platform pin")
    refused = run(
        sys.executable, "-m", "pico_tooling", "scaffold", tmp_path / "refused",
        "--name", "refused", "--infra-repository", str(infra_source),
        cwd=infra_source, check=False,
    )
    assert refused.returncode == 2
    assert "AGENTS.md hardcodes platform/" in refused.stderr


def test_the_scaffold_commit_subject_follows_the_commit_rule(library):
    # The subject has a listed area, imperative lowercase summary, at
    # most 72 characters and no final full stop (EN-07.2). The scaffold CI
    # test also runs the commits gate.
    subject = git(library, "log", "-1", "--format=%s")
    assert subject == "tooling: scaffold the library from the pico family template"
    assert len(subject) <= 72
    assert re.fullmatch(
        r"(?:build|ci|deps|docs|examples|release|tests|tooling): [a-z][^.]*[^.]",
        subject,
    )
    assert "Co-Authored-By" not in git(library, "log", "-1", "--format=%B")


def test_scaffold_history_records_only_the_distribution_url(tmp_path, infra_source):
    # The local checkout path must never enter committed pin metadata (AR-7).
    url = "https://example.invalid/distribution/pico-tooling.git"
    destination = tmp_path / "history library"
    run(sys.executable, "-m", "pico_tooling", "scaffold", destination,
        "--name", "pico-drv8833", "--infra-repository", url, cwd=infra_source)
    for revision in git(destination, "rev-list", "HEAD").splitlines():
        modules = git(destination, "show", f"{revision}:.gitmodules")
        assert f"url = {url}" in modules
        assert str(infra_source) not in modules


def test_scaffold_name_defines_the_cmake_package_and_targets(tmp_path, infra_source):
    # Distribution names map to CMake identifiers and option prefixes (AR-7).
    destination = scaffold(
        infra_source, tmp_path / "named library", name="pico-drv8833",
    )
    cmake = (destination / "CMakeLists.txt").read_text()
    assert "project(pico_drv8833 VERSION" in cmake
    assert "pico_family_bootstrap(PICO_DRV8833)" in cmake
    assert "house_cxx_enable_sanitizers(PICO_DRV8833)" in cmake
    assert "house_cxx_add_strict_target(pico_drv8833_strict" in cmake
    assert "PACKAGE pico_drv8833 VERSION" in cmake
    assert (
        "NAMESPACE pico_drv8833 TARGETS pico_drv8833_core pico_drv8833_value "
        "pico_drv8833_strict" in cmake
    )
    assert "house_cxx_declare_tests_option(PICO_DRV8833)" in cmake
    consumer = (destination / "tests/consumer/CMakeLists.txt").read_text()
    assert "find_package(pico_drv8833 CONFIG REQUIRED)" in consumer
    assert "pico_drv8833::core" in consumer
    # The template's umbrella header and version test take the name (CXX-13.1).
    header = destination / "include/pico_drv8833/pico_drv8833.hpp"
    assert "namespace pico_drv8833 {" in header.read_text()
    version_test = (destination / "tests/pico_drv8833_test.cpp").read_text()
    assert "PICO_DRV8833_CMAKE_VERSION_MAJOR" in version_test
    assert not (destination / "include/sample").exists()
    assert (destination / "README.md").read_text().startswith("# pico-drv8833\n")
    assert "TEST(PicoDrv8833, VersionMatches" in version_test
    specification = (destination / "docs/technical-specification.md").read_text()
    assert "`PicoDrv8833.VersionMatchesTheBuildSystem`" in specification
    documents = "".join(p.read_text() for p in (destination / "docs").glob("*.md"))
    assert "pico_drv8833/pico_drv8833.hpp" in documents
    assert "pico_drv8833::core" in documents
    assert not re.search(r"\bsample(?:/|::|\.hpp)|\bSample\.", documents)


def test_a_name_of_a_template_file_is_refused(tmp_path, infra_source):
    # include/sample/sample.hpp would replace value.hpp beside it (AR-7).
    refused = run(
        sys.executable, "-m", "pico_tooling", "scaffold", tmp_path / "value",
        "--name", "value", "--infra-repository", str(infra_source), "--lang", "cxx",
        cwd=infra_source, check=False,
    )
    assert refused.returncode == 2, refused.stdout + refused.stderr
    assert "name value is a file of the C++ template" in refused.stderr
    assert not (tmp_path / "value").exists()


def replace_once(path, pattern, new):
    text, count = re.subn(pattern, lambda _: new, path.read_text(), flags=re.DOTALL)
    assert count == 1, pattern
    path.write_text(text)


@pytest.mark.real_sdk
def test_the_guides_snippets_pass_every_check(tmp_path, infra_source):
    # The new-library guide's snippets for firmware, examples and refused boards,
    # with the platform that the refused board needs, pass the whole local check.
    sdk = os.environ.get("PICO_FAMILY_TEST_SDK")
    if not sdk:
        pytest.skip("PICO_FAMILY_TEST_SDK names no Pico SDK")
    root = scaffold(infra_source, tmp_path / "firmware library", name="pico-new")
    guide = (infra_source / "docs/new-library.md").read_text()
    guide = guide.replace("<name>", "pico_new").replace("<PREFIX>", "PICO_NEW")

    def snippets(heading):
        section = guide.split(f"## {heading}\n")[1].split("\n## ")[0]
        return re.findall(r"```(?:cmake|toml)\n(.*?)```", section, re.DOTALL)

    top, modes, consumer = snippets("Firmware builds")
    (examples,) = snippets("Examples")
    case, board = snippets("Refused boards")
    # The refused-board case is that of a library with a platform.
    top = top.replace("bootstrap(PICO_NEW)", "bootstrap(PICO_NEW PLATFORM rp2350)")
    cmake = root / "CMakeLists.txt"
    replace_once(
        cmake,
        r"include\(cmake/pico_family_bootstrap.*?add_strict_target\([^)]*\)\n", top,
    )
    cmake.write_text(cmake.read_text() + examples)
    house = root / "house.toml"
    replace_once(house, r"\[packages\.root\.modes\]\n(?:\w+ = [^\n]*\n)+", modes)
    house.write_text(house.read_text() + "\n" + case)
    (root / "tests/consumer/CMakeLists.txt").write_text(consumer)
    licence = "SPDX-License-Identifier: MIT\n"
    for path, text in {
        "tests/consumer-board/CMakeLists.txt": board,
        "examples/CMakeLists.txt": f"# {licence}add_subdirectory(blink)\n",
        "examples/blink/CMakeLists.txt": (
            f"# {licence}add_executable(blink main.cpp)\n"
            "target_link_libraries(blink PRIVATE pico_new_strict pico_stdlib)\n"
        ),
        "examples/blink/main.cpp": f"// {licence}int main() {{ return 0; }}\n",
    }.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    commit(root, "build: add firmware")
    done = run(
        sys.executable, "dev.py", "check", cwd=root, env={"PICO_SDK_PATH": sdk},
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "pico-w-refused (refused at consumer-configure)" in done.stdout
    assert (root / "build-firmware/examples/blink/blink.elf").is_file()


def test_scaffold_instructions_describe_a_library(library):
    # Root instructions describe the consumer's repository role (AR-2, AR-7).
    text = (library / "AGENTS.md").read_text()
    assert "This repository is a library in a product family." in text
    assert "owns a product family's packages" not in text
