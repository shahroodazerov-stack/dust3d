# Dust3D Android package source

This directory is the custom Android package source for Dust3D
(`ANDROID_PACKAGE_SOURCE_DIR`). `androiddeployqt` copies these files into its
build tree and fills the `%%INSERT_*%%` placeholders in `AndroidManifest.xml`
and `res/values/libs.xml`.

## Layout

| Path | Purpose |
| --- | --- |
| `AndroidManifest.xml` | Package `org.dust3d.app`, activity `org.dust3d.app.Dust3DActivity`, OpenGL ES 3.0 requirement, `largeHeap`, resizeable activity, icon/theme/splash metadata, Qt FileProvider. The `%%INSERT_PERMISSIONS%%` / `%%INSERT_FEATURES%%` placeholders are intentionally left out so `androiddeployqt` does not inject Qt's blanket CAMERA/RECORD_AUDIO/BLUETOOTH/INTERNET/WRITE_EXTERNAL_STORAGE permissions. |
| `src/org/dust3d/app/Dust3DActivity.java` | `QtActivity` subclass: applies the dark `AppTheme`, enables sticky immersive fullscreen, keeps the screen on while the app is in the foreground. |
| `res/values/strings.xml` | App label (`Dust3D`). |
| `res/values/colors.xml` | Colors mirrored from `application/sources/theme.cc`. |
| `res/values/styles.xml` | `AppThemeBase` / `AppTheme`, dark `Theme.Material.NoActionBar`. |
| `res/values-v28/styles.xml` | Draws into display cutouts (`shortEdges`). |
| `res/values-v31/styles.xml` | Android 12+ system splash screen colors and icon. |
| `res/values/libs.xml` | Qt library table template filled by `androiddeployqt` (do not remove placeholders). |
| `res/xml/qtprovider_paths.xml` | Paths for Qt's `FileProvider` (app files, cache, and external files dirs so exports can be shared). |
| `res/mipmap-anydpi-v26/ic_launcher*.xml` | Adaptive icons (background color, foreground logo, Android 13+ monochrome layer). |
| `res/mipmap-<density>/ic_launcher*.png` | Legacy square/round launcher icons at 48–192 px. |
| `res/mipmap-<density>/ic_launcher_foreground.png`, `ic_launcher_monochrome.png` | Adaptive background-foreground layers at 108–432 px. |
| `res/drawable-<density>/splash_logo.png`, `res/drawable/splash_screen.xml` | Qt in-app splash screen (dark background + centered logo), referenced by `android.app.splash_screen_drawable`. |
| `tools/generate_icons.py` | Regenerates every PNG icon/splash asset from `application/dust3d.icns` (needs Pillow). |

File open/save/export is implemented in C++ (`application/sources/android_platform_bridge.{h,cc}`) on top of Qt 6.7's Android Storage Access Framework file dialog helper and content-URI file engine; no custom Java bridge class is required.

## Requirements on the build

- `ANDROID_PACKAGE_SOURCE_DIR = $$PWD/android` in `application/application.pro`.
- Package name / Gradle namespace: `org.dust3d.app`.
- Minimum Android version: Qt's default (API 23) or higher; compile/target SDK from the Qt Android kit.
- No storage permissions are declared: file open/save/export uses the Storage
  Access Framework and app-specific directories.

## Behavior notes

- **Fullscreen**: `Dust3DActivity` hides the status and navigation bars with
  sticky immersive mode. Swiping from an edge reveals them temporarily. The
  bars are re-hidden on resume and focus change.
- **Screen on**: `FLAG_KEEP_SCREEN_ON` stays set because mesh generation and
  exports can run for several minutes.
- **Back button**: `android:enableOnBackInvokedCallback="false"` keeps the
  legacy key path so Qt receives `Qt::Key_Back` as `Qt::Key_Back`. Dust3D's
  existing window close handling (including the unsaved-changes prompt) is
  therefore used; the activity is not force-finished by Java code.
- **Splash**: Qt's in-app splash (`android.app.splash_screen_drawable`) shows
  the dark background and centered logo until the first frame renders. Android
  12+ additionally uses the system splash attributes in `values-v31`.
- **Themes**: `Dust3DActivity.onCreate` calls `setTheme(R.style.AppTheme)`
  before `super.onCreate` so `QtActivityBase` keeps the dark theme.
- **Rotation**: `configChanges` includes orientation/screenSize so the activity
  is not recreated; Qt resizes the widgets in place.

## Regenerating icons

```sh
python3 application/android/tools/generate_icons.py
```

Pillow is required (`pip install pillow`).
