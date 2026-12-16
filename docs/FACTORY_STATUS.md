# Factory Status Board

Living status of the Dust3D Android port. Update this file after every gate run
or completed workstream. Last updated: 2026-12-16 (lead integration pass).

## Workstreams

| Workstream | Owner scope | Status | Notes |
| --- | --- | --- | --- |
| GLES rendering | `application/shaders/*_es.*`, `*opengl_program.*`, `main.cc`, `model_offscreen_render.*`, `resources.qrc` | Code in tree, gates pass | ES 3.00 shader sets + GLES surface format + ES selection; G6 validated; sized depth texture + outline pass on GLES fixed in integration; runtime render check pending |
| Touch/input | `touch_gesture_helper.h`, view widgets (`model_widget`, `scene_widget`, `world_widget`, `skeleton_graphics_widget`, `preview_grid_view`, `component_preview_grid_widget`) | Code in tree, gates pass | Header-only helper + wiring; Qt 5.15-compatible; device touch check pending |
| Platform/storage | `android_platform_bridge.*`, `document_window.*`, panels file/audio flows | Code in tree, gates pass | SAF pickers + content URI bridge; device picker check pending |
| Android package | `application/android/**` | Code in tree, gates pass | Manifest/activity/icons/splash/theme verified in built APK; `onBackPressed` re-dispatches Back as key events for Android 13+ close/unsaved-prompt path |
| Android build | `application/application.pro`, `ci/android/**`, `.github/workflows/android.yml` | Code in tree, gates pass | Full qmake + androiddeployqt + Gradle APK build confirmed |
| Factory/QA | `AGENTS.md`, `docs/**`, `tools/factory/**`, `Makefile` | Code in tree, gates pass | Parity matrix, APK verifier, parity gate, Makefile, docs |
| Integration | lead | Complete for static gates | Clean cross-build, APK verify, shader validation, parity check, commit/push done; G8 device smoke remains |

## Gate status

| Gate | Command | Status | Evidence |
| --- | --- | --- | --- |
| G1 configure | `bash ci/android/build_apk.sh --jobs 2` (qmake with `target_qt.conf`) | PASS | Host `qmake6 -qtconf .../target_qt.conf` generated Makefile + `android-dust3d-deployment-settings.json` |
| G2 native compile | `bash ci/android/build_apk.sh --jobs 2` | PASS | NDK r26b `aarch64-linux-android23` `-O3` compiled all translation units and linked `libdust3d_arm64-v8a.so` (8,762,176 bytes in APK) |
| G3 APK package | `bash ci/android/build_apk.sh --jobs 2` (also `--output-dir dist/android`) | PASS | `androiddeployqt` + Gradle 8.3: `BUILD SUCCESSFUL`; `dust3d.apk` 26,020,488 bytes (24.8 MiB), sha256 `62924084d3f26557523c208ab45efa83c3763c9e2678870bc32404b41acef859`; staged at `dist/android/dust3d.apk` (gitignored) |
| G4 APK verify | `python3 tools/factory/verify_apk.py --apk dist/android/dust3d.apk --sdk /tmp/toolchain/sdk --apk-signer /tmp/toolchain/sdk/build-tools/35.0.0/apksigner` | PASS | **28 PASS, 0 FAIL, 1 WARN** (16 KB page alignment; Qt 6.7.3 prebuilt libs use 4 KB `PT_LOAD`). Report: `dist/android/apk-verify.txt` (gitignored). Signature valid (v1+v2, Android Debug cert). Manifest package `org.dust3d.app`, version 1.1.7 / 10107, label Dust3D, launchable `org.dust3d.app.Dust3DActivity`, minSdk 23, targetSdk 34, arm64-v8a, GLES 3.0, no disallowed permissions, no `%%` placeholder leaks. Deployed `android.app.lib_name=dust3d` (QtLoader appends `_arm64-v8a`), 23 arm64 ELF libs, ES shader names present in packaged `libdust3d`, `Dust3DActivity.onBackPressed` present in dex. |
| G5 parity check | `python3 tools/factory/check_parity.py` | PASS | **76 PASS, 0 FAIL, 0 WARN, 0 SKIP** after integration edits |
| G6 shader validation | `glslangValidator -S vert|frag application/shaders/*_es.*` | PASS | 14/14 ES shaders compile as GLSL ES 3.00 (Khronos glslangValidator binary in `/tmp/glslang`, not committed) |
| G7 desktop build | GitHub `release.yml` / `development.yml` | Pending CI | Runs on push; shared-code edits kept Qt 5.15-compatible (touch point API version-guarded, `QMouseEvent`/`QWheelEvent` constructors exist in 5.15). Local desktop build not run: sandbox lacks X11/GL/fontconfig dev packages. |
| G8 device smoke | Checklist in `docs/ANDROID_PORT.md` §9 | Not started | No emulator/KVM/device in sandbox |

## Current risks / follow-ups

1. **Runtime verification**: no emulator/device in sandbox; all runtime rows in
   `docs/FEATURE_PARITY.md` stay **Device check required** until G8 runs (GLES
   rendering across drivers, touch gestures, SAF pickers/URIs, soft keyboard,
   audio playback, Back/rotation lifecycle).
2. **16 KB page alignment (Android 15)**: `verify_apk.py` WARNs because the
   Qt 6.7.3 prebuilt libraries and NDK r26 default output use 4 KB `PT_LOAD`
   alignment. Adding `-Wl,-z,max-page-size=16384` helps our own
   `libdust3d_arm64-v8a.so`, but full 16 KB support needs Qt libs built with
   16 KB alignment (newer Qt). The WARN is expected with Qt 6.7.3.
3. **Phone portrait layout**: right-side docks start hidden on Android screens
   narrower than 600 dp (reopen from `Window` menu) and the turnaround shortcut
   overlay is clamped to the window width. Docks on very narrow phones are
   still a device UX check; landscape/tablet widths have full room.
4. **Wireframe thickness**: GLES 3.0 has no geometry shaders; wireframe uses
   line primitives (`monochrome_es.*`), same as the existing WASM build.
5. **Single ABI**: only `arm64-v8a` Qt kit is installed; add matching Qt kits
   for `x86_64` emulator or `armeabi-v7a` if needed.
6. **Gradle first run**: needs network access to download Gradle/AGP
   dependencies into `GRADLE_USER_HOME` (cached in CI, outside repo).
7. **Host Qt glib dependency**: `env.sh` wires the sysroot libs into
   `LD_LIBRARY_PATH` when present; otherwise install `libglib2.0-0t64`.

## Next steps

1. Run G8 device smoke on real hardware (Android 10–15 and one older device)
   or a device farm; record GPU/driver and any runtime defects.
2. Watch G7 desktop CI on the pushed branch; fix any Qt 5.15 build issue.
3. After device results, update `docs/FEATURE_PARITY.md` statuses from
   "Device check required" to verified, and revisit wireframe line thickness /
   16 KB alignment if device testing requires them.
