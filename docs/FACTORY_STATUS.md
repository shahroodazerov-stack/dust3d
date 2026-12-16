# Factory Status Board

Living status of the Dust3D Android port. Update this file after every gate run
or completed workstream. Last updated: 2026-12-16 (emulator full-feature verification pass).

## Workstreams

| Workstream | Owner scope | Status | Notes |
| --- | --- | --- | --- |
| GLES rendering | `application/shaders/*_es.*`, `*opengl_program.*`, `main.cc`, `model_offscreen_render.*`, `resources.qrc` | Verified on emulator | ES 3.00 shader sets + GLES surface format + ES selection; G6 validated; sized depth texture + outline pass on GLES; welcome preview and main 3D canvas render on SwiftShader GLES 3.0 after disabling MSAA QOpenGLWidget FBOs on Android (`samples=0`) |
| Touch/input | `touch_gesture_helper.h`, view widgets (`model_widget`, `scene_widget`, `world_widget`, `skeleton_graphics_widget`, `preview_grid_view`, `component_preview_grid_widget`), `message_box.h`, `turnaround_overlay_widget.*`, compact dock layouts in `document_window.cc`/`bone_manage_widget.cc`/`animation_manage_widget.cc`, Android property dialog in `part_manage_widget.cc`, Back filter in `main.cc` | Verified on emulator (single-touch) | One-finger drag orbit, tap add node, message box button taps, recent-files sheet, Back popup dismiss; phone dock layout shows Skinned preview and animation add/delete/duplicate/play/scrub controls; component property editor opens in a scrollable dialog; View texture size/painted shading choices are flat touch items; two-finger pan/pinch/twist and long-press need real arm64 hardware |
| Platform/storage | `android_platform_bridge.*`, `document_window.*`, panels file/audio flows | Verified on emulator | SAF pickers + content URI bridge: open `.ds3`, save/save as, import merge, export OBJ/GLB/FBX, GLB+WAVs and FBX+WAVs folder export (binary FBX 7400 + 8 per-surface WAVs validated), reopen recent `.ds3` after restart, turnaround front/side image picks all worked through DocumentsUI |
| Android package | `application/android/**` | Verified on emulator | Manifest/activity/icons/splash/theme verified in built APK; `onBackPressed` re-dispatch and `AndroidBackKeyFilter` verified (unsaved prompt, menu dismiss, About close, New Window/Back) |
| Android build | `application/application.pro`, `ci/android/**`, `.github/workflows/android.yml` | Code in tree, gates pass | Full qmake + androiddeployqt + Gradle APK builds confirmed for arm64-v8a and x86_64 (emulator test kit) |
| Factory/QA | `AGENTS.md`, `docs/**`, `tools/factory/**`, `Makefile` | Code in tree, gates pass | Parity matrix, APK verifier, parity gate, Makefile, docs updated with emulator results |
| Integration | lead | Complete for arm64 package + emulator feature verification | Clean arm64 rebuild, APK verify, parity check, commit/push done; all five previously untested areas (FBX+WAVs, all rig templates, bone/skinning, animation playback, paint/UV) verified on emulator; real arm64 device smoke (G8) remains |

## Gate status

| Gate | Command | Status | Evidence |
| --- | --- | --- | --- |
| G1 configure | `bash ci/android/build_apk.sh --jobs 2` (qmake with `target_qt.conf`) | PASS | Host `qmake6 -qtconf .../target_qt.conf` generated Makefile + `android-dust3d-deployment-settings.json` |
| G2 native compile | `bash ci/android/build_apk.sh --jobs 2` | PASS | NDK r26b `aarch64-linux-android23` `-O3` compiled all translation units and linked `libdust3d_arm64-v8a.so`; x86_64 emulator build also compiles with the same sources |
| G3 APK package | `bash ci/android/build_apk.sh --jobs 2 --output-dir "$PWD/dist/android"` | PASS | `androiddeployqt` + Gradle 8.3: `BUILD SUCCESSFUL`; `dist/android/dust3d.apk` 26,027,421 bytes (24.8 MiB), sha256 `bbf6402a296e445dd7f589969dc18d9f937ffcc0a26c69b4651fa0d96b7af9e9` (gitignored artifact) |
| G4 APK verify | `python3 tools/factory/verify_apk.py --apk dist/android/dust3d.apk --sdk /tmp/dust3d-toolchain/sdk` | PASS | **28 PASS, 0 FAIL, 1 WARN** (16 KB page alignment; Qt 6.7.3 prebuilt libs use 4 KB `PT_LOAD`). Signature valid (v1+v2, Android Debug cert). Manifest package `org.dust3d.app`, version 1.1.7 / 10107, label Dust3D, launchable `org.dust3d.app.Dust3DActivity`, minSdk 23, targetSdk 34, arm64-v8a, GLES 3.0, no disallowed permissions, no `%%` placeholder leaks. Deployed `android.app.lib_name=dust3d` (QtLoader appends `_arm64-v8a`), 23 arm64 ELF libs, ES shader names present in packaged `libdust3d`, `Dust3DActivity.onBackPressed` present in dex. |
| G5 parity check | `python3 tools/factory/check_parity.py` | PASS | **76 PASS, 0 FAIL, 0 WARN, 0 SKIP** on rebuilt sources (commit `a133abf8`) |
| G6 shader validation | `glslangValidator -S vert\|frag application/shaders/*_es.*` | PASS (earlier run) | 14/14 ES shaders compiled as GLSL ES 3.00 (Khronos glslangValidator binary in `/tmp/glslang`, not committed); ES shaders unchanged since that run |
| G7 desktop build | GitHub `release.yml` / `development.yml` | Pending CI | Runs on push; shared-code edits kept Qt 5.15-compatible (touch point API version-guarded, `QMouseEvent`/`QWheelEvent` constructors exist in 5.15). Local desktop build not run: sandbox lacks X11/GL/fontconfig dev packages. |
| G8 device smoke | Checklist in `docs/ANDROID_PORT.md` §9 | Partial PASS (emulator) | x86_64 Android 11 (API 30) AVD, SwiftShader GLES 3.0, same sources: app launch, welcome preview + touch recent-files sheet, turnaround front/side SAF picks + Use Image, main 3D mesh + wireframe toggle + orbit drag, add node, menus + About (GLES 3.0 info), Save As, Import Document merge, Export OBJ/GLB/FBX and GLB+WAVs, reopen `.ds3` from recent list after restart, New Window + Back, unsaved-changes overlay prompt on Back, Back dismisses popup menu, immersive fullscreen; **all 8 rig templates (None, Biped, Bird, Fish, Insect, Quadruped, Snake, Spider)** applied with generated skeleton meshes and template previews; bone assignment/skinning (Spine 2 + Head 3 edges saved, Skinned preview renders); animation add/duplicate/delete, 40-frame preview playback, pause, timeline loop and scrub; FBX+WAV folder export (`Downloads/Dust3D`: `Untitled.fbx` 186,645 B binary FBX 7400 with Geometry/Model/Deformer/AnimationStack/Curve/Pose/Material/Texture, 8 WAVs 105,884 B each = 1.2 s mono 44.1 kHz 16-bit non-silent); paint/UV workflow (View Texture Size 1024 + Painted Shading Medium, Part Role Paint + Round ends + Soft Edge 0.59 saved, reloaded and UV regenerated); compact phone dock/property dialog/View menu touch fixes. Real arm64 hardware pass (vendor GPU, two-finger gestures, long-press, audio output, soft keyboard, Android 13+ Back, rotation) still pending. |

## Current risks / follow-ups

1. **Real arm64 device still untested**: the emulator pass used SwiftShader GLES 3.0
   and single-touch `adb` input. Vendor GPU drivers, multi-touch gestures
   (pan/pinch/twist), long-press context menus, audio output, soft keyboard,
   Android 13+ Back path, rotation and large-model memory stay
   **Device check required** in `docs/FEATURE_PARITY.md` until an arm64 device
   pass runs (G8).
2. **QOpenGLWidget MSAA on GLES**: multisampled QOpenGLWidget FBOs rendered but
   resolved to an empty texture on SwiftShader, hiding all `QOpenGLWidget`
   content. `SceneWidget`, `ModelWidget` and `WorldWidget` now request
   `samples=0` on Android; verified on the emulator. Revisit if device testing
   wants MSAA quality (e.g., explicit resolve path).
3. **16 KB page alignment (Android 15)**: `verify_apk.py` WARNs because the
   Qt 6.7.3 prebuilt libraries and NDK r26 default output use 4 KB `PT_LOAD`
   alignment. Adding `-Wl,-z,max-page-size=16384` helps our own
   `libdust3d_arm64-v8a.so`, but full 16 KB support needs Qt libs built with
   16 KB alignment (newer Qt). The WARN is expected with Qt 6.7.3.
4. **Phone layout and touch popups**: right-side docks start hidden on
   Android screens narrower than 600 dp and the turnaround shortcut overlay is
   clamped to the window width; on 360x640 dp phones the Parts/Bones/
   Animations docks now open at 200 dp wide, with compact preview heights,
   wrapped animation checkbox/sound rows and flick-scroll parameters, and the
   Skinned preview plus animation controls are reachable. Qt popup menus
   ignored touch taps on the emulator: the welcome recent-files list is an
   in-window touch sheet, component properties open in a scrollable `QDialog`
   (the `QMenu` widget popup rendered blank), and View > Texture Size /
   Painted Shading are flattened into the View menu on Android (desktop keeps
   `QMenu` submenus and the property popup). Nested submenus such as
   `Window > Dialogs` and long-press context submenus still use Qt popups and
   remain device-check items. `ModelWidget::paintGL` loads
   `ModelOpenGLProgram` if `updateMesh()` created it before the first paint,
   so the Bones template/skinned previews render for loaded rigged documents.
5. **Wireframe thickness**: GLES 3.0 has no geometry shaders; wireframe uses
   line primitives (`monochrome_es.*`), same as the existing WASM build.
   Verified that View > Toggle Wireframe shows/hides the mesh edges.
6. **Single shipping ABI**: `arm64-v8a` Qt kit is the release target; an
   `x86_64` Qt kit was installed in the sandbox only for emulator testing
   (`ANDROID_ABIS=x86_64`, workspace-local build/AVD, not committed).
7. **Gradle first run**: needs network access to download Gradle/AGP
   dependencies into `GRADLE_USER_HOME` (cached in CI, outside repo).
8. **Host Qt glib dependency**: `env.sh` wires the sysroot libs into
   `LD_LIBRARY_PATH` when present; otherwise install `libglib2.0-0t64`.

## Next steps

1. Run G8 real-device smoke on arm64 hardware (Android 10–15 and one older
   device if possible); record GPU/driver and any runtime defects.
2. Watch G7 desktop CI on the pushed branch; fix any Qt 5.15 build issue.
3. After real-device results, update `docs/FEATURE_PARITY.md` rows that stay
   "Device check required", and revisit wireframe line thickness / 16 KB
   alignment if device testing requires them.
