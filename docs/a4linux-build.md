# A4Linux Apple TV 2G build

The `aTV2G` target builds FreeiBoot for AppleTV2,1 (A1378, Cortex-A8). This is a compile-only milestone. It verifies ELF and flat-image structure and checks byte reproducibility under the recorded build environment. The Apple TV 2G Linux menu entry returns `ENOTSUP` before loading a kernel or changing CPU state. Hardware support and Linux boot are pending.

## Dependencies

| Component | Build requirement |
| --- | --- |
| Host | x86-64 Linux. The reported Milestone 1 builds used Ubuntu 26.04 in WSL2. CI uses Ubuntu 24.04 GitHub-hosted runners. |
| Host C compiler and libraries | GCC/binutils and Linux headers, zlib, libpng, OpenSSL libcrypto, libm and libdl. The image converter links the repository's x86-64 `libxpwn.a` and `libcommon.a`. |
| ARM compiler and inspection tools | Arm GNU Toolchain 14.2.Rel1 for `arm-none-eabi`, GCC 14.2.1, with the matching binutils. The Arm distribution is pinned by archive SHA-256. |
| Build system | Python 3.14.4, SCons 4.8.1, Git, and standard Linux shell tools. |
| Downloads | HTTPS client, CA certificates, XZ, and tar. Doxygen is optional for documentation and is outside this target. |

Ubuntu host packages:

```bash
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  build-essential ca-certificates curl git libpng-dev libssl-dev python3-venv xz-utils zlib1g-dev
```

Install Python 3.14.4 separately if the host does not provide it. Activate a virtual environment and install SCons:

```bash
python3.14 -m venv "$HOME/.venvs/freeiboot"
. "$HOME/.venvs/freeiboot/bin/activate"
python -m pip install --only-binary=:all: SCons==4.8.1
python --version
scons --version
```

Fetch and verify the x86-64 Linux distribution of the ARM toolchain:

```bash
toolchain_dir="$(mktemp -d "$HOME/freeiboot-toolchain.XXXXXX")"
release=14.2.rel1
name="arm-gnu-toolchain-$release-x86_64-arm-none-eabi"
archive="$toolchain_dir/$name.tar.xz"
curl --fail --location --retry 3 --output "$archive" \
  "https://developer.arm.com/-/media/Files/downloads/gnu/$release/binrel/$name.tar.xz" &&
  printf '%s  %s\n' 62a63b981fe391a9cbad7ef51b17e49aeaa3e7b0d029b36ca1e9c3b2a9b78823 "$archive" |
  sha256sum --strict --check &&
  tar -xJf "$archive" -C "$toolchain_dir" &&
  export PATH="$toolchain_dir/$name/bin:$PATH"
arm-none-eabi-gcc --version
```

The archive SHA-256 is also recorded in the upstream ST Yocto recipe. The runner's Linux packages and host compiler come from Ubuntu and can receive updates within the release. [Arm GNU downloads](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads), [ST toolchain recipe](https://github.com/STMicroelectronics/meta-st-stm32mp/blob/scarthgap/recipes-devtools/gcc-arm-none-eabi/gcc-arm-none-eabi_14.inc)

## Build twice from a committed revision

From a Git checkout containing this guide and the build script:

```bash
set -e
git rev-parse HEAD
results="$(mktemp -d "$HOME/freeiboot-atv2g.XXXXXX")"
python scripts/build-atv2g.py --output "$results/a"
python scripts/build-atv2g.py --output "$results/b"

for replica in a b; do
  (cd "$results/$replica/artifacts" && sha256sum --strict --check SHA256SUMS)
done
diff -u "$results/a/artifacts/SHA256SUMS" "$results/b/artifacts/SHA256SUMS"
printf 'Build results: %s\n' "$results"
```

Each invocation exports the committed revision into a fresh source tree and supplies the full commit to SCons for its embedded version. It builds the ARM ELF before invoking the `aTV2G` alias for the flat image. Uncommitted edits and existing build outputs stay in your original checkout. The source archive includes the tracked host libraries.

Each result contains:

- `artifacts/atv_2g_openiboot` and `artifacts/atv_2g_openiboot.bin` with `SHA256SUMS`.
- `logs/elf-build.log` and `logs/image-build.log` with compiler and linker commands.
- `logs/elf.txt`, `logs/symbols.txt`, `logs/undefined.txt`, and `logs/disassembly.txt`.
- `logs/environment.txt` with the commit and tool versions.

The ELF checks confirm ARM EABI5, a word-aligned entry at `_start`, the target's compile definitions and build string, and the absence of the legacy Linux handoff symbols. The flat image must contain the file-backed bytes from the ELF load segments at their expected addresses. If the image converter fails, the separate ELF and inspection logs remain in the output directory.

## Milestone 1 evidence

The upstream draft PR records the checksums reported from two local builds at `3706916`. The build embeds its Git revision. A different commit or toolchain can produce different bytes even when two builds of that revision match. [Upstream draft PR](https://github.com/FreeiBoot/FreeiBoot/pull/1)

| Artifact | Size | Reported SHA-256 at `3706916` |
| --- | ---: | --- |
| `atv_2g_openiboot` | 360612 bytes | `a28a5946d08fd42277ae18aaf54fbac05e4ae880d3cd9a5a62b9e43e51f052e8` |
| `atv_2g_openiboot.bin` | 299832 bytes | `16d7c79fe1b32c706d54130aecc1c7790ebd49b65364c948d4c73a4651c5bf73` |

GitHub Actions uses two separate Ubuntu runners for the same workflow revision. The comparison job downloads both artifacts, checks each manifest, then rehashes the ELF and flat image independently. For pull requests, the checked-out revision is GitHub's test merge commit. The fork's branch push checks its branch commit directly.

## Development roadmap

1. **Milestone 1 follow-up.** Keep the reproducibility check passing. Review and remove temporary compiler flags one at a time with ARM object and ELF comparison. Add host-side mock input tests for the image converter and storage parsers. See [the complete Milestone 1 review](a4linux-m1-review.md).
2. **Milestone 2.** Document the Apple TV 2G physical RAM map, MIU aliases, exception vectors, stack, heap, DMA areas, and loader segments. Audit initialization and shutdown paths for timer, interrupt controller, UART, caches and MMU. Establish driver ownership and the early diagnostic path.
3. **Milestone 3.** Prepare an ARM kernel, a board device tree and a minimal in-memory initramfs. Test buffer sizing, overlap detection, and the ARM entry register contract offline. Design a dedicated handoff after the physical ranges and shutdown preconditions are established. The legacy handoff stays disabled.
4. **Later milestones.** Establish hardware compatibility under a separately reviewed plan. Display, MCU, networking and persistent storage each need independent driver evidence. Resolve the storage correctness findings before relying on any write path.
