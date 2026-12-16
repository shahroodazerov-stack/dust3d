# Factory Status Board

Living status of the Dust3D Android port. Update this file after every gate run
or completed workstream. Last updated by: `factory-qa` (scaffolding) — lead
fills in gate results after the first integration build.

## Workstreams

| Workstream | Owner scope | Status | Notes |
| --- | --- | --- | --- |
| GLES rendering | `application/shaders/*_es.*`, `*opengl_program.*`, `main.cc`, `model_offscreen_render.*`, `resources.qrc` | Code in tree | ES 3.00 shader sets + GLES surface format + ES selection; needs G6 glslang + runtime render check |
| Touch/input | `touch_gesture_helper.h`, view widgets (`model_widget`, `scene_widget`, `world_widget`, `skeleton_graphics_widget`, `preview_grid_view`, `component_preview_grid_widget`) | Code in tree | Header-only helper + wiring; needs device touch check |
| Platform/storage | `android_platform_bridge.*`, `document_window.*`, panels file/audio flows | Code in tree | SAF pickers + content URI bridge; needs device picker check |
| Android package | `application/android/**` | Code in tree | Manifest/activity/icons/splash/theme; needs G3/G4 |
| Android build | `application/application.pro`, `ci/android/**`, `.github/workflows/android.yml` | Code in tree | qmake + androiddeployqt + Gradle scripts + CI; needs clean build confirmation |
| Factory/QA | `AGENTS.md`, `docs/**`, `tools/factory/**`, `Makefile` | Code in tree | Parity matrix, APK verifier, parity gate, Makefile, docs |
| Integration | lead | Pending | Final clean build, APK verify, commit/push |

## Gate status

| Gate | Command | Status | Evidence |
| --- | --- | --- | --- |
| G1 configure | `bash ci/android/build_apk.sh --lib-only` | Pending | — |
| G2 native compile | `bash ci/android/build_apk.sh --lib-only` | Pending | Earlier lead probe linked `libdust3d_arm64-v8a.so` (10.2 MB) with the baseline `.pro`; full build after all agent edits still to run |
| G3 APK package | `bash ci/android/build_apk.sh --output-dir dist/android` | Pending | Intermediate build-agent APK exists at `/tmp/build-buildagent/android-build/dust3d.apk` (24.8 MiB) but was built before final integration |
| G4 APK verify | `python3 tools/factory/verify_apk.py --apk dist/android/dust3d.apk --sdk /tmp/toolchain/sdk` | Pending (tool self-tested) | `verify_apk.py` ran against the intermediate APK: **28 PASS, 0 FAIL, 1 WARN** (16 KB page alignment; Qt 6.7.3 prebuilt libs use 4 KB). Signature verified (v1+v2, Android Debug cert). |
| G5 parity check | `python3 tools/factory/check_parity.py` | Passing (tree state) | **76 PASS, 0 FAIL, 0 WARN, 0 SKIP** at scaffolding time; rerun after integration edits. `make factory-check` works and writes JSON. |
| G6 shader validation | `glslangValidator` on all `application/shaders/*_es.*` | Pending | Validator not installed in base sandbox; obtain release binary or use device GL driver logs |
| G7 desktop build | GitHub `release.yml` / `development.yml` | Pending | Runs on push |
| G8 device smoke | Checklist in `docs/ANDROID_PORT.md` §9 | Not started | No emulator/device in sandbox |

## Current risks / follow-ups

1. **Runtime verification**: no emulator/device in sandbox; all runtime rows in
   `docs/FEATURE_PARITY.md` stay **Device check required** until G8 runs.
2. **16 KB page alignment (Android 15)**: `verify_apk.py` WARNs because the
   Qt 6.7.3 prebuilt libraries and NDK r26 default output use 4 KB `PT_LOAD`
   alignment. Adding `-Wl,-z,max-page-size=16384` helps our own
   `libdust3d_arm64-v8a.so`, but full 16 KB support needs Qt libs built with
   16 KB alignment (newer Qt). The WARN is expected with Qt 6.7.3; track for
   Android 15 16 KB-page devices.
3. **Host Qt glib dependency**: `env.sh` must include the sysroot libs in
   `LD_LIBRARY_PATH` (or the host must have `libglib2.0-0t64`).
4. **AGP 7.4.1 + android-35 aapt2**: pin `ANDROID_PLATFORM=android-34` in
   `build_apk.sh` / CI (already done in env.sh).
5. **Gradle first run**: needs network access to download Gradle/AGP
   dependencies into `GRADLE_USER_HOME` (outside repo); check CI caching.

## Next steps (lead)

1. Run `bash ci/android/build_apk.sh --clean --output-dir dist/android`.
2. Run `python3 tools/factory/verify_apk.py --apk dist/android/dust3d.apk --sdk /tmp/toolchain/sdk --apk-signer /tmp/toolchain/sdk/build-tools/35.0.0/apksigner`.
3. Run `python3 tools/factory/check_parity.py`; fix any FAIL.
4. Validate every `application/shaders/*_es.*` with `glslangValidator`.
5. Commit and push; update this board and `docs/FEATURE_PARITY.md` statuses.
6. Plan device smoke (G8) on real hardware or a device farm.
