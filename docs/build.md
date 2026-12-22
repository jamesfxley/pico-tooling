# Building family libraries

House reads `family = "infra"` in a library's `house.toml` and imports gates
and the firmware profile from `family.toml`. The [README](../README.md)
defines the shared terms. Read [usage-guide.md](usage-guide.md) for CMake
helper signatures. Include `cmake/pico_family_bootstrap.cmake` before
`project()`, call `pico_family_bootstrap`, then initialise the SDK after
`project()`. Libraries declare product pins with `pico_family_dependency` in
`CMakeLists.txt`, before `pico_family_make_available` populates them. The
family file registers its House copy as the build's House context, so a family
build and a House-only library share one context and one dependency registry;
`pico_family_dependency`, `pico_family_make_available` and
`pico_family_propagate_install` forward to House's helpers. A parent's House
context wins; otherwise the family uses its own `house/` submodule, and a
pico-tooling copy without that submodule fetches the pinned House revision
once. A House copy the family selects must be the pinned release.

Run `python3 dev.py build` to configure, clean-build and test enabled trees.
Firmware uses `PICO_SDK_PATH` and the `board` matrix axis. House's built-in
`sanitize` tree uses `house_cxx_enable_sanitizers` and
`HOUSE_MATRIX_SANITIZE=address` or `thread`. Per-tree gate names include `build:firmware` and
`lint:sanitize`. Each CI group runs independently. The `lint` group runs one
job per lint instance, leaving out trees the library lacks: `all` and
`sanitize` under AddressSanitizer, `sanitize` again under ThreadSanitizer,
`firmware` and `fuzz`. It prepares with `dev.py build --configure-only`;
the family's `firmware` row prepares with `dev.py build --tree firmware`, and
its `build` row runs two cells (AR-2).

A library with fuzzers has the job `check_fuzz`. House refuses a `fuzz` row in a
repository without fuzzers, so the family file has none. The library declares its
own, with the `container_options` of the family's `build` row and any matrix axis
that its fuzz tree needs:

```toml
[[ci.require]]
group = "fuzz"
container_options = "--security-opt seccomp=unconfined"
```

`python3 dev.py sync` renders House's fixed-path copies, devcontainer,
`.gitignore`, `.gitattributes` and workflow. The family's overlays add the
firmware image files to both Git files and the device proxy's connection file to
`.gitignore`; a library's own lines go in
`[sync.overlay.gitignore]` and `[sync.overlay.gitattributes]` of its
`house.toml`. `python3 -m infra.pico_tooling sync` writes only the generated CMake
bootstrap. `family-files` compares that bootstrap. [Infrastructure
freshness](usage-guide.md#infrastructure-freshness) describes the online
`family-freshness` gate. The `footprint` and `symbols` gates use the library's
declared budgets after firmware builds. Neither plain CMake nor House performs
product dependency selection policing.

A library takes a new infra patch release with its next change, when it needs
a fix the release carries, or when it moves a product pin to a revision whose
infra pin is newer than its own; `cmake/pico_family.cmake` refuses a build
whose infra is older than a dependency's pin. A release is taken at once only
where it fixes a gate defect that fails that library's CI, or a security
defect. While the major version is 0, a build refuses infra pins of different
minor versions, so a minor release is taken by every library, dependencies
before their consumers. An open pull request takes a new `main` only to merge.

See [installed SDK links](usage-guide.md#installed-sdk-links) for exporting
SDK-linked targets and restoring their links in installed consumers.

Profile-dependent footprint budgets use an optional `when` table on the row;
see [the pico.toml reference](usage-guide.md#embedded-gates). House's declared
matrix axes supply the matching `HOUSE_MATRIX_<AXIS>` environment variables.
Unmet rows are informational and are not measured.
