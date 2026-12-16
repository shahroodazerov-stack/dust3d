# AGENTS.md — Dust3D Android Autonomous Software Factory

## Mission

Port **Dust3D 1.1.7** from desktop (Qt 6 Widgets + OpenGL) to Android (`arm64-v8a`,
Qt 6.7.3 for Android, OpenGL ES 3.0) **fully as-is, with no compromises**.
Every desktop feature keeps working on Android through a touch, Storage Access
Framework, or platform-appropriate mechanism. No feature is removed or silently
degraded. The desktop builds must not regress.

The feature contract is [docs/FEATURE_PARITY.md](docs/FEATURE_PARITY.md). The
engineering design is [docs/ANDROID_PORT.md](docs/ANDROID_PORT.md). Live state is
[docs/FACTORY_STATUS.md](docs/FACTORY_STATUS.md).

## What is in this repository

| Path | Contents |
| --- | --- |
| `application/sources/` | Qt Widgets UI, OpenGL viewports, document/export logic (157 files) |
| `application/shaders/` | Desktop GLSL (`*.vert/.frag`, `*_core.*`), WASM (`*_wasm.*`), Android GLSL ES 3.00 (`*_es.*`) |
| `application/android/` | Android package source (`AndroidManifest.xml`, `res/`, Java activity, icons/splash) |
| `application/application.pro` | qmake project (desktop + `android { }` block) |
| `dust3d/` | Portable C++17 core: mesh generation, rig, UV, animation catalog |
| `ci/android/` | `env.sh`, `install_toolchain.sh`, `build_apk.sh` (qmake + androiddeployqt + Gradle) |
| `.github/workflows/android.yml` | CI: toolchain install, APK build, APK verification, artifact upload |
| `tools/factory/` | `verify_apk.py` (APK static verification), `check_parity.py` (source/parity gates) |
| `docs/` | Port design, feature parity matrix, factory status board |
| `Makefile` | One-line entry points for the factory gates |

## Android port architecture (short)

- **Build**: qmake from host Qt 6.7.3 with the Android 6.7.3 kit (`-qtconf
  target_qt.conf`), one shared library `libdust3d_arm64-v8a.so`; `androiddeployqt`
  + Gradle produce the APK. Package `org.dust3d.app`, activity
  `org.dust3d.app.Dust3DActivity`, minSdk 23, targetSdk 34.
- **Rendering**: On Android `main.cc` requests a `QSurfaceFormat` of type
  `OpenGLES` 3.0 (no core profile). Every OpenGL program loads the matching
  `*_es.vert/*_es.frag` pair when the current context is OpenGL ES. Desktop keeps
  the GLSL 330 core and legacy 110 paths unchanged.
- **Input**: `TouchGestureHelper` turns raw `QTouchEvent`s into single-finger
  mouse-like input plus two-finger pan/pinch/twist and long-press context menus.
  Mouse/keyboard paths are untouched. Mapping table in `docs/ANDROID_PORT.md`.
- **Storage**: `AndroidPlatformBridge` wraps `QFileDialog` (Android native SAF
  picker returning `content://` URIs, handled by Qt's Android content file
  engine) and provides content-aware read/write/copy/image helpers plus
  app-private staging directories. No storage permissions are declared.
- **Lifecycle/packaging**: `Dust3DActivity` sets the dark theme, sticky immersive
  fullscreen, and `FLAG_KEEP_SCREEN_ON`; Qt receives the Back key (including
  via `onBackPressed` re-dispatch on Android 13+) and keeps its unsaved-changes
  prompt. Right-side docks start hidden on <600 dp screens. Icons, splash, and styles are generated into
  `application/android/res/`.

## Toolchain and environment

`ci/android/env.sh` auto-detects the toolchain. Every variable can be overridden.

| Variable | Sandbox default | Notes |
| --- | --- | --- |
| `JAVA_HOME` | `/tmp/toolchain/jdk17` | Temurin JDK 17 |
| `ANDROID_SDK_ROOT` | `/tmp/toolchain/sdk` | platform android-34/35, build-tools 35.0.0 |
| `ANDROID_NDK_ROOT` | `/tmp/toolchain/sdk/ndk/26.1.10909125` | NDK r26b |
| `QT_ANDROID` | `/tmp/QtAndroid/6.7.3/android_arm64_v8a` | target Qt libs + headers |
| `QT_HOST` | `/tmp/QtHost/6.7.3/gcc_64` | host qmake6, moc, rcc, androiddeployqt |
| `BUILD_DIR` | `/tmp/dust3d-android-build` | out-of-tree build, APK at `android-build/dust3d.apk` |
| `ANDROID_PLATFORM` | `android-34` | android-35+ breaks AGP 7.4.1's bundled aapt2 |
| `HOST_SYSROOT_LIB_DIR` | `/tmp/toolchain/sysroot/usr/lib/x86_64-linux-gnu` | `libglib-2.0.so.0` etc. for host Qt tools |

`ci/android/install_toolchain.sh` provisions the same layout under
`$TOOLCHAIN_DIR` on a fresh machine or CI runner. Never put toolchains, build
outputs, Gradle caches, or APKs inside the repository.

## Build and verify commands

```sh
# 1. Build the native library + APK (release, arm64-v8a, debug-signed)
bash ci/android/build_apk.sh --output-dir dist/android     # or: make android-apk

# 2. Static APK verification (manifest, badging, libs, ELF, signature)
python3 tools/factory/verify_apk.py \
  --apk dist/android/dust3d.apk \
  --sdk /tmp/toolchain/sdk \
  --apk-signer /tmp/toolchain/sdk/build-tools/35.0.0/apksigner

# 3. Source/parity static checks
python3 tools/factory/check_parity.py                      # or: make factory-check

# 4. Everything
make factory-verify
```

Useful shorter loops while developing:

- Configure + native library only: `bash ci/android/build_apk.sh --lib-only`
- Clean + rebuild: `bash ci/android/build_apk.sh --clean --output-dir dist/android`
- `make -n android-apk` to inspect commands without running them.

Host Qt tools need `LD_LIBRARY_PATH` to include `HOST_SYSROOT_LIB_DIR` on minimal
containers; `ci/android/env.sh` and `build_apk.sh` handle this. Do not run
Gradle/`make apk` in parallel with another full build on the 2-core sandbox.

## Autonomous software factory loop

The factory is a closed loop of six parallel workstreams plus a lead integrator.

| Workstream | Owns | Deliverable |
| --- | --- | --- |
| `gles-renderer` | `application/shaders/**`, `*opengl_program.*`, `main.cc`, `model_offscreen_render.*`, `resources.qrc` | GLSL ES 3.00 shader sets + GLES surface format + ES program selection |
| `touch-gestures` | view widgets (`model_widget`, `scene_widget`, `world_widget`, `skeleton_graphics_widget`, `preview_grid_view`, `component_preview_grid_widget`, …), `touch_gesture_helper.h` | Touch gesture layer with desktop parity |
| `android-platform` | `android_platform_bridge.*`, `document_window.*`, `document.cc`, `document_saver.*`, panels' file/audio paths | SAF storage, paths, audio, platform helpers |
| `android-package` | `application/android/**` except the bridge Java file | Manifest, activity, icons, splash, themes |
| `android-build` | `application/application.pro`, `ci/android/**`, `.github/workflows/android.yml` | Reproducible APK build + CI |
| `factory-qa` | `AGENTS.md`, `docs/**`, `tools/factory/**`, `Makefile` | Factory loop, parity contract, APK + source verification |
| `lead` | Integration, final build, commits, pushes, conflict resolution | Green APK + verified parity |

### Loop steps

1. **Pick**: take the next open row in `docs/FACTORY_STATUS.md` /
   `docs/FEATURE_PARITY.md` (or a failing gate).
2. **Plan**: identify the exact files you own; if the fix needs a sibling's file,
   write the requested change into your report instead of editing it.
3. **Implement**: smallest correct change; follow `.clang-format` (4-space
   indent, attached braces); default to runtime detection or `#if
   defined(Q_OS_ANDROID)` so desktop behavior is byte-for-byte unchanged.
4. **Verify** (see gates below). Update the status board and parity rows.
5. **Commit** with a conventional message (below). Never commit a red state.
6. **Push** the chat branch and continue with the next item.

### Quality gates

| Gate | Command | When required |
| --- | --- | --- |
| G1 configure | `qmake` via `ci/android/build_apk.sh --lib-only` | every native change |
| G2 native compile | `bash ci/android/build_apk.sh --lib-only` | every `application/` or `dust3d/` change |
| G3 APK package | `bash ci/android/build_apk.sh --output-dir dist/android` | packaging, manifest, Java, resource changes |
| G4 APK verify | `python3 tools/factory/verify_apk.py --apk dist/android/dust3d.apk --sdk ...` | every APK |
| G5 parity check | `python3 tools/factory/check_parity.py` | every port change |
| G6 shader validation | `glslangValidator -S vert|frag <file>` for every `*_es.*` | every shader change |
| G7 desktop build | existing `release.yml` / `development.yml` workflows | shared code or shader changes (runs in GitHub CI, not in this sandbox) |
| G8 device smoke | checklist in `docs/ANDROID_PORT.md` §QA | release readiness on real hardware/emulator |

Gates G1–G6 run in this sandbox. A full build on 2 cores takes minutes; do not
run two heavy builds at once. Nothing in this sandbox replaces a real-device
run: any behavior only observable on Android must be recorded in the parity
matrix as **Device check required**, never as verified.

### Commit style

```
android(<area>): <imperative summary>

<one or two sentences on why>
```

Areas: `gles`, `input`, `platform`, `package`, `build`, `factory`, `docs`.
One logical change per commit. Do not commit generated build artifacts, APKs,
toolchains, or `a qtinstall.log`-style download logs.

## Definition of done (port complete)

- [ ] `bash ci/android/build_apk.sh --output-dir dist/android` produces an APK
      from a clean tree.
- [ ] `verify_apk.py` passes with zero FAIL and with signature verified.
- [ ] `check_parity.py` passes with zero FAIL.
- [ ] Every row in `docs/FEATURE_PARITY.md` is **Implemented / Verified** or
      **Device check required** with an explicit Android mechanism; no row is
      **Open**.
- [ ] Every `*_es` shader passes `glslangValidator`; no desktop-only GL call
      remains reachable on GLES.
- [ ] No blanket Android permissions; SAF pickers cover open/save/import/export.
- [ ] Desktop CI (`development.yml`, `release.yml`) still builds unchanged.
- [ ] `docs/FACTORY_STATUS.md` shows all workstreams green and the remaining
      device checks listed.

## Coding rules

- Keep the desktop code paths unchanged unless the change is shared and safe;
  guard Android-only behavior with `Q_OS_ANDROID` or runtime GLES detection.
- No new third-party dependencies unless unavoidable and approved; the port
  uses only Qt 6.7.3 modules already linked (`Core`, `Gui`, `Widgets`,
  `OpenGL`, `OpenGLWidgets`, `Svg`, `SvgWidgets`, `Multimedia`, `Network`) plus
  the Android framework through Qt JNI.
- Files in `dust3d/` and `application/sources/` use the repo `.clang-format`.
- Python helper scripts are stdlib-only and Python 3.8+ compatible.
- Keep comments short and factual; explain non-obvious platform workarounds.

## Reporting (subagents)

End with: files created/changed, gates run and their results, risks or gaps
found (`file:line`), and anything a sibling owner must change. Never edit files
outside your ownership; never run `git commit`/`push` unless you are the lead.
