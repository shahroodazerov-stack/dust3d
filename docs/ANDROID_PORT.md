# Dust3D Android Port — Engineering Design

Status: **implementation complete; cross-build, APK packaging, static APK
verification, shader validation and parity gates pass; all feature areas
(rendering, canvas, all rig templates, bone assignment/skinning, animation
playback, paint/UV, FBX+WAV folder export, SAF/storage) verified on an x86_64
Android 11 (API 30) emulator with SwiftShader GLES 3.0; real arm64 device smoke
(G8) and desktop CI (G7) pending** (see `docs/FACTORY_STATUS.md`). This document describes how the desktop Qt 6
application runs on Android with full feature parity, and how to test it.

## 1. Goal and constraints

- **Goal**: Dust3D 1.1.7 on Android, all desktop features present and usable.
- **Baseline**: Qt 6.7.3 Widgets + OpenGL, C++17, one app target
  (`application/application.pro`).
- **Target**: Android `arm64-v8a`, OpenGL ES 3.0 (GLSL ES 3.00), minSdk 23,
  targetSdk 34, package `org.dust3d.app`, activity
  `org.dust3d.app.Dust3DActivity`.
- **Verification split in the sandbox**: cross-compile, APK packaging, static
  APK verification, shader validation and source parity gates prove the build.
  A software-GPU x86_64 Android 11 (API 30) emulator was used for the runtime
  smoke pass on 2026-12-16 (workspace-local test AVD, not committed). Real
  arm64 hardware checks remain for vendor GPU drivers, multi-touch gestures,
  audio output and Android 13+ Back paths. The split is explicit in
  `docs/FEATURE_PARITY.md`.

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
- **QOpenGLWidget compositing (Android)**: `SceneWidget`, `ModelWidget` and
  `WorldWidget` request `samples=0` on Android. With `samples=4`, the
  multisampled FBO rendered correctly (magenta clear read back as
  `255,0,255,255`) but the resolved texture stayed empty on GLES SwiftShader,
  so Qt's RHI compositor drew nothing. Single-sampled rendering fixed the
  welcome preview and the main 3D canvas. The temporary
  `WA_AlwaysStackOnTop` on the welcome `SceneWidget` was removed: child
  overlays (recent-files sheet) draw above the preview and the preview still
  renders on the emulator; `ModelWidget` keeps the attribute.
- **Lazy model shader load**: `ModelWidget::updateMesh()` can create
  `ModelOpenGLProgram` before the first paint (for example the hidden Bones
  template preview when a rigged document is loaded from disk).
  `ModelWidget::paintGL()` now loads the program whenever `isLoaded()` is
  false, fixing blank template/skinned previews and the `shader program is
  not linked` uniform warnings seen on the emulator.
- **Message boxes (Android)**: `application/sources/message_box.h` replaces
  window-based `QMessageBox::exec()` with an in-window dimmed scrim and
  centered panel (`Yes`/`No`/`OK`/`Cancel`, default focus, Back = negative
  button). Qt temporarily lowers styled dialog windows on Android, so touches
  meant for a separate `QMessageBox` window went to the window underneath;
  the in-window overlay receives touch through the normal widget hit test.
- **Recent files list (Android)**: the welcome screen's recent clock button
  opened a `QMenu` popup whose items ignored touch taps on the emulator
  (hardware keyboard worked). On Android it now opens an in-window dimmed
  `RecentFilesOverlay` sheet (`turnaround_overlay_widget.cc`) with full-width
  touch rows; Back/Escape or a tap on the scrim closes it. Desktop keeps the
  original `QMenu`. `DocumentWindow::openRecentFile(const QString&)` shares
  the same unsaved-changes guard and Android display-name opening.
- **Back key with popup menus (Android)**: `AndroidBackKeyFilter` in `main.cc`
  catches `Qt::Key_Back` while `QApplication::activePopupWidget()` is set and
  closes the menu/combo popup on the press, so Back does not bubble up to Qt's
  unhandled-Back window close path. With no popup open, Back still reaches
  `DocumentWindow::closeEvent` (unsaved-changes prompt or quit).
- **Touch popups and component properties (Android)**: nested `QMenu` submenus
  and `QMenu` popups containing a `QWidgetAction` did not accept touch taps on
  the emulator (the property popup rendered blank). On Android the component
  property editor (Parts dock sliders button / part context menu) now opens in
  a scrollable `QDialog`, and `View > Texture Size` / `View > Painted Shading`
  are flattened into the View menu as direct actions. Desktop keeps the
  original popup and submenus.
- **Compact phone dock layout (Android)**: below 600 dp, Parts/Bones/Animations
  docks use a 200 dp minimum width, the Bones tree indentation and preview
  heights (104 dp each) shrink so the Skinned preview fits, and the Animations
  dock uses a 110 dp preview, 64 dp clip list, wrapped checkbox/sound rows and
  a flick-scrollable parameter area.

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
  On compact phones the docks use a 200 dp minimum width, the Bones dock
  shrinks the tree (8 dp indentation) and both previews to 104 dp, and the
  Animations dock shrinks the preview to 110 dp, caps the clip list at 64 dp,
  wraps the preview/sound checkboxes into a grid and makes the parameter area
  flick-scrollable. The turnaround shortcut overlay is clamped to the window
  width so it fits narrow screens. Verified on the 360x640 dp emulator: docks
  start hidden, all three open by touch beside a rendering canvas, the
  Skinned preview and animation controls are reachable, and the Parts property
  dialog scrolls. Larger-content dock comfort is still a device UX review item.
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

Verified on the x86_64 API 30 emulator (Downloads provider, `/sdcard/Download`):

- [x] Open a `.ds3` via DocumentsUI picker from the welcome `Open` button; the
      saved model (cube, node, front/side reference images) restored.
- [x] Save As via SAF create-document picker wrote `Untitled.ds3` (20,892 B).
- [x] Export OBJ wrote `Untitled.obj` (803 B), GLB wrote `Untitled.glb` (79,292 B,
      chunks logged by `glb_file.cc`), FBX wrote `Untitled.fbx` (104,482 B).
- [x] Front and side turnaround images picked via SAF into the editor and
      applied with `Use Image`.
- [x] Export FBX and WAVs: SAF tree picker created `Downloads/Dust3D` and the
      export wrote `Untitled.fbx` (186,645 B, binary FBX 7400 with Geometry,
      Model, Deformer, AnimationStack/Curve, Pose, Material, Texture) plus 8
      per-surface `Untitled_attack_*.wav` files (1.2 s mono 44.1 kHz 16-bit,
      105,884 B each, non-silent).

Still device-only checks:

- Export OBJ+MTL with texture files and large export runs; GLB+WAV and
  FBX+WAV folder export are verified on the emulator.
- Large files (>50 MB) streaming and cancellation behavior.
- Persistable `content://` grant survival across process restart and
  third-party providers (Drive) whose URIs use non-suffix document IDs.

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
- Back behavior verified on the emulator: with unsaved changes, Back opens the
  in-window discard prompt (No stays, Yes exits); with a popup menu open, Back
  dismisses the popup and keeps the app (`AndroidBackKeyFilter`); with the
  About window focused, Back closes that window and returns to the document.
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

The factory uses five static layers, an emulator smoke pass (x86_64 API 30,
SwiftShader software GPU), then a real-device pass:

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
6. **Emulator smoke pass** — x86_64 API 30 AVD (`hw.gpu.mode=swiftshader`,
   2 GB guest RAM), x86_64 Qt 6.7.3 test APK
   (`ANDROID_ABIS=x86_64`, same sources). Results below.
7. **Real-device smoke checklist** — arm64 hardware / device farm for vendor
   GPUs, multi-touch and audio.

### Emulator smoke results (2026-12-16, Android 11 API 30, SwiftShader GLES 3.0)

- [x] Install and launch: dark themed main window, no EGL context crash;
      About reports `OpenGL ES 3.0 (OpenGL ES 3.0 SwiftShader 4.0.0.1)` and
      `shader: OpenGL ES GLSL ES 3.00 core: false`.
- [x] Welcome preview renders the animated creatures with QOpenGLWidget
      (after disabling MSAA FBOs on Android, and without
      `WA_AlwaysStackOnTop`).
- [x] Welcome recent-files sheet opens on touch and tapping `Untitled.ds3`
      reopens the saved document; recent list survives force-stop/relaunch.
- [x] Turnaround editor: front + side images picked via SAF, compact phone
      tabs, discard-changes prompt, `Use Image` applies reference images to
      the canvas.
- [x] Main 3D canvas renders the mesh (ModelWidget) with wireframe lines;
      `Window > Bones` and `Window > Animations` docks open beside a
      still-rendering canvas; `Quadruped` template applied, skeleton mesh
      generated and Bones template preview renders the skeleton; 3D view drag
      orbits the camera.
- [x] `View > Toggle Wireframe` toggles mesh edge lines; Edit / Help / File
      menus render all items; `Help > About` shows live GL info and Back closes
      it.
- [x] Add node with `+` tool tap → mesh generated and cube rendered.
- [x] Save As (`Untitled.ds3`), Export OBJ/GLB/FBX, Export GLB and WAVs to a
      new `Downloads/Dust3D` SAF folder (`Quadruped.glb` written), then reopen
      `.ds3` via welcome `Open` / recent list and restore cube + images.
- [x] `File > Import Document...` SAF picker opened and importing
      `Untitled.ds3` merged its meshes (UV mapping generated for meshIds 2/3).
- [x] `File > New Window` opens a second window and Back returns to the
      previous one.
- [x] Unsaved-changes prompt on Back uses the in-window overlay; Yes/No taps
      work; Back dismisses an open popup menu instead of closing the app.
- [x] Immersive fullscreen (no status/navigation bars), 360x640 dp portrait.
- [x] Rig templates: every Bones Template choice (None, Biped, Bird, Fish,
      Insect, Quadruped, Snake, Spider) generated its skeleton mesh
      (`Rig skeleton mesh generated successfully`) and rendered the template
      preview; None clears it.
- [x] Bone assignment/skinning: with the Quadruped rig, Edit > Select All +
      Assign bound 5 edges to `Spine` (4392 combined vertices), range-select
      3 edges + Assign bound them to `Head` (6120 combined vertices); saved
      `.ds3` edges carry `boneName="Spine"`/`"Head"`; reload restored the
      bone tree (`Spine (2)`, `Head (3)`) and the Skinned preview rendered the
      skinned mesh.
- [x] Animation: Animations dock add clip (`QuadrupedAttack`, saved as
      `attack` 1.20 s / 40 frames), duplicate (`attack_copy`) and delete;
      preview generated 40 frames and rendered; play/pause toggled; timeline
      loop wrapped (thumb 394→456→510→558→606→394 px) and drag scrub changed
      the displayed frame (thumb 394→518 px, preview diff).
- [x] FBX+WAV export: §6.1 entry — non-empty binary FBX and 8 non-silent WAVs
      in `Downloads/Dust3D`, headers and chunks validated.
- [x] Paint/UV workflow: flattened View menu touch selected Texture Size
      1024 x 1024 and Painted Shading Medium; Parts property dialog changed
      Part Role Model→Paint, enabled Round ends and set Soft Edge 0.59; saved
      `.ds3` holds `textureSize="1024"`, `textureShading="0.700000"`,
      `target="Paint"`, `rounded="true"`, `paintSoftness="0.590000"`; UV
      mapping regeneration was logged; after force-stop/relaunch and opening
      the recent file, the property dialog showed Part Role Paint, Round ends
      checked and Soft Edge 0.59 with texture settings restored.
- [x] Touch layout fixes: compact 200 dp Parts/Bones/Animations docks show
      their full controls, the Parts property editor opens as a scrollable
      dialog, and View texture settings respond to touch.

Still not covered by the emulator pass (stay in the real-device checklist):
two-finger pan/pinch/twist, long-press context menus and nested context
submenus, two-finger gestures in the animation preview, audio playback, soft
keyboard input, the single-clip Export WAV button, rotation/background
lifecycle, Android 13+ Back path, third-party SAF providers and large-model
memory.

### Real-device smoke checklist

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
- [ ] Import Document, Save, recent files, persistable URIs across restart;
      unsaved-changes prompt on Back (test both Android ≤12 and Android 13+
      paths); process survives rotation and background/foreground.
- [ ] Phone portrait and landscape/tablet: docks open/close from `Window`
      menu; turnaround overlay fits.
- [ ] No storage/camera/mic permission prompts; picker uses Android's
      DocumentsUI.
- [ ] Large-model memory test (largeHeap; no OOM); export progress UI usable.
- [ ] Test on at least one Android 10–15 device and one Android 8/9 device if
      minSdk 23 support is claimed; record GPU/SoC and driver.

## 10. Risks and open items

| Risk | Impact | Mitigation / owner |
| --- | --- | --- |
| Real arm64 device not available | Vendor GPU drivers, multi-touch, audio and Android 13+ Back path are untested on hardware; emulator used SwiftShader GLES 3.0 | Emulator smoke passed (see §9); real-device checklist rows stay "Device check required" until run on arm64 hardware |
| MSAA QOpenGLWidget FBOs | Multisampled FBO resolve produced an empty texture on GLES (emulator SwiftShader), hiding all QOpenGLWidget content | `samples=0` on Android in `SceneWidget`, `ModelWidget`, `WorldWidget`; verified on emulator. Revisit on device if MSAA quality is needed |
| Qt Android dialog windows and popups | Separate `QMessageBox` windows did not receive touches; nested `QMenu` submenus and `QMenu` popups with embedded widgets ignored touch taps / rendered blank on the emulator | In-window `MessageBox` overlay + `AndroidBackKeyFilter`; scrollable `QDialog` for component properties; flat View texture actions on Android. Nested `Window > Dialogs` and long-press context submenus remain device checks |
| ES 3.0 lacks geometry shader | Wireframe uses thin lines instead of desktop thick lines | `monochrome_es.*` line path; acceptable parity, revisit with instanced quads if needed (gles-renderer) |
| Qt 6.7 Android target is arm64-v8a only | No 32-bit ARM or x86_64 emulator APK in this build | Add ABIs by installing matching Qt kits; document as packaging option (android-build) |
| Qt 6.7 content-URI edge cases (Download provider numeric IDs, suffix missing)` | Export/open filename handling | `AndroidPlatformBridge::displayName/completeBaseName`, device checks (android-platform) |
| 4 KB page alignment (Android 15) | NDK r26 and the Qt 6.7.3 prebuilt libs use 4 KB `PT_LOAD` alignment; Android 15 16 KB-page devices may warn/reject libs | verify_apk.py reports alignment as WARN; adding `-Wl,-z,max-page-size=16384` fixes our lib, full support needs Qt libs built for 16 KB (android-build) |
| Host Qt built for RHEL8 needs glib | qmake/androiddeployqt fail on minimal containers | sysroot libs documented and wired in `env.sh` (android-build) |
| Phone portrait layout | The desktop right dock (~350 dp) leaves too little room for the canvas on a 360–430 dp phone | Docks start hidden below 600 dp and open at 200 dp with compact previews/wrapped rows on phones; overlay width clamped; narrow-phone workflows verified on emulator, tablet/landscape and slider ergonomics remain G8 UX checks | input / lead |
| Multi-window/desktop-only drag & drop | Android has no desktop drag & drop | File flows use pickers; drag & drop remains for DeX/ChromeOS pointer setups |
| CLI batch mode (`-o`, `-paste-xml`, `-list-rigs`) | No launcher arguments on Android | Feature is desktop automation; files still open via picker. Not exposed in UI |
