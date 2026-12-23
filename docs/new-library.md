# New libraries

From a clean committed pico-tooling checkout, run:

```text
python3 -m pico_tooling scaffold ../pico-new --name pico-new --infra-repository https://github.com/jamesfxley/pico-tooling.git --lang cxx
```

The scaffold pins infra and its nested House, refers to `family = "infra"`,
and writes `pico.toml` and the generated CMake bootstrap. The single scaffold
commit records the distribution URL, without a local checkout URL in its
history. The name supplies the README title and CMake package/target
identifiers: `pico-drv8833` uses `pico_drv8833` and option prefix
`PICO_DRV8833`. The generated `AGENTS.md` describes a library and points to
`infra/agents/AGENTS.md`. There is no adapter directory. Initialise recursive
pins before running `python3 dev.py check --ci`.

For a C++ library the scaffold gives House's template the library's name. It has
the umbrella target `<name>::core` and header
`include/<name>/<name>.hpp`
([CXX-13.1](../house/standard/cxx/13-repository-layout.md)), and version
constants bound to `project(VERSION)` with their test `tests/<name>_test.cpp`
(CXX-13.5). Here `<name>` is the CMake name, `pico_drv8833` for `pico-drv8833`.
The scaffold formats the sources, so it needs House's pinned `clang-format`.

The library's choices are a short list:

- `house.toml`: family, packages, consumer_cases and repository overrides.
- `pico.toml`: name, infra release repository, footprint and symbols budgets.
- `CMakeLists.txt`: product dependency calls; declare all pins with
  `pico_family_dependency` before calling `pico_family_make_available`.

House renders root configuration and the devcontainer from the family overlay.
The bootstrap alone carries the infra revision and URL for source consumers
whose infra directory is absent. Run `python3 -m infra.pico_tooling sync`
after moving the infra pin, then `python3 dev.py sync` and review the
resulting diff. A library owns `tests/.clang-tidy`; scope disables follow
[EN-00.5](../house/standard/engineering/00-conformance.md). See
[build.md](build.md) for build modes and [usage-guide.md](usage-guide.md) for
CMake helper signatures and gate budgets.

See [installed SDK links](usage-guide.md#installed-sdk-links) for exporting
SDK-linked targets and restoring their links in installed consumers.

## Firmware builds

The scaffold builds for the host only. A library with firmware code, examples
or a device test adds `ASM` to the `project()` languages, initialises the SDK
and compiles the SDK's sources without `-Werror`. These lines replace the
scaffold's from the bootstrap to the strict target:

```cmake
include(cmake/pico_family_bootstrap.cmake)
pico_family_bootstrap(<PREFIX>)
project(<name> VERSION 0.1.0 LANGUAGES C CXX ASM)
include(infra/house/cxx/cmake/house.cmake)
house_cxx_common_settings(${<PREFIX>_BUILD_FIRMWARE})
house_cxx_enable_sanitizers(<PREFIX>)
pico_family_init_sdk(${<PREFIX>_BUILD_FIRMWARE})
house_cxx_add_strict_target(<name>_strict
    VENDOR_SOURCES ${<PREFIX>_BUILD_FIRMWARE} LANGUAGES CXX)
```

`dev.py build` fails a tree that has no CTest test, unless its package mode says
that it has none. Until the firmware tree has one, declare in `house.toml`:

```toml
[packages.root.modes]
host = "build-test-install"
firmware = "build-install"
```

The consumer gate then also builds `tests/consumer` against the installed
firmware package. Make that consumer a firmware program where an SDK is named:

```cmake
# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.26)
if(PICO_SDK_PATH)
    include(${PICO_SDK_PATH}/external/pico_sdk_import.cmake)
    project(<name>_consumer LANGUAGES C CXX ASM)
    pico_sdk_init()
    # The SDK's toolchain file confines find_package to its sysroot.
    set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE BOTH)
else()
    project(<name>_consumer LANGUAGES CXX)
endif()
include(house_consumer)
find_package(<name> CONFIG REQUIRED)
add_executable(consumer main.cpp)
target_link_libraries(consumer PRIVATE <name>::core)
if(PICO_SDK_PATH)
    target_link_libraries(consumer PRIVATE pico_stdlib)
endif()
house_cxx_strict_consumer(consumer)
```

## Examples

Firmware examples go in `examples/<example>/`, with an `examples/CMakeLists.txt`
that adds each. The
[examples option](usage-guide.md#cmake-entry-points) builds them in a top-level
firmware build:

```cmake
pico_family_declare_examples_option(<PREFIX>)
if(<PREFIX>_ENABLE_EXAMPLES)
    add_subdirectory(examples)
endif()
```

## Refused boards

A library that passes `PLATFORM` or `CYW43` to `pico_family_bootstrap` declares
a consumer case in `house.toml` for each reason it refuses a board, with the
refusal as its `message` ([consumer options](../house/cxx/README.md)). This one
is for `PLATFORM rp2350`:

```toml
[[packages.root.consumer_cases]]
name = "pico-w-refused"
tree = "firmware"
consumer_args = ["-DPICO_BOARD=pico_w"]
source = "tests/consumer-board"
expect = "fails"
stage = "consumer-configure"
message = "<PREFIX> needs PICO_PLATFORM rp2350"
```

`tests/consumer-board/CMakeLists.txt` is a consumer on that board, which adds
the library as a subdirectory:

```cmake
# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.26)
include(${PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(<name>_consumer_board C CXX ASM)
pico_sdk_init()
add_subdirectory(${CMAKE_CURRENT_LIST_DIR}/../.. library)
```

For `CYW43`, use a board of the library's platform that has no radio, `pico2` or
`pico`, and the message `<PREFIX> needs a board with the CYW43 radio`. The cases
run where the firmware tree does, when `PICO_SDK_PATH` names an SDK.

## Device tests

A library with code a host test cannot establish, such as a hardware layer or
a transport, adds a device-test image under `tests/device/`:

```text
tests/device/CMakeLists.txt
tests/device/main.cpp
```

The top-level `CMakeLists.txt` adds it beside `examples/`, in firmware builds
of the top-level project only, since the host `tests/` tree is not configured
in a firmware build:

```cmake
if(PROJECT_IS_TOP_LEVEL AND <PREFIX>_BUILD_FIRMWARE)
    add_subdirectory(tests/device)
endif()
```

`tests/device/CMakeLists.txt` adds the image:

```cmake
pico_family_add_device_test(<package>_device_tests
    PACKAGE <package>
    SOURCES main.cpp
    LIBRARIES <package>::<library>)
```

`main.cpp` initialises stdio, constructs a `pico_family::device_test::Run`,
which waits for the console, calls `check(<requirement ID>, <case-name>,
passed, detail)` once per case, then `finish()`. It needs the settings
under [firmware builds](#firmware-builds). See the [device
guide](../guides/device.md#device-tests) for the output, the run command and
what to record.

## Publication and first release

The repository gets a one-line description. The
[publication requirements](../house/guides/new-repo/SKILL.md#publication) cover
the `defect` label, private vulnerability reporting and branch protection.

The first release is the version that `project()` and the umbrella header
state, tagged `v<version>`
([EN-07.7](../house/standard/engineering/07-version-control.md)), after the
validation and with the notes that
[EN-06](../house/standard/engineering/06-release-and-versioning.md) requires.
Each of these GitHub writes needs its own approval.
