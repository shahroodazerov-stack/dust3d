# Dust3D Android Port — Engineering Design

Status: **implementation complete; cross-build, APK packaging, static APK
verification, shader validation and parity gates pass; device smoke (G8) and
desktop CI (G7) pending** (see `docs/FACTORY_STATUS.md`). This document
describes how the desktop Qt 6
application runs on Android with full feature parity, and how to test it.

## 1. Goal and constraints

- **Goal**: Dust3D 1.1.7 on Android, all desktop features present and usable.
- **Baseline**: Qt 6.7.3 Widgets + OpenGL, C++17, one app target
  (`application/application.pro`).
- **Target**: Android `arm64-v8a`, OpenGL ES 3.0 (GLSL ES 3.00), minSdk 23,
  targetSdk 34, package `org.dust3d.app`, activity
  `org.dust3d.app.Dust3DActivity`.
- **Hard constraints in the sandbox**: no Android emulator/device, 2 CPUs /
  3.8 GB RAM, no root. Therefore verification is split into what is proven here
  (cross-compile, APK packaging, static APK verification, shader validation,
  source parity gates) and what needs a real device/emulator (touch latency,
  picker flows, GPU drivers). The split is explicit in `docs/FEATURE_PARITY.md`.

## 2. Toolchain

| Component | Version | Sandbox path |
| --- | --- | --- |
| JDK | Temurin 17 | `/tmp/toolchain/jdk17` |
| Android SDK | cmdline-tools + platform android-34 (compile/target SDK; android-35 can stay installed because `build_apk.sh` pins `--android-platform android-34`), build-tools 35.0.0 | `/tmp/toolchain/sdk` |
| Android NDK | r26b (`26.1.10909125`) | `/tmp/toolchain/sdk/ndk/26.1.10909125` |
| Qt for Android | 6.7.3 `android_arm64_v8a` (+ `qtmultimedia`, `qtsvg`) | `/tmp/QtAndroid/6.7.3/android_arm64_v8a` |
| Host Qt tools | 6.7.3 `linux_gcc_64` (`qmake6`, `moc`, `rcc`, `androiddeployqt`) | `/tmp/QtHost/6.7.3/gcc_64` |
| Host sysroot libs | `libglib-2.0`, `libpcre2-8`, `libmount`, `libselinux` extracted debs | `/tmp/toolchain/sysroot/usr/lib/x86_64-linux-gnu` |

`ci/android/build_apk.sh` drives the host `qmake6` with
`-qtconf $QT_ANDROID/bin/target_qt.conf` (equivalent to the kit's `qmake`
wrapper, without needing the `../gcc_64` sibling symlink). Host Qt tools need
`LD_LIBRARY_PATH` to include the sysroot dir on minimal containers.

QR: host Qt tools may fail with `libglib-2.0.so.0: cannot open shared object
file`; set `HOST_SYSROOT_LIB_DIR` or install `libglib2.0-0t64`.

## 3. Build flow

1. `ci/android/env.sh` resolves `JAVA_HOME`, `ANDROID_SDK_ROOT`,
   `ANDROID_NDK_ROOT`, `QT_ANDROID`, `QT_HOST`, `BUILD_DIR`, `ANDROID_PLATFORM`
   (default `android-34`, because AGP 7.4.1's bundled aapt2 cannot parse the
   android-35 `resources.arsc`), and `GRADLE_USER_HOME` (outside the repo).
2. `qmake6 -qtconf target_qt.conf application/application.pro` generates a
   Makefile for `libdust3d_arm64-v8a.so` plus
   `android-dust3d-deployment-settings.json`. The `android { }` block in
   `application.pro` sets `PLATFORM = "Android"`, `ANDROID_ABIS = arm64-v8a`,
   `ANDROID_PACKAGE_SOURCE_DIR = $$PWD/android`, min SDK 23, version name/code
   (`1.1.7` / `10107`), and registers Android source files.
3. `make -j` cross-compiles all objects with NDK clang (`aarch64-linux-android23`,
   `-O3 -DNDEBUG` in release) and links the shared library against the Qt
   Android libs, `EGL`, `GLESv2`, `log`, `z`.
4. `make INSTALL_ROOT=android-build install` stages the library and
   `androiddeployqt --input ... --output android-build --apk ... --android-platform
   android-34` overlays `application/android/` onto Qt's Gradle project
   template, fills `%%INSERT_*%%` placeholders, runs Gradle, and signs the debug
   APK with the Android debug key. APK: `$BUILD_DIR/android-build/dust3d.apk`
   (or `--output-dir/dust3d.apk`).
5. CI (`/.github/workflows/android.yml`) caches `$TOOLCHAIN_DIR`, runs
   `install_toolchain.sh`, `build_apk.sh`, `tools/factory/verify_apk.py`, and
   uploads the APK artifact.

## 4. Rendering: OpenGL 3.3 core → OpenGL ES 3.0

### 4.1 Surface format (`main.cc`)

- Desktop: unchanged — OpenGL 3.3 Core Profile, 8-bit alpha.
- Android (`Q_OS_ANDROID`): `QSurfaceFormat::OpenGLES`, version 3.0, 8-bit
  alpha, no core profile. Qt's Android EGL backend then creates an ES 3.0
  context, and every `QOpenGLWidget`/`QOffscreenSurface` uses it. The
  `format().profile() == CoreProfile` checks in the widgets stay `false`, so no
  GLSL 330 core or geometry-shader path is taken.

### 4.2 Shader sets

Each OpenGL program selects one of three/four shader pairs at load time:

| Program (`*opengl_program.cc`) | Desktop core (GLSL 330) | Legacy desktop (GLSL 110) | WASM | **Android ES 3.00** |
| --- | --- | --- | --- | --- |
| `ModelOpenGLProgram` | `model_core.*` | `model.*` | `model_wasm.*` | `model_es.vert/frag` |
| `MonochromeOpenGLProgram` | `monochrome_core.*` (+ geometry shader) | `monochrome.*` | `monochrome_wasm.*` | `monochrome_es.vert/frag` (line primitives, no geometry shader) |
| `SceneOpenGLProgram` | `world_model_core.vert` + `scene_model_core.frag` | `world_model.vert` + `scene_model.frag` | — | `world_model_es.vert` + `scene_model_es.frag` |
| `SceneGroundOpenGLProgram` | `world_ground_core.vert` + `scene_ground_core.frag` | `world_ground.vert` + `scene_ground.frag` | — | `world_ground_es.vert` + `scene_ground_es.frag` |
| `SceneOutlineOpenGLProgram` | `scene_outline_core.*` | `scene_outline.*` | — | `scene_outline_es.vert/frag` |
| `ShadowOpenGLProgram` | `shadow_map_core.*` | `shadow_map.*` | — | `shadow_map_es.vert/frag` |
| `WorldOpenGLProgram` | `world_model_core.*` + `world_model_core.frag` | `world_model.*` | — | `world_model_es.vert/frag` |
| `WorldGroundOpenGLProgram` | `world_ground_core.*` | `world_ground.*` | — | `world_ground_es.vert/frag` |

All ES variants start with `#version 300 es`, declare `precision highp float;
precision highp int;`, use `in`/`out` and `texture()`, and write one
`out vec4 fragColor`. Attribute locations are bound by the existing
`bindAttributeLocation("vertex", 0) ... ("alpha", 7)` calls before linking, so
vertex layouts stay identical to desktop. `model_offscreen_render.cc` (preview
renders) uses the same `ModelOpenGLProgram::load(...)` logic and therefore
picks ES shaders on Android automatically.

Selection is by runtime GLES detection (`QOpenGLContext::currentContext()
->isOpenGLES()`), not just the compile-time platform, so the ES files also work
on any GLES context.

### 4.3 Known GLES differences and how they are handled

- **No geometry shaders in ES 3.0**: desktop thick-line wireframe uses
  `monochrome_core.geom`. Android uses the ES line program (the same approach
  as the existing WASM build); wireframe visibility and selection highlights
  are preserved.
- **Precision**: all ES shaders declare `highp float/int`; fragment shaders
  avoid `int`-precision-dependent sampling except for existing uniform flags.
- **No `GL_LINE_SMOOTH` / wide lines**: already guarded by `#ifdef
  GL_LINE_SMOOTH` in `model_widget.cc`; line width stays at driver default.
- **VFMs / uniform matrices**: core-330 buffer objects, VAOs and attribute
  bindings are standard ES 3.0 (`QOpenGLFunctions` subset used by the app).
- **Shader caching**: desktop GLSL 330/110/geom files remain untouched and
  selected only when `isCoreProfile()` is true (desktop).

### 4.4 Shader validation

Every `application/shaders/*_es.{vert,frag}` must compile as GLSL ES 3.00 with
`glslangValidator` (Khronos). Gate G6 passed: all 14 ES shaders compile with a
local Khronos `glslangValidator` binary (not committed; fetch any release or
use a system validator to reproduce). The parity script checks presence,
`#version 300 es`, program references and qrc registration; syntax validation
is the separate G6 gate recorded in the status board.

## 5. Input: touch gesture layer

`application/sources/touch_gesture_helper.h` (header-only `TouchGestureHelper`
+ `TouchGestureUtil`) filters `QTouchEvent` on a target widget. It never
consumes mouse or keyboard events, so desktop interaction is unchanged. Qt's
synthesized mouse events are suppressed only for widgets that accept touch
events; the helper replays the required mouse/context events through
`TouchGestureUtil` helpers.

### 5.1 Raw gesture primitives

| Input | Callback | Meaning |
| --- | --- | --- |
| One finger down, moves < 12 px | `onHover`, `onPress`, `onRelease`, `onTap` | Click/tap |
| Two quick taps | `onPress`, `onRelease`, `onDoubleTap` | Double click |
| One finger held 600 ms without moving | `onLongPress` | Context menu / alternate action |
| One finger drag (> 12 px slop) | `onPress`, then `onMove(pos, delta)`, `onRelease` | Primary drag (orbit/select/seat) |
| Two fingers moving together | `onTwoFingerPan(delta, center)` | Pan camera/model |
| Two fingers spread/pinch | `onPinch(scaleFactor, center)` | Zoom (incremental, >1 = zoom in) |
| Two fingers twist | `onTwoFingerRotate(deg, center)` | Vertical orbit |
| Second finger lifts / gesture ends | `onTwoFingerEnd` | Ends two-finger mode; remaining finger ignored until lifted |

### 5.2 Widget mapping

| Widget | One finger | Two-finger pan | Pinch | Twist | Long press | Double tap |
| --- | --- | --- | --- | --- | --- | --- |
| `SceneWidget` / `ModelWidget` (3D viewport) | Drag orbits the camera; hover/press/release keep mouse-picking target active | `touchPan` (replaces Shift+drag / middle mouse) | Zoom steps around center | Vertical orbit around X | Context menu (same as right click) | — |
| `WorldWidget` (world preview) | Drag orbits | `touchPan` | Zoom | Vertical orbit | Context menu | — |
| `SkeletonGraphicsWidget` (node/edge canvas) | Tap selects; drag = left-button drag (moves nodes/edges, handles hover); | Two-finger pan forwarded to the overlay model camera | Wheel-zoom emulation in 1.2× steps | Orbit overlay model | Context menu at finger | Double-click on node/part |
| `PreviewGridView` / `ComponentPreviewGridWidget` (part/bone/animation thumbnails) | Drag scrolls the grid; tap selects | — | — | — | Item context menu | Open/activate item |

Mouse/keyboard desktop shortcuts remain active when a mouse or hardware
keyboard is present. Widgets that overlay the skeleton canvas and are
transparent for mouse events (`ModelWidget` overlay) detach the touch helper so
they do not steal touches.

### 5.3 Touch ergonomics and open device checks

- Menus and dock widgets remain standard Qt Widgets. On Android screens
  narrower than 600 dp (phone portrait) the right-side Parts/Bones/Animations
  docks start hidden so the 3D canvas gets the full width; they are reopened
  from the `Window` menu and can be closed again with the dock close button.
  The turnaround shortcut overlay is clamped to the window width so it fits
  narrow screens. Comfort of the desktop-sized side panels on a phone is still
  a device UX review item, not a removed feature (`docs/FEATURE_PARITY.md`
  marks "Phone layout" as device check).
- Text input uses the Android soft keyboard (`adjustResize`); verify import
  dialogs and numeric fields on a device.

## 6. Storage and file flows

Android 10+ scoped storage forbids arbitrary filesystem access. The port uses
Qt 6.7's native Android file-dialog integration, which drives the Storage
Access Framework `DocumentsUI` picker and returns `content://` URIs; Qt's
Android content file engine maps those URIs to `QFile`/`QDir`/`QFileInfo` so
reads, writes, creates, renames and deletes work without storage permissions.

`application/sources/android_platform_bridge.{h,cc}` centralizes the platform
differences:

| Function | Desktop | Android |
| --- | --- | --- |
| `openFile` | `QFileDialog::getOpenFileName` | Native SAF picker (`All Files (*)` for custom `.ds3`/`.glb` extensions) → `content://` URI |
| `saveFile` | `QFileDialog::getSaveFileName` | Native SAF create-document picker, suggested name from app data dir → `content://` URI |
| `selectDirectory` | `QFileDialog::getExistingDirectory` | SAF directory picker → tree/document URI |
| `readFile` / `writeFile` | `QFile` | `QFile` on content URI (Qt content engine) |
| `loadImage` | `QImage::load` | `QImage::loadFromData(readFile())` because image plugins need a local file or memory |
| `copyLocalFileToPath` / `copyDirectoryContentsToPath` | local copy | stream into content URIs (used by OBJ/GLB/FBX staging exports and model+WAV directories) |
| `displayName` / `completeBaseName` | path-based | resolves content URI display names via `QFileInfo`/bridge, works with Download provider numeric IDs |
| `requestPersistableWriteAccess` | no-op | `ContentResolver.takePersistableUriPermission` best effort via JNI |
| `appDataDirectory` / `cacheDirectory` / `createTempDirectory` | standard paths | `QStandardPaths::AppDataLocation` / `CacheLocation` inside the app sandbox |

File flows wired through the bridge:

- Open `.ds3` (dialog + recent files + drag/drop), Import Document, Save,
  Save As, Save All.
- Export Wavefront OBJ (`.obj` + `.mtl`), GLB, FBX; export GLB+WAVs and
  FBX+WAVs via directory picker (writes staged temp directory and copies into
  the chosen tree URI).
- Background image (turnaround) change/erase, turnaround editor open/save.
- Component texture image import, imported GLB model, paint/ornament textures.
- Animation WAV export, log browser save, log file path
  (`QStandardPaths`/homePath handled), preferences (`QSettings` works in app
  data on Android).

Everything written inside the sandbox (cache staging, preferences, logs)
survives restarts; documents selected via SAF are accessed through granted
URIs. `FileProvider` is configured in the manifest for future share/export
intents.

### 6.1 Device checks for storage

- Picker round-trip: open a `.ds3` from Downloads/Drive; save-as to a new
  folder; confirm `content://` URIs survive the process (persistable grant).
- Export `.obj` -> folder with `.mtl` + texture; GLB+WAV folder export.
- Large files (>50 MB) streaming and cancellation behavior.
- Confirm Qt's Download provider URI naming does not strip `.ds3` suffix; the
  bridge falls back to `displayName()` when the suffix is missing.

## 7. Android lifecycle and activity

`application/android/src/org/dust3d/app/Dust3DActivity.java` extends
`org.qtproject.qt.android.bindings.QtActivity`:

- `setTheme(R.style.AppTheme)` before `super.onCreate` keeps the dark
  `Theme.Material.NoActionBar` theme (colors mirrored from `theme.cc`).
- Sticky immersive fullscreen on API 30+ (`WindowInsetsController`) and legacy
  `SYSTEM_UI_FLAG_IMMERSIVE_STICKY` on older versions; re-applied on resume and
  focus gain. Edge swipes reveal system bars temporarily.
- `FLAG_KEEP_SCREEN_ON` while the activity is alive (mesh generation and
  exports can take minutes).
- `configChanges` includes orientation/screenSize/density/etc., so rotation
  resizes the Qt widgets instead of recreating the activity.
- `enableOnBackInvokedCallback="false"` plus a `Dust3DActivity.onBackPressed()`
  override keep one Back path on every Android version: on Android ≤12 the
  system delivers `KEYCODE_BACK` key events to Qt; on Android 13+ (opt-out)
  the framework calls `onBackPressed()`, which re-dispatches the same Down/Up
  key pair through `QtActivity`'s key handling. `QtInputDelegate` turns Back
  into `Qt::Key_Back`; if no widget accepts it, `QGuiApplication` calls
  `handleCloseEvent(window)` and `DocumentWindow::closeEvent` runs the
  unsaved-changes prompt.
- `android:largeHeap="true"` and `hardwareAccelerated="true"`;
  `screenOrientation="fullSensor"`.
- No permissions requested (no camera, microphone, storage, internet,
  Bluetooth). `QDesktopServices::openUrl` opens links in the browser without
  the app holding INTERNET.

## 8. Android package

All files live in `application/android/` (`ANDROID_PACKAGE_SOURCE_DIR`):

| File | Purpose |
| --- | --- |
| `AndroidManifest.xml` | Package `org.dust3d.app`, activity, GLES 3.0 requirement, largeHeap, resizeable, FileProvider, splash/icon metadata, Qt placeholders for version/lib/arguments. Blanket `%%INSERT_PERMISSIONS%%`/`%%INSERT_FEATURES%%` are intentionally omitted. |
| `res/values/libs.xml` | Qt library table template filled by `androiddeployqt`. |
| `res/values/{strings,colors,styles}.xml`, `values-v28`, `values-v31` | App label, Dust3D palette, dark theme, cutout mode, Android 12 splash attributes. |
| `res/mipmap-*/`, `res/drawable*/splash_logo.png`, `drawable/splash_screen.xml` | Launcher icons (legacy, adaptive, round, monochrome) and Qt in-app splash. |
| `res/xml/qtprovider_paths.xml` | Qt FileProvider paths. |
| `src/org/dust3d/app/Dust3DActivity.java` | Activity lifecycle, immersive, keep-screen-on. |
| `tools/generate_icons.py` | Regenerates icons/splash assets from `application/dust3d.icns`. |

## 9. QA strategy

No Android emulator or device is available in the sandbox. The factory uses
four layers, then a device pass:

1. **Cross-compile gate** (`ci/android/build_apk.sh --lib-only`): NDK clang
   compiles and links `libdust3d_arm64-v8a.so` for `aarch64-linux-android23`.
2. **Packaging gate** (`build_apk.sh`): `androiddeployqt` + Gradle build and
   sign the APK.
3. **Static APK gate** (`tools/factory/verify_apk.py`): zip structure,
   `aapt2 dump badging/xmltree/permissions/resources`, required `arm64-v8a`
   libs, AArch64 ELF validity, placeholder leak scan, `apksigner verify`.
4. **Source parity gate** (`tools/factory/check_parity.py`): Android qmake
   wiring, ES shader coverage per program, qrc registration, manifest/package
   invariants, bridge wiring, permission policy.
5. **Shader syntax gate** (`glslangValidator` on all `*_es.*`).
6. **Device/emulator smoke checklist** (below) — must be executed on real
   hardware or an emulator by a person/CI device farm before claiming runtime
   verification.

### Device smoke checklist

- [ ] Install `adb install -r dust3d.apk`; first launch shows Dust3D icon,
      splash and dark themed main window (no crash on EGL context creation).
- [ ] Open `preview_model_*.xml`/`.ds3` sample; model renders textured,
      wireframe toggle `W` via menu, rotation toggle works.
- [ ] Touch: one-finger orbit, two-finger pan, pinch zoom, twist orbit,
      long-press context menu in all three viewports; bone/node drag and
      double-tap in skeleton canvas; thumbnail grid scrolling/tap/long-press.
- [ ] Rig: choose each rig template (biped, bird, fish, insect, quadruped,
      snake, spider); bone list, bind/clear assignment, IK drag.
- [ ] Animation: add/delete/duplicate clip, preview playback with audio,
      WAV export.
- [ ] Mesh/UV: component roles (Model/Cut Face/Stitching/Paint/Hair/Imported
      Model), modifiers (subdivide, chamfer, round end, hard edges, extra
      rings, deform, material, hair, ornament), generate mesh, paint, UV
      unwrap, bake preview images.
- [ ] Export OBJ (`.obj` + `.mtl`), GLB, FBX, GLB+WAVs, FBX+WAVs to a SAF
      folder; reopen exported files.
- [ ] Import Document, Save, Save As, recent files, unsaved-changes prompt on
      Back (test both Android ≤12 and Android 13+ paths); process survives
      rotation and background/foreground.
- [ ] Phone portrait first launch: right-side docks start hidden, canvas fills
      the width; `Window > Parts/Bones/Animations` reopens a dock and its close
      button hides it again; turnaround overlay fits the screen.
- [ ] No storage/camera/mic permission prompts; picker uses Android's
      DocumentsUI.
- [ ] Large-model memory test (largeHeap; no OOM); export progress UI usable.
- [ ] Test on at least one Android 10–15 device and one Android 8/9 device if
      minSdk 23 support is claimed; record GPU/SoC and driver.

## 10. Risks and open items

| Risk | Impact | Mitigation / owner |
| --- | --- | --- |
| No runtime device in sandbox | Runtime UI/GLES bugs can hide behind a green build | Device smoke checklist; keep parity status "Device check required" until run |
| ES 3.0 lacks geometry shader | Wireframe uses thin lines instead of desktop thick lines | `monochrome_es.*` line path; acceptable parity, revisit with instanced quads if needed (gles-renderer) |
| Qt 6.7 Android target is arm64-v8a only | No 32-bit ARM or x86_64 emulator APK in this build | Add ABIs by installing matching Qt kits; document as packaging option (android-build) |
| Qt 6.7 content-URI edge cases (Download provider numeric IDs, suffix missing)` | Export/open filename handling | `AndroidPlatformBridge::displayName/completeBaseName`, device checks (android-platform) |
| 4 KB page alignment (Android 15) | NDK r26 and the Qt 6.7.3 prebuilt libs use 4 KB `PT_LOAD` alignment; Android 15 16 KB-page devices may warn/reject libs | verify_apk.py reports alignment as WARN; adding `-Wl,-z,max-page-size=16384` fixes our lib, full support needs Qt libs built for 16 KB (android-build) |
| Host Qt built for RHEL8 needs glib | qmake/androiddeployqt fail on minimal containers | sysroot libs documented and wired in `env.sh` (android-build) |
| Phone portrait layout | The desktop right dock (~350 dp) leaves too little room for the canvas on a 360–430 dp phone | Docks start hidden below 600 dp (reopen via `Window` menu); overlay width clamped; full dock ergonomics on narrow phones remain a G8 UX check | input / lead |
| Multi-window/desktop-only drag & drop | Android has no desktop drag & drop | File flows use pickers; drag & drop remains for DeX/ChromeOS pointer setups |
| CLI batch mode (`-o`, `-paste-xml`, `-list-rigs`) | No launcher arguments on Android | Feature is desktop automation; files still open via picker. Not exposed in UI |
