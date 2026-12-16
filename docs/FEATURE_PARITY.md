# Feature Parity Matrix — Dust3D Desktop vs Android

This is the contract for "fully as-is, no compromises". Every desktop feature
from menu/panel/code inspection is listed with its Android mechanism, owner and
verification state. Update the **Status** and **Verification** columns as gates
and device checks run.

Status legend:

- **Implemented** — Android mechanism exists in source and is covered by
  `check_parity.py` / compile gate G2; runtime APK gate noted in Verification.
- **Verified (emulator)** — exercised end to end on the x86_64 Android 11
  (API 30) emulator with SwiftShader GLES 3.0 during the 2026-12-16 smoke
  pass; see `docs/ANDROID_PORT.md` §9 for what was observed. Real arm64 device
  coverage is still tracked by G8.
- **Device check required** — mechanism exists, but end-to-end behavior is only
  observable on a real Android device (no arm64 hardware in this sandbox, and
  the emulator cannot exercise multi-touch or vendor GPU drivers).
- **N/A** — desktop-only behavior that cannot exist on Android and is not part
  of the Android UI (must still work on desktop).
- **Open** — missing or broken; must be closed before "done".

Owners: `gles` = gles-renderer, `input` = touch-gestures, `platform` =
android-platform, `package` = android-package, `build` = android-build,
`factory` = factory-qa, `lead` = integration.

Verification codes: `G2` native compile, `G3` APK package, `G4`
`tools/factory/verify_apk.py`, `G5` `tools/factory/check_parity.py`, `G6`
glslangValidator, `G8` device smoke checklist in `docs/ANDROID_PORT.md` §9.

## 1. File and document lifecycle

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| New Window | `File > New Window` (Ctrl+N) opens an empty document window | Same menu action; Android task keeps multiple windows (Qt single activity, Qt handles window stack); Back applies per-window close | platform | Implemented | G2, G4, G8 |
| Open `.ds3` | `File > Open...` (Ctrl+O), native dialog | `AndroidPlatformBridge::openFile` → SAF picker (`All Files (*)`), returns `content://`; document parsed via `readFile` | platform | Verified (emulator) | G2, G4, G8 |
| Import Document | `File > Import Document...` merges another `.ds3` as a group | `AndroidPlatformBridge::openFile` + content-aware read/name helpers | platform | Verified (emulator: merged `Untitled.ds3`, new meshes generated) | G2, G8 |
| Save | `File > Save` (Ctrl+S); first save asks for path; overrides existing file | Saves to current `content://` target via `AndroidPlatformBridge::writeFile`; requests persistable write grant; Save As picker on first save | platform | Verified (emulator: File > Save overwrote `Downloads/Untitled.ds3` with rig bindings, animation and paint/UV settings; reload restored them) | G2, G4, G8 |
| Save As | `File > Save As...` | `AndroidPlatformBridge::saveFile` → SAF create-document picker, then stream write | platform | Verified (emulator) | G2, G8 |
| Save All | `File > Save All` saves modified windows | Same; each window writes its own path/URI | platform | Implemented / Device check required | G2, G8 |
| Recent files | File menu list of recent `.ds3` paths, clear entries | Stored via `QSettings`; entries are local paths or persisted SAF URIs; `displayName` shown; clear action unchanged; welcome screen recent list is an in-window touch sheet on Android | platform | Verified (emulator: File menu list + welcome sheet opens saved `.ds3` on touch) | G2, G8 |
| Unsaved-changes guard | Prompt on close/new/open/quit if modified | `MessageBox` in-window dimmed overlay (touch reaches buttons); Back routes through Qt window-close handling on all versions (KeyEvent on ≤12, `onBackPressed` re-dispatch on 13+, `enableOnBackInvokedCallback=false`) | package / platform | Verified (emulator) | G2, G8 |
| Reopen after app restart | Recent file paths/`content://` URIs remain usable | `requestPersistableWriteAccess` calls `takePersistableUriPermission` for picked URIs | platform | Verified (emulator: recent list after force-stop reopened saved `.ds3`) / Device check required (third-party providers) | G8 |
| Drag & drop `.ds3`/image files | Drop on window opens/imports/turnaround | Not available for touch; pointer/DeX drag-and-drop still handled by existing code (`setAcceptDrops(true)`) | platform | N/A (touch) / Implemented (pointer) | G2, G8 |
| Quit | `File > Quit` (Ctrl+Q) with async work shutdown | Menu action; unaccepted Back closes the window through Qt's close path with the unsaved-changes prompt; background workers are cancelled on last-window close | platform / package | Implemented / Device check required | G2, G8 |

## 2. Export and output

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| Export OBJ | `Export as OBJ...` writes `.obj` + `.mtl` | Staged in app cache, then `AndroidPlatformBridge::saveFile` + `copyLocalFileToPath` for both files | platform | Verified (emulator) | G2, G8 |
| Export GLB | `Export as GLB...` writes binary glTF | Staged in cache, then SAF create-document + copy | platform | Verified (emulator) | G2, G8 |
| Export FBX | `Export as FBX...` writes binary FBX | Staged in cache, then SAF create-document + copy | platform | Verified (emulator) | G2, G8 |
| Export GLB and WAVs | Pick directory; writes `.glb` + per-clip `.wav` files | `AndroidPlatformBridge::selectDirectory` (SAF tree picker) + `copyDirectoryContentsToPath`; `completeBaseName` handles content URI names | platform | Verified (emulator: `Downloads/Dust3D` folder created via SAF tree picker, `Quadruped.glb` written) | G2, G8 |
| Export FBX and WAVs | Pick directory; writes `.fbx` + `.wav` files | Same directory export bridge | platform | Verified (emulator: SAF tree picker created `Downloads/Dust3D`, wrote `Untitled.fbx` 186,645 B binary FBX 7400 and 8 per-surface 1.2 s mono 44.1 kHz WAVs, 105,884 B each, non-silent) | G2, G8 |
| Export progress | `ExportProgressWidget` modal with progress | Same widget; export runs on worker threads; screen kept awake by activity flag | platform / package | Implemented | G2, G8 |
| Textures/material maps | GLB/FBX embed colour, normal, metalness/roughness/AO maps | Same `GlbFileWriter`/`FbxFile`/`UvMapGenerator` writes images into staged files | gles / platform | Implemented | G2, G8 |
| Export WAV (single clip) | Animation panel `Export WAV` saves procedural sound | `AndroidPlatformBridge::saveFile` + content write | platform | Implemented / Device check required | G2, G8 |
| Batch CLI export | Desktop `-o out.glb file.ds3` headless mode | No command-line launcher on Android; same code path remains for desktop | platform | N/A | Desktop CI |
| `-list-rigs` CLI | Prints rig XML templates | Desktop-only automation, remains on desktop | platform | N/A | Desktop CI |

## 3. Canvas and modeling

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| 3D viewport rendering | OpenGL 3.3 core model/scene/world views with textures, PBR-style lighting, shadow map, outline | GLES 3.0 context; `*_es` shaders (model, monochrome, scene_model, scene_ground, scene_outline, shadow_map, world_model, world_ground); single-sampled FBOs on Android (MSAA resolve fixed) | gles | Verified (emulator) | G2, G4, G6, G8 |
| Camera orbit | Left-drag on canvas; keyboard modifiers change behavior | One-finger drag via `TouchGestureHelper` → `touchOrbit`; two-finger twist also orbits | input | Verified (emulator: one-finger orbit) / Device check required (two-finger) | G2, G8 |
| Camera pan | Shift+left-drag / middle-drag; Alt+drag moves view | Two-finger drag → `touchPan` | input | Implemented / Device check required | G2, G8 |
| Camera zoom | Mouse wheel; pinch on touch | Pinch → zoom steps (`handleTouchPinch`); mouse wheel unchanged | input | Implemented / Device check required | G2, G8 |
| Node/edge/face editing on canvas | Pointer/radius/X/Y/Z toolbar tools, add/move/scale/rotate nodes, faces, edges; mouse hover previews | Single-finger touch replays press/hover/move/release/click into existing canvas mouse handlers; toolbar buttons unchanged | input | Verified (emulator: add node) / Device check required (move/scale/rotate) | G2, G8 |
| Selection (click, box, add/remove with Ctrl) | Mouse click/box selection | Tap selects; drag selects/moves as mouse; double-tap activates; multi-select via long-press menu where provided | input | Implemented / Device check required | G2, G8 |
| Context menus (canvas, parts, bones) | Right-click menus | Long-press (600 ms) sends synthetic context-menu event at finger | input | Implemented / Device check required | G2, G8 |
| Undo / Redo | Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y, Edit menu | Menu actions + `SkeletonGraphicsWidget` shortcuts; touch users use Edit menu | input / platform | Implemented | G2, G8 |
| Cut / Copy / Paste / Delete | Ctrl+X/C/V, Del; Edit menu | Same actions (Edit menu) and internal clipboard; text clipboard uses Qt | input / platform | Implemented | G2, G8 |
| Select All | Ctrl+A; Edit menu | Edit menu action | input / platform | Implemented | G2, G8 |
| Add Human Head | Edit menu inserts built-in `human_head.glb` | Same action; GLB embedded in qrc, read via `QFile(":/resources/human_head.glb")` | platform | Implemented | G2, G8 |
| Toggle Wireframe | View menu / `W` | Menu action / hardware keyboard; GLES `monochrome_es` line program (see design §4.3) | gles / input | Verified (emulator) | G2, G4, G8 |
| Toggle Rotation | View menu / `R` animates turntable | Same timer/rendering | input | Implemented | G2, G8 |
| Toggle Color | View menu switches render colour mode | Same shader/uniforms | input / gles | Implemented | G2, G8 |
| Texture Size | View > Texture Size (Default, 256, 512, 1024, 2048, 4096) | Same actions; on Android flattened directly into View menu because nested menu popups ignored touch; atlas generation is CPU-side | platform | Verified (emulator: 1024 x 1024 selected by touch, saved `textureSize="1024"`, survived app restart) | G2, G8 |
| Painted Shading | View > Painted Shading (Off/Light/Medium/Strong) | Same actions; flattened into View menu on Android; CPU texture bake | platform | Verified (emulator: Medium selected by touch, saved `textureShading="0.700000"`, survived restart and regenerated UV atlas) | G2, G8 |
| Wireframe (skeleton) rendering | Desktop thick lines via geometry shader | ES 3.0 line program (no geometry shader); colors/alpha preserved | gles | Implemented | G2, G6, G8 |
| Scene shadow map / outline | OpenGL 3.3 shadow pass + inverted hull outline | ES 3.0 depth-texture shadow shader + outline shader | gles | Implemented | G2, G4, G6, G8 |
| Offscreen preview renders | `QOffscreenSurface` renders thumbnails during generation | `ModelOffscreenRender` picks ES shaders on GLES contexts; runs on worker thread | gles | Device check required | G2, G8 |

## 4. Components, parts and properties

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| Parts list panel | `Window > Parts` dock with component previews/breadcrumb | Standard dock + `PreviewGridView` touch (drag scroll, tap select, double-tap open, long-press menu); Android properties button opens a scrollable `QDialog` | input / platform | Verified (emulator: dock opens at 200 dp, tile select and property dialog) / Device check required (long-press context menu) | G2, G8 |
| Part grouping | Context menu: Make group / Ungroup / Move To Begin/Previous/Next/End | Long-press context menu in parts list | input | Implemented / Device check required | G2, G8 |
| Part roles | Model, Cut Face, Stitching Line, Stitching Loop, Imported Model, Paint, Hair | Component property combo box in scrollable Android property dialog / desktop popup and context submenu | platform | Verified (emulator: Model→Paint selected by touch, saved `target="Paint"`, restored after restart) | G2, G8 |
| Part visibility / lock / link | Toolbar buttons + shortcuts L/H/J toggle | Same toolbar buttons; touch accessible | input / platform | Implemented | G2, G8 |
| Part selection from list | Toolbar "select them on canvas" | Same button; canvas touch selection works | input | Implemented | G2, G8 |
| Deform (unify/mirror, rotation) | Component properties group | Same widgets (drag/scroll/tap work through Qt touch→mouse synthesis) | platform | Implemented | G2, G8 |
| Thickness / width | Float fields with sliders | Same; soft keyboard for numeric entry | platform | Implemented / Device check required | G2, G8 |
| Subdivision / chamfer / round end / hard edges / extra rings | Checkboxes in component properties | Same | platform | Implemented | G2, G8 |
| Cut Face cutoff | Float field when role is Cut Face | Same | platform | Implemented | G2, G8 |
| Normal smooth group | Float field + smooth options | Same | platform | Implemented | G2, G8 |
| Material (metallic/roughness/glow) | Sliders in Material group | Same touch-draggable sliders | platform | Implemented | G2, G8 |
| Texture detail | Float setting | Same | platform | Implemented | G2, G8 |
| Paint options | Round ends, soft edge | Same widgets in scrollable Android property dialog | platform | Verified (emulator: Round ends checked + Soft Edge 0.59, saved `rounded="true" paintSoftness="0.590000"`, saved value restored after restart) | G2, G8 |
| Hair options | Strands, thickness, tip, hug | Same | platform | Implemented | G2, G8 |
| Ornament | None/Knotwork/Braid/Diamonds/Strands, colour picker, size, relief | Same widgets; `QColorDialog` works on Android | platform | Implemented / Device check required | G2, G8 |
| Equipment slot/variant | Slot line edit + variant | Same; soft keyboard | platform | Implemented | G2, G8 |
| Texture image import | Component property image picker | `AndroidPlatformBridge::openFile/loadImage`; paint CSS/colour controls unchanged | platform | Implemented / Device check required | G2, G8 |
| Import GLB model | Choose `.glb` for Imported Model / add human head | SAF picker `openFile(..., "GLB Files (*.glb)", true)` → `GlbForever::add` | platform | Implemented / Device check required | G2, G8 |
| Close front/back/side (imported model fit) | Checkboxes | Same | platform | Implemented | G2, G8 |
| Target segments | Field | Same | platform | Implemented | G2, G8 |
| Component preview grid | Thumbnails of parts/components; click/double-click context menu | `ComponentPreviewGridWidget` inherits touch-enabled `PreviewGridView` | input | Implemented / Device check required | G2, G8 |
| Component breadcrumb | Navigate nested parts | Same widget | input | Implemented | G2, G8 |
| Mesh generation | Background worker generates mesh/UV atlas; mtime/progress spinners | Same threads; QtWaitingSpinner; large heap; keep-screen-on | platform / package | Verified (emulator: mesh + `UV mapping generation done` logged after node/paint edits and on document reload) / Device check required (large models) | G2, G8 |
| Wrap modifier quad remesh | AutoRemesher core (Eigen) | Cross-compiled for arm64; same algorithms | build | Implemented | G2, G8 |
| Turnaround background image | `Change Background Image...`, `Erase Background Image`, editor crop | `AndroidPlatformBridge::openFile/loadImage`; editor dialogs use bridge | platform | Verified (emulator: front+side pick, crop, Use Image, discard prompt) | G2, G8 |

## 5. Rigging and bones

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| Rig templates | Bone panel Template combo: None, Biped, Bird, Fish, Insect, Quadruped, Snake, Spider (XML from `Document::rigTemplateFiles()`) | Same; templates compiled in qrc, parsed identically | platform | Verified (emulator: all 8 choices applied; each generated skeleton mesh and rendered the template preview, None resets) | G2, G8 |
| Bone list/properties | `Window > Bones` dock, add/rename bone, properties | Same dock/widgets; compact phone layout shows tree + both previews | platform | Verified (emulator: Bones tree shows saved `Spine (2)` / `Head (3)` bindings after reload, Template and Skinned previews render) / Device check required (add/rename) | G2, G8 |
| Assign selected edges to bone | Button "Assign Selected Edges (Enter)" | Same button; select edges on canvas by tap/drag | input / platform | Verified (emulator: assigned 5 edges to `Spine` (4392 combined vertices) then 3 edges to `Head` (6120 combined vertices); saved `.ds3` edges carry `boneName="Spine"/"Head"`) | G2, G8 |
| Select bone edges | Button | Same | input | Implemented | G2, G8 |
| Clear assignments / chain assignments | Context menu in bone panel | Long-press not needed (button/menu click); works with touch | input | Implemented | G2, G8 |
| Skinning / skeleton mesh | Background `RigSkeletonMeshWorker` | Same threaded code | build | Verified (emulator: `Rig skeleton mesh generated successfully` and `Actual rig mesh updated with N combined vertices`; Skinned preview renders on touch-opened Bones dock) | G2, G8 |
| IK handle drag | Mouse drag on canvas moves bones via CCD IK | Single-finger drag replays mouse press/move/release in `SkeletonGraphicsWidget` | input | Implemented / Device check required | G2, G8 |
| Bone shortcuts (add/move/rotate, bracket radius, Delete) | Keyboard shortcuts in canvas | Hardware keyboard only; equivalent menu/panel buttons available; document as device UX check | input | Implemented (pointer/keyboard) / Device check required | G2, G8 |

## 6. Animation and audio

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| Animation catalog | Per-species clips (biped ~60, bird, fish, insect, quadruped, snake, spider) selectable/rendered | Same catalog in `dust3d/animation`, CPU evaluation | build | Implemented | G2, G8 |
| Add / delete / duplicate clip | Animation panel buttons | Same buttons; compact layout fits combo + add/delete/duplicate | platform | Verified (emulator: add `QuadrupedAttack` saved as clip `attack`; duplicate created `attack_copy`; delete removed copy) | G2, G8 |
| Clip parameters | Name, duration, frame count, per-clip params | Same spin boxes/fields in flick-scroll parameter area | platform | Verified (emulator: Name/Duration 1.20 s/Frame Count 40 and per-clip sliders shown for saved clip) | G2, G8 |
| 3D preview + playback | `WorldWidget` + frame timer; play/pause; scrub slider | Touch orbit/pan/pinch/twist on `WorldWidget`; slider/play buttons direct touch | input / platform | Verified (emulator: 40-frame preview rendered, play/pause, timeline thumb advanced and looped, drag scrub moved frame) / Device check required (two-finger preview gestures) | G2, G8 |
| Procedural audio preview | `QAudioSink` plays generated sound; "Play sound effects" checkbox; surface material combo | Qt Multimedia Android backend; no audio permission needed for playback; verify output device | platform | Implemented / Device check required | G2, G8 |
| Export WAV | Save dialog → `.wav` | SAF create-document + `writeFile` | platform | Implemented / Device check required | G2, G8 |
| GLB/FBX with WAVs | Directory picker → model + WAVs | SAF tree picker + directory bridge | platform | Verified (emulator: GLB+WAVs earlier; FBX+WAVs wrote binary FBX 7400 + 8 WAVs into `Downloads/Dust3D`) | G2, G8 |
| Export animation worker | Background `ExportAnimationWorker`, progress widget | Same; screen stays awake | platform | Implemented | G2, G8 |

## 7. UV, texture and painting

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| UV unwrap / chart packing | `uv_map_generator`, `chart_packer`, max-rect packer | Portable core, cross-compiled | build | Verified (emulator: `UV mapping generation done` logged after mesh/paint edits and on document reload) | G2, G8 |
| Procedural texture / surface pattern / paint | `surface_pattern`, `surface_paint`, cloth folds, procedural noise | Portable core, cross-compiled; Paint parts edited via property dialog | build / platform | Verified (emulator: Paint part created via Part Role, saved/reloaded, UV atlas regenerated with shaded/painted settings) | G2, G8 |
| Ornament generation | Knotwork/Braid/Diamonds/Strands into normal map | Portable core + property widgets | platform | Implemented | G2, G8 |
| Texture atlas preview / editor | `SceneWidget`, `TurnaroundImageEditorDialog`, preview overlays | ES shaders + bridge image load; touch gestures in scene view | gles / input / platform | Implemented / Device check required | G2, G8 |
| Painted shading bake | View menu setting | CPU core; flat View menu item on Android | platform | Verified (emulator: Medium 0.7 baked/saved, restored after restart) | G2, G8 |
| Texture size bake | View menu setting | CPU core; flat View menu item on Android | platform | Verified (emulator: 1024 atlas size saved, restored after restart) | G2, G8 |

## 8. Window, dialogs and help

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| Docks (Parts/Bones/Animations) | `Window` menu toggles, dockable panels | QDockWidget tabs on Android; start hidden on phone-width screens (<600 dp), reopen from `Window` menu at 200 dp with compact layouts; close button hides again | platform / lead | Verified (emulator: Parts/Bones/Animations docks open by touch; Bones shows tree + Template/Skinned previews, Animations shows combo/buttons/preview/timeline/parameters, Parts property button opens editor) / Device check required (dock editing controls) | G2, G8 |
| Dialogs menu | Lists open non-modal dialogs | Same | platform | Implemented | G2, G8 |
| Debug log dialog | `Window > Debug` opens `LogBrowserDialog`, log file in home dir | Log path under standard/home dir on Android; SAF save; content-aware read | platform | Implemented / Device check required | G2, G8 |
| Replay Steps window | `Window > Replay Steps` re-executes workflow steps | Same widgets; functions CPU-side | platform | Implemented | G2, G8 |
| About dialog | `Help > About` with version/links | Same dialog; ES/GL info from live context | gles / platform | Verified (emulator: shows GLES 3.0 live info; Back closes) | G2, G8 |
| Links (Homepage, Issues, Donate, Contributors, Supporters, Acknowledgements) | `QDesktopServices::openUrl` opens browser | Android Intent via Qt; no INTERNET permission needed in app | platform | Implemented / Device check required | G2, G8 |
| Keyboard shortcuts help | `Help > Keyboard Shortcuts...` | Same dialog; hardware keyboards work | platform | Implemented | G2, G8 |
| Menu bar access on touch | Desktop menu bar | Qt Widgets menu bar on Android (non-native on Android); tap opens File/Edit/View/Window/Help menus; View texture choices flattened on Android; Back dismisses an open popup | package / input | Verified (emulator: top-level items and flattened View choices respond to touch; nested submenus such as Window > Dialogs remain device-check) | G8 |

## 9. Settings, input and platform integration

| Feature | Desktop behavior | Android mechanism | Owner | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| Preferences | `Preferences::instance()` via `QSettings` (recent files, geometry, etc.) | `QSettings` on Android (INI in app data/shared prefs) | platform | Implemented / Device check required | G2, G8 |
| Settings window geometry/state save/restore | `saveGeometry`/`restoreGeometry` | Same; rotation/resizes handled by Qt | platform | Implemented / Device check required | G8 |
| Soft keyboard for text fields | Hardware keyboard | Android IME with `adjustResize|stateHidden`; numeric spin boxes | package / platform | Device check required | G8 |
| Immersive fullscreen | Desktop window frame | Sticky immersive bars hidden/revealed by edge swipe | package | Verified (emulator) | G2, G8 |
| Screen stays on during long jobs | Desktop always on | `FLAG_KEEP_SCREEN_ON` in `Dust3DActivity` | package | Implemented / Device check required | G2, G8 |
| Back button | N/A (Esc closes overlays) | `enableOnBackInvokedCallback=false`; `Dust3DActivity.onBackPressed` re-dispatches KEYCODE_BACK to Qt on Android 13+; unaccepted Back reaches `handleCloseEvent` → unsaved prompt; `AndroidBackKeyFilter` closes an open popup menu first | package / lead | Verified (emulator: unsaved prompt, menu dismiss, About close) | G2, G8 |
| Rotation | Desktop resizable window | `configChanges` prevents recreate; Qt resizes widgets; layouts adapt | package | Device check required | G8 |
| App icon, splash, dark theme | Desktop icon/window theme | Adaptive/legacy/round/monochrome icons, splash drawable, dark Material theme matching `theme.cc` | package | Implemented | G2, G4 |
| App label & version | Dust3D 1.1.7 | Manifest label `@string/app_name` = Dust3D; versionName 1.1.7, versionCode 10107 | package / build | Implemented | G4 |
| Permissions | N/A | None declared; SAF grants per-document access | package | Implemented | G4, G5 |
| OpenGL ES 3.0 requirement | Desktop OpenGL 3.3 | `<uses-feature glEsVersion="0x00030000" required="true">` | package | Implemented | G4 |
| Large memory models | Desktop RAM | `android:largeHeap="true"`; no leak regressions | package | Device check required | G8 |
| Multi-touch gestures | Mouse + wheel + modifiers | `TouchGestureHelper` (tap, double tap, long press, drag, two-finger pan/pinch/twist) | input | Implemented / Device check required | G2, G8 |
| Mouse / hardware keyboard | Full desktop input | Still works where pointer/keyboard attached (DeX, tablets, emulators) | input | Device check required | G8 |
| Phone/tablet layout ergonomics | Desktop window sizes | Resizable widgets; right docks auto-hidden below 600 dp and open at 200 dp with compact preview heights/wrapped rows; turnaround overlay clamped; scrollable property dialog; no feature removed | input / lead | Verified (emulator 360x640 dp portrait: full Bones/Animations/Parts workflows) / Device check required (tablet/landscape) | G2, G8 |

## 10. Android platform gaps and honest trade-offs

| Item | Detail | Decision | Owner |
| --- | --- | --- | --- |
| Wireframe thickness | GLES 3.0 has no geometry shaders; desktop's `monochrome_core.geom` thick lines are replaced by `monochrome_es` line primitives (identical to the existing WASM path). Line visibility/colours are preserved, physical thickness is driver-default. | Accepted parity trade-off for ES 3.0; revisit with instanced quad expansion if device testing shows it matters. | gles |
| CLI batch mode | `-o`, `-paste-xml`, `-toggle-color`, `-list-rigs` need launcher arguments. Android launches activities, not command lines. | Desktop automation stays desktop-only; Android uses pickers/UI. | platform |
| Desktop drag & drop | Touch devices have no OS drag-and-drop from file manager. Drop handlers remain for pointer/DeX usage. | File picking via SAF covers the feature. | platform |
| Recent files persistence | SAF URIs from third-party providers may not be persistable; Qt Download provider URIs use numeric document IDs (`QFileInfo::suffix()` empty). | Persistable permission requested; `displayName()/completeBaseName()` handle URI naming; verify on device. | platform |
| ABI coverage | Only `arm64-v8a` Qt kit is installed in the sandbox; no x86_64 emulator or 32-bit ARM APK. | `ANDROID_ABIS=arm64-v8a`; more ABIs can be added by installing matching Qt 6.7.3 kits. | build |
| Emulator/device testing | x86_64 API 30 SwiftShader emulator pass done; no arm64 device in sandbox. | Static gates + emulator smoke (`docs/ANDROID_PORT.md` §9) + device checklist; hardware-only rows stay "Device check required". | factory / lead |
| 16 KB page size (Android 15) | NDK r26 defaults to 4 KB segment alignment unless built with `-Wl,-z,max-page-size=16384`; `verify_apk.py` reports alignment as WARN. | Check report; add link flag if target devices require 16 KB pages. | build |
| Host Qt glib dependency | Qt 6.7.3 host tools are RHEL8 builds needing `libglib-2.0.so.0`. | `env.sh`/sysroot libs or install `libglib2.0-0t64`. | build |
| Multi-window desktop expectations | Qt Android uses one Activity; "New Window" opens additional Qt windows inside it. | Same document windows/menus; verify task switching/Back behavior on device. | package / platform |
