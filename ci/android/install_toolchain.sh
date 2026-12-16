#!/usr/bin/env bash
# Provision a self-contained toolchain for the Dust3D Android build.
#
# Installs (under TOOLCHAIN_DIR, default /tmp/dust3d-toolchain):
#   jdk17/                          Adoptium Temurin JDK 17 (skipped if JAVA_HOME is valid)
#   sdk/                            Android SDK cmdline-tools, platform-tools,
#                                   platforms;android-34 (compile/target SDK 34),
#                                   build-tools;35.0.0, ndk;26.1.10909125
#   Qt/6.7.3/gcc_64/                Qt 6.7.3 host tools (qtbase, qtsvg, icu)
#   Qt/6.7.3/android_arm64_v8a/     Qt 6.7.3 for Android arm64-v8a (+ qtmultimedia)
#
# Designed for Ubuntu 24.04 x86_64 (local containers and GitHub runners).
# Idempotent: existing components are kept. Override versions/paths via env:
#   TOOLCHAIN_DIR QT_VERSION ANDROID_PLATFORM (android-34)
#   ANDROID_BUILD_TOOLS_VERSION ANDROID_NDK_VERSION CMDLINE_TOOLS_URL JDK_URL
#
# After it finishes, source ci/android/env.sh and run ci/android/build_apk.sh.

set -euo pipefail

: "${TOOLCHAIN_DIR:=/tmp/dust3d-toolchain}"
: "${QT_VERSION:=6.7.3}"
# Compile platform: android-34 only. androiddeployqt otherwise selects the
# highest installed platform, and the Android Gradle Plugin 7.4.1 bundled with
# the Qt 6.7.3 template cannot parse android-35's resources.arsc (aapt2 error:
# "RES_TABLE_TYPE_TYPE entry offsets overlap actual entry data").
: "${ANDROID_PLATFORM:=android-34}"
: "${ANDROID_BUILD_TOOLS_VERSION:=35.0.0}"
: "${ANDROID_NDK_VERSION:=26.1.10909125}"
: "${CMDLINE_TOOLS_URL:=https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip}"
: "${JDK_URL:=https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jdk/hotspot/normal/eclipse}"

log() { echo "[install_toolchain] $*"; }
die() { echo "[install_toolchain] ERROR: $*" >&2; exit 1; }

for _cmd in curl unzip tar python3; do
    command -v "$_cmd" >/dev/null 2>&1 || die "required command not found: $_cmd"
done

mkdir -p "$TOOLCHAIN_DIR"
DL_DIR="$TOOLCHAIN_DIR/downloads"
mkdir -p "$DL_DIR"

# ---------------------------------------------------------------------------
# 1. JDK 17
# ---------------------------------------------------------------------------
if [ -x "${JAVA_HOME:-/nonexistent}/bin/java" ] && "${JAVA_HOME}/bin/java" -version 2>&1 | grep -q '"17\.'; then
    log "Using existing JDK 17 at $JAVA_HOME"
elif [ -x "$TOOLCHAIN_DIR/jdk17/bin/java" ]; then
    log "JDK 17 already installed at $TOOLCHAIN_DIR/jdk17"
else
    log "Downloading JDK 17 from $JDK_URL"
    curl -fL --retry 3 -o "$DL_DIR/jdk17.tar.gz" "$JDK_URL"
    rm -rf "$TOOLCHAIN_DIR"/jdk-17*
    tar -xzf "$DL_DIR/jdk17.tar.gz" -C "$TOOLCHAIN_DIR"
    _jdk_dir="$(find "$TOOLCHAIN_DIR" -maxdepth 1 -type d -name 'jdk-17*' | head -n 1)"
    [ -n "$_jdk_dir" ] || die "JDK archive did not contain a jdk-17* directory"
    ln -sfn "$_jdk_dir" "$TOOLCHAIN_DIR/jdk17"
    rm -f "$DL_DIR/jdk17.tar.gz"
    log "JDK 17 ready at $TOOLCHAIN_DIR/jdk17"
fi
if [ -x "${JAVA_HOME:-/nonexistent}/bin/java" ] && "${JAVA_HOME}/bin/java" -version 2>&1 | grep -q '"17\.'; then
    JDK_HOME="$JAVA_HOME"
else
    JDK_HOME="$TOOLCHAIN_DIR/jdk17"
fi
export JAVA_HOME="$JDK_HOME"
export PATH="$JAVA_HOME/bin:$PATH"

# ---------------------------------------------------------------------------
# 2. Android SDK + NDK
# ---------------------------------------------------------------------------
SDK_DIR="$TOOLCHAIN_DIR/sdk"
SDKMANAGER="$SDK_DIR/cmdline-tools/latest/bin/sdkmanager"
if [ ! -x "$SDKMANAGER" ]; then
    log "Downloading Android command line tools"
    curl -fL --retry 3 -o "$DL_DIR/cmdline-tools.zip" "$CMDLINE_TOOLS_URL"
    rm -rf "$DL_DIR/cmdline-tools-unpack" "$SDK_DIR/cmdline-tools/latest"
    mkdir -p "$DL_DIR/cmdline-tools-unpack" "$SDK_DIR/cmdline-tools"
    unzip -q "$DL_DIR/cmdline-tools.zip" -d "$DL_DIR/cmdline-tools-unpack"
    mv "$DL_DIR/cmdline-tools-unpack/cmdline-tools" "$SDK_DIR/cmdline-tools/latest"
    rm -rf "$DL_DIR/cmdline-tools-unpack" "$DL_DIR/cmdline-tools.zip"
fi
[ -x "$SDKMANAGER" ] || die "sdkmanager not found at $SDKMANAGER"

log "Accepting Android SDK licenses"
( yes || true ) | "$SDKMANAGER" --sdk_root="$SDK_DIR" --licenses >/dev/null 2>&1 || true

_need_sdk_pkgs=()
[ -d "$SDK_DIR/platform-tools" ] || _need_sdk_pkgs+=("platform-tools")
[ -d "$SDK_DIR/platforms/$ANDROID_PLATFORM" ] || _need_sdk_pkgs+=("platforms;$ANDROID_PLATFORM")
[ -d "$SDK_DIR/build-tools/$ANDROID_BUILD_TOOLS_VERSION" ] || _need_sdk_pkgs+=("build-tools;$ANDROID_BUILD_TOOLS_VERSION")
[ -d "$SDK_DIR/ndk/$ANDROID_NDK_VERSION" ] || _need_sdk_pkgs+=("ndk;$ANDROID_NDK_VERSION")
if [ "${#_need_sdk_pkgs[@]}" -gt 0 ]; then
    log "Installing SDK packages: ${_need_sdk_pkgs[*]}"
    "$SDKMANAGER" --sdk_root="$SDK_DIR" "${_need_sdk_pkgs[@]}"
else
    log "Android SDK packages already present"
fi
[ -d "$SDK_DIR/ndk/$ANDROID_NDK_VERSION" ] || die "NDK $ANDROID_NDK_VERSION missing after install"
if [ -d "$SDK_DIR/platforms/android-35" ] || [ -d "$SDK_DIR/platforms/android-36" ]; then
    log "NOTE: newer SDK platforms are installed; build_apk.sh pins --android-platform $ANDROID_PLATFORM, so they are ignored."
fi
log "Android SDK ready at $SDK_DIR"

# ---------------------------------------------------------------------------
# 3. Qt 6.7.3 host tools + Android arm64-v8a target
# ---------------------------------------------------------------------------
QT_BASE_DIR="$TOOLCHAIN_DIR/Qt"
QT_HOST_DIR="$QT_BASE_DIR/$QT_VERSION/gcc_64"
QT_ANDROID_DIR="$QT_BASE_DIR/$QT_VERSION/android_arm64_v8a"

if [ ! -x "$QT_HOST_DIR/bin/qmake6" ] || [ ! -d "$QT_ANDROID_DIR/lib" ]; then
    AQT="$TOOLCHAIN_DIR/aqt-venv/bin/aqt"
    if [ ! -x "$AQT" ]; then
        log "Setting up aqtinstall in $TOOLCHAIN_DIR/aqt-venv"
        python3 -m venv "$TOOLCHAIN_DIR/aqt-venv"
        "$TOOLCHAIN_DIR/aqt-venv/bin/pip" install --quiet --upgrade pip
        "$TOOLCHAIN_DIR/aqt-venv/bin/pip" install --quiet aqtinstall
    fi
    # Install both kits into the same Qt base dir; aqt lays out
    # <base>/<version>/gcc_64 and <base>/<version>/android_arm64_v8a, which is
    # exactly the layout target_qt.conf expects (HostPrefix=../../gcc_64).
    if [ ! -x "$QT_HOST_DIR/bin/qmake6" ]; then
        log "Installing Qt $QT_VERSION host tools (qtbase, qtsvg, icu)"
        "$AQT" install-qt linux desktop "$QT_VERSION" linux_gcc_64 \
            -O "$QT_BASE_DIR" --archives qtbase qtsvg icu
    fi
    if [ ! -d "$QT_ANDROID_DIR/lib" ]; then
        log "Installing Qt $QT_VERSION for Android arm64-v8a (+ qtmultimedia)"
        "$AQT" install-qt linux android "$QT_VERSION" android_arm64_v8a \
            -O "$QT_BASE_DIR" -m qtmultimedia
    fi
else
    log "Qt $QT_VERSION already installed under $QT_BASE_DIR"
fi
[ -x "$QT_HOST_DIR/bin/qmake6" ] || [ -x "$QT_HOST_DIR/bin/qmake" ] || die "Qt host qmake missing"
[ -d "$QT_ANDROID_DIR/lib" ] || die "Qt Android libs missing"

# Quick sanity check of the host tools (glib is a common missing library on
# minimal containers; see ci/android/README.md).
if ! "$QT_HOST_DIR/bin/qmake6" -v >/dev/null 2>&1; then
    echo "[install_toolchain] WARNING: qmake6 cannot start; missing host libraries:" >&2
    ldd "$QT_HOST_DIR/bin/qmake6" 2>&1 | grep 'not found' >&2 || true
    echo "[install_toolchain] On Ubuntu run: sudo apt-get install -y libglib2.0-0t64" >&2
fi

cat <<EOF

Toolchain ready under $TOOLCHAIN_DIR

  export TOOLCHAIN_DIR="$TOOLCHAIN_DIR"
  source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"
  bash "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/build_apk.sh"

EOF
