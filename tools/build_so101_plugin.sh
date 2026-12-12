#!/usr/bin/env bash
# Build Isaac Capture's SO-101 leader-arm plugin, from the same release the connector and Isaac Lab use.
#
#   tools/build_so101_plugin.sh
#
# Source goes to $SO101_WORKSPACE/IsaacCapture (the home folder without SO101_WORKSPACE).
# Only the plugin is built. The CloudXR runtime bundle in the same source tree is switched off: the
# Python package already contains it, and building it needs a large download and patchelf.
set -euo pipefail

VERSION=1.7.135
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
src="${SO101_WORKSPACE:-$HOME}/IsaacCapture"

cmake="$here/teleop_connector/.venv/bin/cmake"
[ -x "$cmake" ] || cmake="$(command -v cmake || true)"
[ -n "$cmake" ] || { echo "cmake not found: create the connector environment first (see SETUP.md)" >&2; exit 1; }

if [ ! -d "$src/.git" ]; then
    # Large files in the repository are not needed to build the plugin.
    GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 --branch "v$VERSION" https://github.com/NVIDIA/IsaacCapture.git "$src"
fi
tag="$(git -C "$src" describe --tags --exact-match 2>/dev/null || true)"
[ "$tag" = "v$VERSION" ] || { echo "$src is at '${tag:-an untagged commit}', not v$VERSION. Move it away and run again." >&2; exit 1; }

sed -i 's/^add_subdirectory(cloudxr)$/# add_subdirectory(cloudxr)  # off: not needed for the leader plugin/' "$src/src/core/CMakeLists.txt"

configure() {
    "$cmake" -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release \
        -DBUILD_VIZ=OFF -DBUILD_PYTHON_BINDINGS=OFF -DBUILD_TESTING=OFF -DBUILD_EXAMPLES=OFF \
        -DENABLE_CLANG_FORMAT_CHECK=OFF -DPATCHELF_EXECUTABLE=/bin/true
}

# Without X11 headers (libx11-dev) the OpenXR loader stops at configure, although only its sample
# programs use them. On such a machine, relax that one check in the downloaded copy.
openxr="$src/build/_deps/openxr-sdk-src/src"
presentation="$openxr/cmake/presentation.cmake"
if ! configure; then
    [ -f "$presentation" ] && [ ! -f /usr/include/X11/Xlib.h ] || exit 1
    echo "no X11 headers: skipping the OpenXR loader's window-system check"
    sed -i 's/^\([[:space:]]*\)FATAL_ERROR$/\1STATUS/' "$presentation"
    sed -i 's/^\([[:space:]]*\)add_definitions(-DXR_USE_PLATFORM_XLIB)$/\1# no X11 headers here/' "$openxr/CMakeLists.txt"
    configure
fi
"$cmake" --build "$src/build" --target so101_leader_plugin -j "$(nproc)"

plugin="$src/build/src/plugins/so101_leader/so101_leader_plugin"
[ -x "$plugin" ] || { echo "build finished but $plugin is missing" >&2; exit 1; }
echo "built: $plugin"
