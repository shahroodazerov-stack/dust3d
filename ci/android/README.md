# Dust3D Android build

Dust3D ports to Android with Qt 6.7.3 (Qt for Android) as a single shared
library per ABI, packaged by `androiddeployqt`. The app targets
**arm64-v8a**, with **minSdk 23** and **targetSdk 34** (Qt 6.7 defaults).

Everything is driven by scripts in this directory:

| File | Purpose |
| --- | --- |
| `env.sh` | Shared environment (auto-detects the toolchain, `ANDROID_PLATFORM=android-34`) |
| `install_toolchain.sh` | Provisions JDK 17, Android SDK/NDK and Qt 6.7.3 (host + Android) |
| `build_apk.sh` | Out-of-tree qmake build + `make apk` (androiddeployqt + Gradle) |

## Quick start (fresh machine or CI)

```sh
bash ci/android/install_toolchain.sh          # ~3 GB download, one time
export TOOLCHAIN_DIR=/tmp/dust3d-toolchain    # default
bash ci/android/build_apk.sh --output-dir dist/android
```

The APK is written to `dist/android/dust3d.apk`. It is signed with the Android
debug key, so `adb install dist/android/dust3d.apk` works on a device with USB
debugging enabled.

## How the build works

1. `env.sh` locates the toolchain. It understands the self-contained layout
   created by `install_toolchain.sh`:

   ```
   $TOOLCHAIN_DIR/jdk17
   $TOOLCHAIN_DIR/sdk/{platforms, build-tools, ndk}...
   $TOOLCHAIN_DIR/Qt/6.7.3/gcc_64              # host tools (qmake6, moc, rcc, androiddeployqt)
   $TOOLCHAIN_DIR/Qt/6.7.3/android_arm64_v8a   # target Qt libs + headers
   ```

   and the pre-provisioned sandbox layout (`/tmp/toolchain`, `/tmp/QtAndroid`,
   `/tmp/QtHost`). Every variable (`JAVA_HOME`, `ANDROID_SDK_ROOT`,
   `ANDROID_NDK_ROOT`, `QT_ANDROID`, `QT_HOST`, `BUILD_DIR`, `JOBS`,
   `GRADLE_USER_HOME`, ...) can be overridden from the environment.

2. `build_apk.sh` runs qmake out of tree:

   ```sh
   qmake6 -qtconf <QT_ANDROID>/bin/target_qt.conf -o Makefile application/application.pro
   make -j$JOBS
   make INSTALL_ROOT=$BUILD_DIR/android-build install
   androiddeployqt --input android-dust3d-deployment-settings.json \
       --output android-build --apk android-build/dust3d.apk \
       --android-platform android-34
   ```

   qmake generates `libdust3d_arm64-v8a.so` (the Qt entry point lives in the
   Qt Android jar) and `android-dust3d-deployment-settings.json`. The install
   target copies the library into `android-build/libs/arm64-v8a/` and
   `androiddeployqt` merges `application/android/` (manifest, icon, resources,
   Java sources) with Qt's Android template, runs Gradle, and produces
   `android-build/dust3d.apk`.

   The script calls `androiddeployqt` directly (not the Makefile's `apk`
   target) so it can pass `--android-platform android-34`. Without it,
   androiddeployqt picks the highest installed SDK platform, and the Android
   Gradle Plugin 7.4.1 bundled with the Qt 6.7.3 template fails on android-35+
   with `aapt2 ... RES_TABLE_TYPE_TYPE entry offsets overlap actual entry data`.
   `android-build/` is recreated on every packaging run so manifest, resource
   and Java changes in `application/android/` are always picked up.

   Qt 6.7.3 ships a Gradle 8.3 wrapper
   (`$QT_ANDROID/src/3rdparty/gradle`), so Gradle itself does not need to be
   installed. The first packaging run downloads Gradle 8.3 and the Android
   Gradle Plugin into `GRADLE_USER_HOME` (defaults to `$BUILD_DIR/.gradle-home`
   so the repository and `$HOME` stay clean).

3. `application/application.pro` sets the Android specifics in an `android { }`
   block: `ANDROID_ABIS = arm64-v8a`, `ANDROID_PACKAGE_SOURCE_DIR = android`,
   `ANDROID_MIN_SDK_VERSION = 23`, version name `1.1.7`, version code `10107`.
   Target SDK stays at Qt 6.7.3's default (34); the compile SDK platform is
   pinned to `android-34` by `build_apk.sh`.

## Requirements on the host

- Linux x86_64, Ubuntu 24.04 recommended (GitHub `ubuntu-24.04` runner works).
- `bash`, `curl`, `unzip`, `tar`, `python3`, `make`, and a C++ toolchain is
  **not** needed on the host for Android (the NDK clang cross-compiles).
- qmake host tools and `androiddeployqt` from the Qt 6.7.3 desktop kit.
- The Qt host binaries are built on RHEL and need `libglib-2.0.so.0` and
  `libgthread-2.0.so.0`. Normal desktop distributions have them. On a minimal
  container without glib:

  ```sh
  # either install system packages (preferred)
  sudo apt-get install -y libglib2.0-0t64
  # or point env.sh at a private sysroot of extracted .deb libraries
  export HOST_SYSROOT_LIB_DIR=/tmp/toolchain/sysroot/usr/lib/x86_64-linux-gnu
  ```

  `env.sh` automatically adds `/tmp/toolchain/sysroot/usr/lib/x86_64-linux-gnu`
  and `$TOOLCHAIN_DIR/sysroot/usr/lib/x86_64-linux-gnu` when present.

## Sandbox toolchain (this repository's cloud VM)

The sandbox already has everything under `/tmp` (not in git, not durable
across restarts):

| Variable | Value |
| --- | --- |
| `JAVA_HOME` | `/tmp/toolchain/jdk17` |
| `ANDROID_SDK_ROOT` | `/tmp/toolchain/sdk` |
| `ANDROID_NDK_ROOT` | `/tmp/toolchain/sdk/ndk/26.1.10909125` |
| `ANDROID_BUILD_TOOLS_REVISION` | `35.0.0` |
| `QT_ANDROID` | `/tmp/QtAndroid/6.7.3/android_arm64_v8a` |
| `QT_HOST` | `/tmp/QtHost/6.7.3/gcc_64` |
| `LD_LIBRARY_PATH` | `/tmp/toolchain/sysroot/usr/lib/x86_64-linux-gnu:/tmp/QtHost/6.7.3/gcc_64/lib` |

`target_qt.conf` expects host tools at `<QT_ANDROID>/../gcc_64`. The sandbox
has a symlink `/tmp/QtAndroid/6.7.3/gcc_64 -> /tmp/QtHost/6.7.3/gcc_64`;
`build_apk.sh` creates that link automatically if it is missing.

## Options

```
ci/android/build_apk.sh [--debug] [--clean] [--lib-only] [--jobs N] [-o DIR]
```

- default: release native code, debug-signed APK (installable).
- `--debug`: `CONFIG+=debug CONFIG-=release` native build.
- `--clean`: delete `BUILD_DIR` before configuring.
- `--lib-only`: stop after `make` (no Gradle/APK step).
- `-o DIR` / `--output-dir DIR`: copy the APK to `DIR/dust3d.apk`.

Release-signed APKs for a store are out of scope of this script: pass
`--release --sign <keystore> <alias> --storepass <password>` to
`androiddeployqt` manually, or add a signing step in CI with repository secrets.

## Troubleshooting

- **`libglib-2.0.so.0: cannot open shared object file`** when running qmake or
  androiddeployqt: see "Requirements on the host" above.
- **`qmake: ... target_qt.conf: No such file or directory`**: `QT_ANDROID` must
  point at `<qt>/6.7.3/android_arm64_v8a` (not the host kit).
- **`SDK location not found` / Gradle fails**: check `ANDROID_SDK_ROOT`,
  `ANDROID_HOME` and that SDK licenses were accepted (rerun
  `install_toolchain.sh`). `ANDROID_BUILD_TOOLS_REVISION` must match an
  installed `build-tools/<version>`.
- **Gradle out of memory**: the Qt template sets `-Xmx2500m`. Build with
  `JOBS=1` on small machines to avoid running Gradle while clang is linking.
- **`aapt2 ... entry offsets overlap actual entry data` / android-35**: the
  Qt 6.7.3 Gradle template (AGP 7.4.1) cannot compile against SDK platform 35.
  Use `build_apk.sh` (it pins `--android-platform android-34`). If you invoke
  `make apk` or `androiddeployqt` manually, pass `--android-platform android-34`
  or keep only `platforms;android-34` in the SDK.
- **Stale Android package**: `build_apk.sh` deletes and regenerates
  `$BUILD_DIR/android-build` on each packaging run. For manual
  `androiddeployqt` runs, remove `android-build` after changing
  `application/android/` files (or run with `--clean`).
