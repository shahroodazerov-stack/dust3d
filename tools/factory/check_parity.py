#!/usr/bin/env python3
"""Static parity checks for the Dust3D Android port.

Runs without an APK or Android device. Verifies that the Android build wiring,
GLES shader coverage, qrc registration, the Android package source, platform
bridge integration and permission policy are in place. Standard library only.

Usage:
    python3 tools/factory/check_parity.py [--repo-root PATH] [--json PATH] [--quiet]

Exit code: 0 when there are no FAIL results (WARN/SKIP allowed), 1 otherwise.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

VERSION = "1.0"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
PACKAGE_NAME = "org.dust3d.app"
ACTIVITY_NAME = "org.dust3d.app.Dust3DActivity"

PASS, FAIL, WARN, SKIP = "PASS", "FAIL", "WARN", "SKIP"

# Programs that load shaders and the ES 3.00 shader resources they must select
# when running on OpenGL ES. Listed as (source file, [mandatory shader names]).
ES_SHADER_EXPECTATIONS = {
    "model_opengl_program.cc": ["model_es.vert", "model_es.frag"],
    "monochrome_opengl_program.cc": ["monochrome_es.vert", "monochrome_es.frag"],
    "scene_opengl_program.cc": ["world_model_es.vert", "scene_model_es.frag"],
    "scene_ground_opengl_program.cc": ["world_ground_es.vert", "scene_ground_es.frag"],
    "scene_outline_opengl_program.cc": ["scene_outline_es.vert", "scene_outline_es.frag"],
    "shadow_opengl_program.cc": ["shadow_map_es.vert", "shadow_map_es.frag"],
    "world_opengl_program.cc": ["world_model_es.vert", "world_model_es.frag"],
    "world_ground_opengl_program.cc": ["world_ground_es.vert", "world_ground_es.frag"],
}

# Desktop file flows that must go through the Android platform bridge.
BRIDGE_CONSUMERS = [
    "document_window.cc",
    "component_property_widget.cc",
    "animation_manage_widget.cc",
    "log_browser_dialog.cc",
    "turnaround_image_editor_dialog.cc",
]

DISALLOWED_PERMISSIONS = [
    "android.permission.CAMERA",
    "android.permission.RECORD_AUDIO",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_COARSE_LOCATION",
    "android.permission.READ_EXTERNAL_STORAGE",
    "android.permission.WRITE_EXTERNAL_STORAGE",
    "android.permission.MANAGE_EXTERNAL_STORAGE",
    "android.permission.INTERNET",
    "android.permission.BLUETOOTH",
    "android.permission.BLUETOOTH_CONNECT",
]


class Results:
    def __init__(self, quiet=False) -> None:
        self.items = []
        self.quiet = quiet

    def add(self, status: str, group: str, name: str, detail: str = "") -> None:
        self.items.append({"status": status, "group": group, "name": name, "detail": detail})
        if not self.quiet:
            line = f"[{status:4}] {group}: {name}"
            if detail:
                line += f" — {detail}"
            print(line)

    def count(self, status: str) -> int:
        return sum(1 for item in self.items if item["status"] == status)

    @property
    def failed(self) -> bool:
        return self.count(FAIL) > 0


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def check_build_wiring(root: Path, results: Results) -> None:
    group = "build"
    pro_path = root / "application/application.pro"
    pro = read_text(pro_path)
    if not pro:
        results.add(FAIL, group, "application.pro readable", str(pro_path))
        return
    results.add(PASS, group, "application.pro readable", f"{len(pro.splitlines())} lines")

    android_block = re.search(r"^android\s*\{(.*?)^\}", pro, re.M | re.S)
    if not android_block:
        results.add(FAIL, group, "android qmake scope", "missing `android { ... }` block")
        android_text = ""
    else:
        android_text = android_block.group(1)
        results.add(PASS, group, "android qmake scope", "android { } block found")

    for label, pattern in (
        ("ANDROID_PACKAGE_SOURCE_DIR", r"ANDROID_PACKAGE_SOURCE_DIR\s*=\s*\$\$PWD/android"),
        ("ANDROID_ABIS arm64-v8a", r"ANDROID_ABIS\s*[+*]?=\s*[^\n]*arm64-v8a"),
        ("PLATFORM = Android", r'PLATFORM\s*=\s*"Android"'),
        ("ANDROID_MIN_SDK_VERSION", r"ANDROID_MIN_SDK_VERSION\s*="),
    ):
        haystack = android_text if "PLATFORM" in label or "ABIS" in label else pro
        results.add(PASS if re.search(pattern, haystack) else FAIL, group, f"pro {label}",
                    "present" if re.search(pattern, haystack) else "missing in application.pro")

    # New Android-specific C++ sources must be registered.
    src_dir = root / "application/sources"
    for stem in ("android_platform_bridge", "touch_gesture_helper"):
        header = src_dir / f"{stem}.h"
        source = src_dir / f"{stem}.cc"
        if header.exists() or source.exists():
            in_pro = stem in pro
            results.add(PASS if in_pro else FAIL, group, f"{stem} registered in pro",
                        "referenced" if in_pro else f"{stem}.h/.cc exists but is not listed in application.pro")
        else:
            results.add(SKIP, group, f"{stem} registered in pro", "files not present yet")

    # Any extra *android*.cc source in application/sources must be wired in.
    for extra in sorted(src_dir.glob("*android*.cc")):
        stem = extra.stem
        results.add(PASS if stem in pro else FAIL, group, f"{extra.name} registered in pro",
                    "referenced" if stem in pro else "source exists but is not listed in application.pro")
    for extra in sorted(src_dir.glob("*android*.h")):
        stem = extra.stem
        results.add(PASS if stem in pro else WARN, group, f"{extra.name} header in pro",
                    "referenced" if stem in pro else "header exists but is not listed in application.pro")

    scripts = {
        "ci/android/env.sh": True,
        "ci/android/build_apk.sh": True,
        "ci/android/install_toolchain.sh": True,
        ".github/workflows/android.yml": False,
    }
    for rel, need_exec in scripts.items():
        path = root / rel
        if not path.is_file():
            results.add(FAIL, group, f"{rel} exists", "missing")
        elif need_exec and not os.access(path, os.X_OK):
            results.add(WARN, group, f"{rel} executable", "not executable (run via bash is fine)")
        else:
            results.add(PASS, group, f"{rel} exists", "")


def check_shaders(root: Path, results: Results) -> None:
    group = "shaders"
    shader_dir = root / "application/shaders"
    qrc_path = root / "application/resources.qrc"
    src_dir = root / "application/sources"

    disk_shaders = {p.name for p in shader_dir.glob("*") if p.suffix in (".vert", ".frag", ".geom")} if shader_dir.is_dir() else set()
    results.add(PASS if disk_shaders else FAIL, group, "shader directory",
                f"{len(disk_shaders)} shader files on disk")

    qrc_entries = set()
    if not qrc_path.is_file():
        results.add(FAIL, group, "resources.qrc readable", "missing")
    else:
        try:
            tree = ET.parse(qrc_path)
            for elem in tree.iter("file"):
                text = (elem.text or "").strip()
                if text.startswith("shaders/"):
                    qrc_entries.add(Path(text).name)
            results.add(PASS, group, "resources.qrc parses", f"{len(qrc_entries)} shader entries")
        except ET.ParseError as exc:
            results.add(FAIL, group, "resources.qrc parses", str(exc))
    missing_on_disk = sorted(qrc_entries - disk_shaders)
    missing_in_qrc = sorted(disk_shaders - qrc_entries)
    results.add(PASS if not missing_on_disk else FAIL, group, "qrc shader targets exist on disk",
                "all present" if not missing_on_disk else "missing: " + ", ".join(missing_on_disk))
    results.add(PASS if not missing_in_qrc else FAIL, group, "all shader files in resources.qrc",
                "all registered" if not missing_in_qrc else "not in qrc: " + ", ".join(missing_in_qrc))

    # Every active :/shaders/... literal in C++ must resolve. Strip comments so
    # disabled code (e.g. fbx_file.cc's commented-out ShaderGraph blob) is ignored.
    referenced = {}
    literal_re = re.compile(r":/shaders/([A-Za-z0-9_.-]+\.(?:vert|frag|geom))")
    block_comment_re = re.compile(r"/\*.*?\*/", re.S)
    line_comment_re = re.compile(r"//[^\n]*")
    for source in sorted(src_dir.glob("*.cc")) + sorted(src_dir.glob("*.h")):
        text = block_comment_re.sub("", read_text(source))
        text = line_comment_re.sub("", text)
        for name in literal_re.findall(text):
            referenced.setdefault(name, []).append(source.name)
    unresolved = sorted(name for name in referenced if name not in disk_shaders)
    unregistered = sorted(name for name in referenced if name in disk_shaders and name not in qrc_entries)
    results.add(PASS if not unresolved else FAIL, group, "referenced shader files exist",
                f"{len(referenced)} shader resources referenced" if not unresolved
                else "missing files: " + ", ".join(unresolved))
    results.add(PASS if not unregistered else FAIL, group, "referenced shaders registered in qrc",
                "all registered" if not unregistered else "missing from qrc: " + ", ".join(unregistered))

    # ES variants: each program must reference its ES shader set and each ES
    # shader must declare #version 300 es.
    for program, required in ES_SHADER_EXPECTATIONS.items():
        text = read_text(src_dir / program)
        if not text:
            results.add(FAIL, group, f"{program} present", "missing source file")
            continue
        missing_refs = [name for name in required if f"shaders/{name}" not in text]
        results.add(PASS if not missing_refs else FAIL, group, f"{program} loads ES shaders",
                    "loads " + ", ".join(required) if not missing_refs
                    else "missing references to: " + ", ".join(missing_refs))
        missing_files = [name for name in required if not (shader_dir / name).is_file()]
        if missing_files:
            results.add(FAIL, group, f"{program} ES files exist", "missing: " + ", ".join(missing_files))

    es_files = sorted(p for p in shader_dir.glob("*_es.*") if p.suffix in (".vert", ".frag", ".geom")) if shader_dir.is_dir() else []
    bad_versions, bad_precision = [], []
    for path in es_files:
        text = read_text(path)
        if not re.search(r"^\s*#version\s+300\s+es\b", text, re.M):
            bad_versions.append(path.name)
        if not re.search(r"precision\s+(highp|mediump)\s+float\s*;", text):
            bad_precision.append(path.name)
    results.add(PASS if es_files and not bad_versions else FAIL, group, "ES shaders declare #version 300 es",
                f"{len(es_files)} ES shaders" if es_files and not bad_versions
                else ("missing ES shaders" if not es_files else "bad header: " + ", ".join(bad_versions)))
    results.add(PASS if not bad_precision else WARN, group, "ES shaders declare float precision",
                "all declare precision" if not bad_precision else "missing precision: " + ", ".join(bad_precision))

    # Noise: ES shaders must not use legacy GLSL built-ins that fail in 300 es.
    legacy_hits = []
    for path in es_files:
        text = read_text(path)
        for token in ("texture2D(", "gl_FragColor", "varying ", "attribute "):
            if token in text:
                legacy_hits.append(f"{path.name}:{token.strip()}")
    results.add(PASS if not legacy_hits else FAIL, group, "ES shaders avoid legacy GLSL",
                "no legacy built-ins/qualifiers" if not legacy_hits else "; ".join(legacy_hits[:8]))

    # Desktop shader sets must remain intact (no regression).
    for base in ("model.frag", "model.vert", "model_core.frag", "model_core.vert", "model_wasm.frag",
                 "model_wasm.vert", "monochrome_core.geom", "monochrome_core.frag", "monochrome_core.vert"):
        if base not in disk_shaders:
            results.add(FAIL, group, f"desktop shader {base} present", "missing")
    if not any(item["name"].startswith("desktop shader") for item in results.items):
        results.add(PASS, group, "desktop shader sets intact", "core/legacy/wasm files present")

    # main.cc: Android must request OpenGL ES and not core profile.
    main_text = read_text(src_dir / "main.cc")
    has_android = "Q_OS_ANDROID" in main_text
    has_gles = "OpenGLES" in main_text or "isOpenGLES" in main_text
    results.add(PASS if has_android and has_gles else FAIL, group, "main.cc Android GLES surface format",
                "Q_OS_ANDROID + OpenGLES present" if has_android and has_gles
                else "missing Android GLES format branch in main.cc")


def check_manifest(root: Path, results: Results) -> None:
    group = "package"
    pkg_dir = root / "application/android"
    manifest_path = pkg_dir / "AndroidManifest.xml"
    if not pkg_dir.is_dir():
        results.add(FAIL, group, "application/android exists", "missing package source dir")
        return
    results.add(PASS, group, "application/android exists", str(pkg_dir.relative_to(root)))

    raw = read_text(manifest_path)
    if not raw:
        results.add(FAIL, group, "AndroidManifest.xml readable", "missing")
        return
    try:
        manifest = ET.fromstring(raw)
    except ET.ParseError as exc:
        results.add(FAIL, group, "AndroidManifest.xml well-formed", str(exc))
        return
    results.add(PASS, group, "AndroidManifest.xml well-formed", "")

    package = manifest.get("package", "")
    results.add(PASS if package == PACKAGE_NAME else FAIL, group, "manifest package",
                f"expected {PACKAGE_NAME}, found {package!r}")
    results.add(PASS if manifest.get(ANDROID_NS + "versionCode") else FAIL, group, "manifest versionCode placeholder",
                "INSERT_VERSION_CODE placeholder present" if manifest.get(ANDROID_NS + "versionCode") else "missing")
    results.add(PASS if manifest.get(ANDROID_NS + "versionName") else FAIL, group, "manifest versionName placeholder",
                "INSERT_VERSION_NAME placeholder present" if manifest.get(ANDROID_NS + "versionName") else "missing")

    # uses-feature OpenGL ES 3.0
    gl_ok = False
    for feature in manifest.iter("uses-feature"):
        if feature.get(ANDROID_NS + "glEsVersion"):
            raw_val = feature.get(ANDROID_NS + "glEsVersion", "")
            try:
                gl_ok = int(raw_val, 0) >= 0x30000
            except ValueError:
                gl_ok = False
            req = feature.get(ANDROID_NS + "required", "true")
            gl_ok = gl_ok and req == "true"
    results.add(PASS if gl_ok else FAIL, group, "manifest OpenGL ES 3.0 requirement",
                "glEsVersion >= 0x30000 required" if gl_ok else "missing/invalid uses-feature glEsVersion")

    app = manifest.find("application")
    if app is None:
        results.add(FAIL, group, "manifest <application>", "missing")
        return
    checks = [
        ("application name", app.get(ANDROID_NS + "name", ""), "org.qtproject.qt.android.bindings.QtApplication"),
        ("hardwareAccelerated", app.get(ANDROID_NS + "hardwareAccelerated", ""), "true"),
        ("largeHeap", app.get(ANDROID_NS + "largeHeap", ""), "true"),
        ("resizeableActivity", app.get(ANDROID_NS + "resizeableActivity", ""), "true"),
        ("allowBackup", app.get(ANDROID_NS + "allowBackup", ""), "true"),
    ]
    for label, actual, expected in checks:
        results.add(PASS if actual == expected else FAIL, group, f"application {label}",
                    f"{actual!r}" + ("" if actual == expected else f" (expected {expected!r})"))

    activities = list(app.iter("activity"))
    activity = next((a for a in activities if a.get(ANDROID_NS + "name") == ACTIVITY_NAME), None)
    if activity is None:
        results.add(FAIL, group, "manifest Dust3DActivity", f"activity {ACTIVITY_NAME} missing")
    else:
        results.add(PASS, group, "manifest Dust3DActivity", ACTIVITY_NAME)
        exported = activity.get(ANDROID_NS + "exported", "")
        results.add(PASS if exported == "true" else FAIL, group, "activity exported", exported or "missing")
        config_changes = activity.get(ANDROID_NS + "configChanges", "")
        results.add(PASS if "orientation" in config_changes and "screenSize" in config_changes else FAIL,
                    group, "activity configChanges", config_changes or "missing")
        results.add(PASS if any(m.get(ANDROID_NS + "name") == "android.app.lib_name" for m in activity.iter("meta-data"))
                    else FAIL, group, "activity lib_name meta-data", "INSERT_APP_LIB_NAME present" if
                    any("INSERT_APP_LIB_NAME" in m.get(ANDROID_NS + "value", "") for m in activity.iter("meta-data"))
                    else "missing/incorrect lib_name meta-data")

    # FileProvider (needed for Qt share/URI grants).
    provider_ok = any(p.get(ANDROID_NS + "name", "").endswith("FileProvider") for p in app.iter("provider"))
    results.add(PASS if provider_ok else WARN, group, "manifest FileProvider", "present" if provider_ok else "missing")

    # Permission policy on the source manifest.
    declared = []
    for node in manifest.iter("uses-permission"):
        name = node.get(ANDROID_NS + "name", "")
        if name:
            declared.append(name)
    bad = [perm for perm in declared if perm in DISALLOWED_PERMISSIONS]
    results.add(PASS if not bad else FAIL, group, "no blanket permissions in manifest",
                "none declared" if not bad else "disallowed: " + ", ".join(bad))
    if "%%INSERT_PERMISSIONS%%" in raw or "%%INSERT_FEATURES%%" in raw:
        results.add(FAIL, group, "no Qt blanket permission injection",
                    "%%INSERT_PERMISSIONS%%/%%INSERT_FEATURES%% would inject Qt's default permissions")
    else:
        results.add(PASS, group, "no Qt blanket permission injection", "insert placeholders omitted")

    # Java + resources.
    java_path = pkg_dir / "src/org/dust3d/app/Dust3DActivity.java"
    java_text = read_text(java_path)
    if java_text:
        results.add(PASS, group, "Dust3DActivity.java exists", str(java_path.relative_to(root)))
        results.add(PASS if "extends QtActivity" in java_text else FAIL, group,
                    "Dust3DActivity extends QtActivity", "present" if "extends QtActivity" in java_text else "missing")
        results.add(PASS if "FLAG_KEEP_SCREEN_ON" in java_text else WARN, group,
                    "Dust3DActivity keeps screen on", "FLAG_KEEP_SCREEN_ON present" if "FLAG_KEEP_SCREEN_ON" in java_text else "missing")
        results.add(PASS if "IMMERSIVE" in java_text or "hide(" in java_text else WARN, group,
                    "Dust3DActivity immersive mode", "present" if ("IMMERSIVE" in java_text or "hide(" in java_text) else "missing")
    else:
        results.add(FAIL, group, "Dust3DActivity.java exists", "missing")

    res_files = [
        "res/values/libs.xml",
        "res/values/strings.xml",
        "res/values/styles.xml",
        "res/values/colors.xml",
        "res/xml/qtprovider_paths.xml",
        "res/mipmap-anydpi-v26/ic_launcher.xml",
        "res/drawable/splash_screen.xml",
    ]
    missing_res = [rel for rel in res_files if not (pkg_dir / rel).is_file()]
    results.add(PASS if not missing_res else FAIL, group, "required Android resources",
                "all present" if not missing_res else "missing: " + ", ".join(missing_res))

    libs_xml = read_text(pkg_dir / "res/values/libs.xml")
    if libs_xml:
        needed = ["INSERT_QT_LIBS", "INSERT_EXTRA_LIBS", "INSERT_LOCAL_LIBS", "INSERT_INIT_CLASSES"]
        missing_tokens = [token for token in needed if token not in libs_xml]
        results.add(PASS if not missing_tokens else FAIL, group, "libs.xml Qt placeholders",
                    "all present" if not missing_tokens else "missing: " + ", ".join(missing_tokens))

    strings = read_text(pkg_dir / "res/values/strings.xml")
    results.add(PASS if ">Dust3D<" in strings else FAIL, group, "app_name is Dust3D",
                "found in strings.xml" if ">Dust3D<" in strings else "Dust3D missing from strings.xml")


def check_bridge_wiring(root: Path, results: Results) -> None:
    group = "platform"
    src_dir = root / "application/sources"
    bridge_h = src_dir / "android_platform_bridge.h"
    bridge_cc = src_dir / "android_platform_bridge.cc"
    if not bridge_h.is_file() or not bridge_cc.is_file():
        results.add(FAIL, group, "AndroidPlatformBridge sources", "missing android_platform_bridge.h/.cc")
        return
    results.add(PASS, group, "AndroidPlatformBridge sources", "header + implementation present")

    header = read_text(bridge_h)
    required_api = [
        "openFile", "saveFile", "selectDirectory", "readFile", "writeFile",
        "copyLocalFileToPath", "copyDirectoryContentsToPath", "loadImage",
        "displayName", "completeBaseName", "appDataDirectory", "cacheDirectory",
        "createTempDirectory", "removeTempDirectory",
    ]
    missing_api = [name for name in required_api if name not in header]
    results.add(PASS if not missing_api else FAIL, group, "bridge API surface",
                "all helpers declared" if not missing_api else "missing: " + ", ".join(missing_api))

    impl = read_text(bridge_cc)
    results.add(PASS if "content://" in impl or "content:" in impl else WARN, group,
                "bridge understands content URIs", "content URI handling present" if ("content://" in impl or "content:" in impl) else "not found")

    for consumer in BRIDGE_CONSUMERS:
        text = read_text(src_dir / consumer)
        if not text:
            results.add(SKIP, group, f"{consumer} bridge wiring", "source file not present")
            continue
        uses_bridge = "AndroidPlatformBridge" in text
        has_dialog = "QFileDialog::get" in text or "QFileDialog::save" in text
        if uses_bridge:
            results.add(PASS, group, f"{consumer} bridge wiring", "uses AndroidPlatformBridge")
        elif has_dialog:
            results.add(FAIL, group, f"{consumer} bridge wiring",
                        "uses QFileDialog directly with no AndroidPlatformBridge fallback")
        else:
            results.add(SKIP, group, f"{consumer} bridge wiring", "no file dialogs in this file")

    # main.cc must not request a desktop core profile on Android.
    main_text = read_text(src_dir / "main.cc")
    if "Q_OS_ANDROID" in main_text and "CoreProfile" in main_text:
        android_pos = main_text.find("Q_OS_ANDROID")
        core_pos = main_text.find("CoreProfile")
        results.add(PASS if android_pos < core_pos else WARN, group, "main.cc CoreProfile only on desktop",
                    "Android branch precedes core-profile block" if android_pos < core_pos
                    else "check that CoreProfile is excluded on Android")


def check_docs_and_factory(root: Path, results: Results) -> None:
    group = "factory"
    for rel in ("AGENTS.md", "docs/ANDROID_PORT.md", "docs/FEATURE_PARITY.md",
                "docs/FACTORY_STATUS.md", "tools/factory/verify_apk.py",
                "tools/factory/check_parity.py", "Makefile"):
        path = root / rel
        results.add(PASS if path.is_file() else FAIL, group, f"{rel} exists", "")

    parity = read_text(root / "docs/FEATURE_PARITY.md")
    if parity:
        open_rows = len(re.findall(r"\|\s*Open\s*\|", parity))
        results.add(PASS, group, "parity matrix present", f"{len(parity.splitlines())} lines")
        results.add(PASS if open_rows == 0 else WARN, group, "no parity row is Open",
                    "all rows have an Android mechanism" if open_rows == 0
                    else f"{open_rows} row(s) still Open")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Static parity checks for the Dust3D Android port.")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[2]),
                        help="repository root (default: two levels above this script)")
    parser.add_argument("--json", help="write a JSON report to this path")
    parser.add_argument("--quiet", action="store_true", help="only print the summary")
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    results = Results(quiet=args.quiet)
    print(f"Dust3D Android parity check — repo: {root}")
    print("")

    check_build_wiring(root, results)
    check_shaders(root, results)
    check_manifest(root, results)
    check_bridge_wiring(root, results)
    check_docs_and_factory(root, results)

    summary = {status: results.count(status) for status in (PASS, FAIL, WARN, SKIP)}
    print("")
    print(f"Summary: {summary[PASS]} passed, {summary[FAIL]} failed, {summary[WARN]} warnings, {summary[SKIP]} skipped")
    if results.failed:
        print("FAILED checks:")
        for item in results.items:
            if item["status"] == FAIL:
                print(f"  - {item['group']}: {item['name']} — {item['detail']}")

    if args.json:
        payload = {
            "tool": "check_parity.py",
            "version": VERSION,
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "repo_root": str(root),
            "summary": summary,
            "ok": not results.failed,
            "results": results.items,
        }
        json_path = Path(args.json)
        if json_path.parent and str(json_path.parent) not in ("", "."):
            json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 1 if results.failed else 0


if __name__ == "__main__":
    sys.exit(main())
