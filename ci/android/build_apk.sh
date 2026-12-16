#!/usr/bin/env bash
# Build the Dust3D Android APK (arm64-v8a) with qmake + androiddeployqt.
#
# Usage: ci/android/build_apk.sh [options]
#   --debug             Build the native code with CONFIG+=debug (default: release)
#   --clean             Remove the build directory first
#   --lib-only          Stop after building libdust3d_<abi>.so (skip APK packaging)
#   --jobs N            Parallel make jobs (default: nproc)
#   -o, --output-dir D  Copy the resulting APK to D/dust3d.apk
#   -h, --help          Show this help
#
# Environment: anything understood by ci/android/env.sh (JAVA_HOME,
# ANDROID_SDK_ROOT, ANDROID_NDK_ROOT, QT_ANDROID, QT_HOST, BUILD_DIR, JOBS...).
# The APK is signed with the Android debug key by default (installable on a
# device with `adb install`). Release signing is intentionally not handled here.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=ci/android/env.sh
source "$SCRIPT_DIR/env.sh"

usage() {
    awk 'NR > 1 { if ($0 !~ /^#/) exit; sub(/^# ?/, ""); print }' "$0"
}

DEBUG=0
CLEAN=0
LIB_ONLY=0
OUTPUT_DIR=""

while [ $# -gt 0 ]; do
    case "$1" in
        --debug) DEBUG=1 ;;
        --clean) CLEAN=1 ;;
        --lib-only|--skip-apk) LIB_ONLY=1 ;;
        --jobs)
            [ $# -ge 2 ] || { echo "ERROR: --jobs needs a value" >&2; exit 2; }
            JOBS="$2"
            shift
            ;;
        --jobs=*) JOBS="${1#*=}" ;;
        -o|--output-dir)
            [ $# -ge 2 ] || { echo "ERROR: $1 needs a value" >&2; exit 2; }
            OUTPUT_DIR="$2"
            shift
            ;;
        --output-dir=*) OUTPUT_DIR="${1#*=}" ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "ERROR: unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
    shift
done

die() {
    echo "ERROR: $*" >&2
    exit 1
}

[ -f "$DUST3D_REPO_ROOT/application/application.pro" ] \
    || die "application/application.pro not found under $DUST3D_REPO_ROOT"

for _var in JAVA_HOME ANDROID_SDK_ROOT ANDROID_NDK_ROOT QT_ANDROID QT_HOST; do
    _val="${!_var:-}"
    if [ -z "$_val" ] || [ ! -d "$_val" ]; then
        die "$_var is not set or does not point to a directory (value: '${_val}'). Run ci/android/install_toolchain.sh or source ci/android/env.sh with the right variables."
    fi
done
[ -x "$JAVA_HOME/bin/java" ] || die "java not found at $JAVA_HOME/bin/java"
[ -d "$ANDROID_NDK_ROOT/toolchains/llvm" ] || die "Android NDK not found at $ANDROID_NDK_ROOT"
[ -d "$QT_ANDROID/lib" ] || die "Qt for Android not found at $QT_ANDROID"
[ -d "$QT_HOST/lib" ] || die "Qt host tools not found at $QT_HOST"

# target_qt.conf points HostPrefix at ../gcc_64 relative to the Qt version dir.
# Make sure that sibling path resolves to the host Qt so the generated Makefile
# finds androiddeployqt/rcc/moc even when QT_HOST lives elsewhere (sandbox).
QT_VERSION_DIR="$(cd "$QT_ANDROID/.." && pwd)"
HOST_SIBLING="$QT_VERSION_DIR/gcc_64"
if [ ! -x "$HOST_SIBLING/bin/qmake6" ] && [ ! -x "$HOST_SIBLING/bin/qmake" ]; then
    [ -w "$QT_VERSION_DIR" ] \
        || die "cannot create host Qt link $HOST_SIBLING (need $QT_HOST/bin/qmake6 there)"
    ln -sfn "$QT_HOST" "$HOST_SIBLING" \
        || die "failed to link $HOST_SIBLING -> $QT_HOST"
fi
QT_HOST="$(cd "$HOST_SIBLING" && pwd -P)"
export QT_HOST

QMAKE="$QT_HOST/bin/qmake6"
[ -x "$QMAKE" ] || QMAKE="$QT_HOST/bin/qmake"
[ -x "$QMAKE" ] || die "qmake not found in $QT_HOST/bin"
[ -x "$QT_HOST/bin/androiddeployqt" ] || die "androiddeployqt not found in $QT_HOST/bin"

# Fail early with a clear message when the host Qt tools cannot start
# (e.g. missing libglib-2.0.so.0 on minimal containers).
if ! "$QMAKE" -v >/dev/null 2>&1; then
    echo "ERROR: '$QMAKE' cannot run. Host Qt tools need system libraries such as libglib-2.0:" >&2
    echo "       install libglib2.0-0t64, or set HOST_SYSROOT_LIB_DIR to a directory containing" >&2
    echo "       libglib-2.0.so.0/libgthread-2.0.so.0 (see ci/android/README.md)." >&2
    LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" ldd "$QMAKE" 2>&1 | grep "not found" >&2 || true
    exit 1
fi

[ "$JOBS" -ge 1 ] 2>/dev/null || die "invalid JOBS value: $JOBS"

if [ "$CLEAN" = "1" ]; then
    case "$BUILD_DIR" in
        ""|"/"|"/tmp"|"/workspace")
            die "refusing to clean suspicious BUILD_DIR: '$BUILD_DIR'"
            ;;
    esac
    echo "== Cleaning $BUILD_DIR"
    rm -rf "$BUILD_DIR"
fi

mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

QMAKE_ARGS=(
    -qtconf "$QT_ANDROID/bin/target_qt.conf"
    -o Makefile
    "$DUST3D_REPO_ROOT/application/application.pro"
)
if [ "$DEBUG" = "1" ]; then
    QMAKE_ARGS+=("CONFIG+=debug" "CONFIG-=release")
else
    QMAKE_ARGS+=("CONFIG+=release" "CONFIG-=debug")
fi

echo "== qmake ($( [ "$DEBUG" = "1" ] && echo debug || echo release ))"
echo "   host Qt:    $QT_HOST"
echo "   target Qt:  $QT_ANDROID"
echo "   build dir:  $BUILD_DIR"
"$QMAKE" "${QMAKE_ARGS[@]}"

echo "== Building native library with $JOBS job(s)"
make -j"$JOBS"

LIB_PATH="$BUILD_DIR/libdust3d_${ANDROID_ABIS}.so"
if [ ! -f "$LIB_PATH" ]; then
    LIB_PATH="$(find "$BUILD_DIR" -maxdepth 1 -name 'libdust3d_*.so' -type f | head -n 1 || true)"
fi
[ -n "$LIB_PATH" ] && [ -f "$LIB_PATH" ] || die "native library not found after make"
echo "== Built $LIB_PATH"

if [ "$LIB_ONLY" = "1" ]; then
    echo "LIB: $LIB_PATH"
    exit 0
fi

echo "== Packaging APK with androiddeployqt (Gradle user home: $GRADLE_USER_HOME)"
# Recreate android-build so changed manifest/res/Java files in application/android
# are always picked up (a stale package source is a common source of confusion).
rm -rf "$BUILD_DIR/android-build"
make INSTALL_ROOT="$BUILD_DIR/android-build" install
# Invoke androiddeployqt directly instead of the Makefile's `apk` target so we
# can pin --android-platform. Otherwise androiddeployqt picks the highest
# installed SDK platform; android-35+ breaks AGP 7.4.1's bundled aapt2.
"$QT_HOST/bin/androiddeployqt" \
    --input "$BUILD_DIR/android-dust3d-deployment-settings.json" \
    --output "$BUILD_DIR/android-build" \
    --apk "$BUILD_DIR/android-build/dust3d.apk" \
    --android-platform "$ANDROID_PLATFORM"

APK_PATH="$BUILD_DIR/android-build/dust3d.apk"
if [ ! -f "$APK_PATH" ]; then
    APK_PATH="$(find "$BUILD_DIR/android-build" -type f -name '*.apk' 2>/dev/null | sort -V | tail -n 1 || true)"
fi
[ -n "$APK_PATH" ] && [ -f "$APK_PATH" ] || die "APK not found under $BUILD_DIR/android-build"

if [ -n "$OUTPUT_DIR" ]; then
    mkdir -p "$OUTPUT_DIR"
    cp -f "$APK_PATH" "$OUTPUT_DIR/dust3d.apk"
    APK_PATH="$OUTPUT_DIR/dust3d.apk"
fi

echo "== APK ready: $APK_PATH ($(du -h "$APK_PATH" | cut -f1))"
if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$APK_PATH"
fi
echo "APK: $APK_PATH"
