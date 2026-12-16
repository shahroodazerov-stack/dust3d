#!/usr/bin/env bash
# Shared environment for the Dust3D Android build.
#
# Usage:
#   source ci/android/env.sh
#
# Every variable can be overridden by exporting it before sourcing this file.
# The script auto-detects both the self-contained layout created by
# ci/android/install_toolchain.sh (under $TOOLCHAIN_DIR) and the pre-provisioned
# sandbox layout under /tmp/toolchain, /tmp/QtAndroid and /tmp/QtHost.

if [ -n "${BASH_SOURCE[0]:-}" ]; then
    _dust3d_ci_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
else
    _dust3d_ci_dir="$(cd "$(dirname "$0")" && pwd)"
fi
DUST3D_REPO_ROOT="${DUST3D_REPO_ROOT:-$(cd "$_dust3d_ci_dir/../.." && pwd)}"

: "${TOOLCHAIN_DIR:=/tmp/dust3d-toolchain}"

# --- JDK 17 -----------------------------------------------------------------
if [ -z "${JAVA_HOME:-}" ]; then
    for _p in "$TOOLCHAIN_DIR/jdk17" "/tmp/toolchain/jdk17"; do
        if [ -x "$_p/bin/java" ]; then
            JAVA_HOME="$_p"
            break
        fi
    done
fi

# --- Android SDK + NDK ------------------------------------------------------
if [ -z "${ANDROID_SDK_ROOT:-}" ]; then
    for _p in "$TOOLCHAIN_DIR/sdk" "/tmp/toolchain/sdk"; do
        if [ -d "$_p/platforms" ]; then
            ANDROID_SDK_ROOT="$_p"
            break
        fi
    done
fi
if [ -n "${ANDROID_SDK_ROOT:-}" ] && [ -z "${ANDROID_HOME:-}" ]; then
    ANDROID_HOME="$ANDROID_SDK_ROOT"
fi
if [ -z "${ANDROID_NDK_ROOT:-}" ] && [ -n "${ANDROID_SDK_ROOT:-}" ]; then
    for _p in "$ANDROID_SDK_ROOT/ndk/26.1.10909125" "$ANDROID_SDK_ROOT/ndk"/*; do
        if [ -d "$_p/toolchains/llvm" ]; then
            ANDROID_NDK_ROOT="$_p"
            break
        fi
    done
fi
: "${ANDROID_BUILD_TOOLS_REVISION:=35.0.0}"
: "${ANDROID_ABIS:=arm64-v8a}"
# Compile platform passed to androiddeployqt. Android 34 is the newest SDK
# platform that the Qt 6.7.3 Android Gradle Plugin 7.4.1 toolchain can parse
# (its bundled aapt2 fails on android-35's resources.arsc).
: "${ANDROID_PLATFORM:=android-34}"

# --- Qt 6.7.3 (Android target + host tools) ---------------------------------
if [ -z "${QT_ANDROID:-}" ]; then
    for _p in "$TOOLCHAIN_DIR/Qt/6.7.3/android_arm64_v8a" "/tmp/QtAndroid/6.7.3/android_arm64_v8a"; do
        if [ -d "$_p/lib" ]; then
            QT_ANDROID="$_p"
            break
        fi
    done
fi
if [ -z "${QT_HOST:-}" ]; then
    for _p in "$TOOLCHAIN_DIR/Qt/6.7.3/gcc_64" "/tmp/QtHost/6.7.3/gcc_64" \
              "$(dirname "${QT_ANDROID:-/nonexistent}")/gcc_64" "/tmp/QtAndroid/6.7.3/gcc_64"; do
        if [ -x "$_p/bin/qmake6" ] || [ -x "$_p/bin/qmake" ]; then
            QT_HOST="$_p"
            break
        fi
    done
fi

# --- Build directory and Gradle cache ---------------------------------------
: "${BUILD_DIR:=/tmp/dust3d-android-build}"
: "${JOBS:=$( (command -v nproc >/dev/null 2>&1 && nproc) || echo 2 )}"
# Keep the large Gradle distribution/caches outside the repository and $HOME.
: "${GRADLE_USER_HOME:=$BUILD_DIR/.gradle-home}"

# --- Host shared libraries for the Qt host tools ----------------------------
# The Qt host binaries are built on RHEL and need glib even on minimal
# containers. A private sysroot of extracted .deb libraries can be supplied
# through HOST_SYSROOT_LIB_DIR or placed in the conventional locations below.
_host_lib_paths=""
if [ -n "${HOST_SYSROOT_LIB_DIR:-}" ] && [ -d "$HOST_SYSROOT_LIB_DIR" ]; then
    _host_lib_paths="$HOST_SYSROOT_LIB_DIR"
fi
for _p in "/tmp/toolchain/sysroot/usr/lib/x86_64-linux-gnu" \
          "$TOOLCHAIN_DIR/sysroot/usr/lib/x86_64-linux-gnu"; do
    case ":$_host_lib_paths:" in
        *":$_p:"*) ;;
        *)
            if [ -d "$_p" ]; then
                _host_lib_paths="${_host_lib_paths:+$_host_lib_paths:}$_p"
            fi
            ;;
    esac
done
if [ -n "${QT_HOST:-}" ] && [ -d "$QT_HOST/lib" ]; then
    case ":$_host_lib_paths:" in
        *":$QT_HOST/lib:"*) ;;
        *) _host_lib_paths="${_host_lib_paths:+$_host_lib_paths:}$QT_HOST/lib" ;;
    esac
fi
if [ -n "$_host_lib_paths" ]; then
    LD_LIBRARY_PATH="$_host_lib_paths${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

# --- PATH -------------------------------------------------------------------
if [ -n "${JAVA_HOME:-}" ] && [ -d "$JAVA_HOME/bin" ]; then
    case ":$PATH:" in
        *":$JAVA_HOME/bin:"*) ;;
        *) PATH="$JAVA_HOME/bin:$PATH" ;;
    esac
fi

export DUST3D_REPO_ROOT TOOLCHAIN_DIR
export JAVA_HOME ANDROID_SDK_ROOT ANDROID_HOME ANDROID_NDK_ROOT
export ANDROID_BUILD_TOOLS_REVISION ANDROID_ABIS ANDROID_PLATFORM
export QT_ANDROID QT_HOST
export BUILD_DIR JOBS GRADLE_USER_HOME
export LD_LIBRARY_PATH PATH

unset _dust3d_ci_dir _p _host_lib_paths
