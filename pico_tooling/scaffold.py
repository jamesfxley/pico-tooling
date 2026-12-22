# SPDX-License-Identifier: MIT
"""Scaffold a library: House init, then family and House sync (AR-7).

House renders templates through its public init command with the pin and
platform path options. The family adds its input, CMake calls and bootstrap.
"""

import re
import subprocess
import sys
from pathlib import Path

from .metadata import NAME, InputError
from .sync import sync

# House's family template states the role of a family repository; a library
# replaces it. The template's wrapping and spelling are House's to change.
ROLE = re.compile(
    r"This\s+repository\s+owns\s+a\s+product\s+family's\s+packages,\s+"
    r"dependency\s+graph,\s+profiles\s+and\s+target-specific\s+behaviou?r\.",
)

# The names House's C++ template gives its package and its option prefix.
SAMPLE = re.compile(r"\bsample(?=\b|_)")
SAMPLE_PREFIX = re.compile(r"\bSAMPLE(?=\b|_)")
SAMPLE_IN_DOCUMENTS = re.compile(r"\bsample(?=/|::|\.hpp)")
# The template's version test suite, in the test and in the specification.
SAMPLE_SUITE = re.compile(r"(?<=TEST\()Sample(?=,)|\bSample(?=\.[A-Z])")

# The scaffold commit covers the repository's sources, docs and configuration.
SUBJECT = "tooling: scaffold the library from the pico family template"


def run(*args, cwd):
    done = subprocess.run(
        [str(arg) for arg in args], cwd=cwd, capture_output=True, text=True,
        check=False,
    )
    if done.returncode:
        raise InputError(
            f"{' '.join(str(arg) for arg in args)}: "
            f"{(done.stdout + done.stderr).strip()}",
        )
    return done.stdout


def refuse_a_template_name(infra, identifier):
    """Refuse a name whose files would replace others of the C++ template."""
    template = infra / "house/templates/family/cxx"
    paths = {path.relative_to(template).as_posix() for path in template.rglob("*.?pp")}
    if any(SAMPLE.sub(identifier, path) in paths - {path} for path in paths):
        raise InputError(f"name {identifier} is a file of the C++ template")


def name_the_sample(destination, identifier, prefix):
    """Give the C++ template's sample package the library's name (AR-7).

    Sources and CMake files take the name throughout, in contents and in paths.
    Documents take it only where they name a header, a target or the version
    test.
    """
    suite = "".join(part.capitalize() for part in identifier.split("_"))
    code = [
        path for path in sorted(destination.rglob("*"))
        if path.is_file()
        and path.relative_to(destination).parts[0] != "infra"
        and (path.name == "CMakeLists.txt" or path.suffix in {".cpp", ".hpp"})
    ]
    documents = sorted((destination / "docs").glob("*.md"))
    for path in code:
        text = SAMPLE.sub(identifier, path.read_text(encoding="utf-8"))
        text = SAMPLE_SUITE.sub(suite, SAMPLE_PREFIX.sub(prefix, text))
        path.write_text(text, encoding="utf-8", newline="\n")
        relative = path.relative_to(destination).as_posix()
        target = destination / SAMPLE.sub(identifier, relative)
        if target != path:
            target.parent.mkdir(parents=True, exist_ok=True)
            path.rename(target)
            if not any(path.parent.iterdir()):
                path.parent.rmdir()
    for path in documents:
        text = SAMPLE_IN_DOCUMENTS.sub(identifier, path.read_text(encoding="utf-8"))
        text = SAMPLE_SUITE.sub(suite, text)
        path.write_text(text, encoding="utf-8", newline="\n")


def scaffold(destination, name, infra_repository, languages):
    """Create a committed library at destination pinned to this checkout."""
    if not NAME.fullmatch(name):
        raise InputError(
            "--name must use lowercase letters, digits and hyphens",
        )
    identifier = name.replace("-", "_")
    prefix = identifier.upper()
    languages = languages or ["cxx"]
    infra = Path(__file__).resolve().parents[1]
    destination = Path(destination).absolute()
    if "cxx" in languages:
        refuse_a_template_name(infra, identifier)
    command = [
        sys.executable, infra / "dev.py", "init", destination, "--kind", "family",
        "--platform-source", infra, "--pin-path", "infra",
        "--platform-path", "infra/house",
    ]
    for language in dict.fromkeys(languages):
        command.extend(["--lang", language])
    run(*command, cwd=infra)
    run(
        "git", "config", "-f", ".gitmodules", "submodule.infra.url", infra_repository,
        cwd=destination,
    )
    (destination / "pico.toml").write_text(
        f'name = "{name}"\n\n[infra]\nrepository = "{infra_repository}"\n',
        encoding="utf-8", newline="\n",
    )
    if "cxx" in languages:
        # Before the family's calls, which already carry the library's name.
        name_the_sample(destination, identifier, prefix)
        cmake = destination / "CMakeLists.txt"
        text = cmake.read_text(encoding="utf-8").replace(
            "project(",
            "include(cmake/pico_family_bootstrap.cmake)\n"
            f"pico_family_bootstrap({prefix})\nproject(",
            1,
        )
        text = text.replace(
            "house_cxx_common_settings(OFF)",
            f"house_cxx_common_settings(OFF)\nhouse_cxx_enable_sanitizers({prefix})",
        )
        cmake.write_text(text, encoding="utf-8", newline="\n")
    readme = destination / "README.md"
    text = readme.read_text(encoding="utf-8")
    readme.write_text(
        f"# {name}\n" + text.split("\n", 1)[1], encoding="utf-8", newline="\n",
    )
    agents = destination / "AGENTS.md"
    text, count = ROLE.subn(
        "This repository is a library in a product family.",
        agents.read_text(encoding="utf-8").replace("# Product family", f"# {name}"),
    )
    if count != 1:
        raise InputError(
            "the platform's family AGENTS.md no longer states the family role; "
            "update the scaffold's role sentence",
        )
    agents.write_text(text, encoding="utf-8", newline="\n")
    sync(destination)
    if "cxx" in languages:
        # A longer name than the template's can move a line past the limit.
        run("git", "add", "--all", cwd=destination)
        run(sys.executable, "dev.py", "format", cwd=destination)
    # Init rendered the workflow before the CMake edits added the sanitizer call.
    run(sys.executable, "dev.py", "sync", cwd=destination)
    run("git", "add", "--all", cwd=destination)
    run(
        "git", "commit", "--amend", "--quiet", "-m", SUBJECT,
        cwd=destination,
    )
