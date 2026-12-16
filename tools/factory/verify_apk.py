#!/usr/bin/env python3
"""Static verification of the Dust3D Android APK.

Checks the APK container, manifest (via aapt2), native libraries (zip + ELF),
placeholder leaks, permissions policy and signature (via apksigner). Works with
Python 3.8+ standard library only.

Usage:
    python3 tools/factory/verify_apk.py --apk dist/android/dust3d.apk \
        [--sdk /tmp/toolchain/sdk] \
        [--apksigner /path/to/apksigner] \
        [--report build/apk-verify.txt] \
        [--json build/apk-verify.json] \
        [--allow-missing]

Exit code: 0 when no check FAILs, 1 when any check FAILs, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

VERSION = "1.0"

PACKAGE_NAME = "org.dust3d.app"
APP_LABEL = "Dust3D"
ACTIVITY_NAME = "org.dust3d.app.Dust3DActivity"
ABI = "arm64-v8a"
MAIN_LIB = "lib/arm64-v8a/libdust3d_arm64-v8a.so"

# Qt libraries the app links and androiddeployqt must package for arm64-v8a.
REQUIRED_QT_LIBS = [
    "libQt6Core_arm64-v8a.so",
    "libQt6Gui_arm64-v8a.so",
    "libQt6Widgets_arm64-v8a.so",
    "libQt6OpenGL_arm64-v8a.so",
    "libQt6OpenGLWidgets_arm64-v8a.so",
    "libQt6Svg_arm64-v8a.so",
    "libQt6SvgWidgets_arm64-v8a.so",
    "libQt6Multimedia_arm64-v8a.so",
    "libQt6Network_arm64-v8a.so",
]

# Qt plugin libraries that should accompany the Qt libs. Reported as WARN when
# missing so a packaging change in Qt or androiddeployqt is noticed without
# blocking on plugin-name differences.
EXPECTED_PLUGINS = [
    "libplugins_platforms_qtforandroid_arm64-v8a.so",
]

# Permissions the app deliberately does not request (scoped storage + SAF, no
# camera/microphone/internet/Bluetooth usage).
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
    "android.permission.READ_CONTACTS",
]

MIN_SDK_ALLOWED = 23
TARGET_SDK_ALLOWED = (28, 35)
EM_AARCH64 = 183
ET_DYN = 3
PLACEHOLDER_RE = re.compile(r"%%(?:INSERT_[A-Z0-9_]+|USE_[A-Z0-9_]+|BUNDLE_[A-Z0-9_]+|SYSTEM_LIBS_PREFIX)%%")

PASS, FAIL, WARN, SKIP = "PASS", "FAIL", "WARN", "SKIP"


class Results:
    def __init__(self) -> None:
        self.items = []

    def add(self, status: str, name: str, detail: str = "") -> None:
        self.items.append({"status": status, "name": name, "detail": detail})
        print(f"[{status:4}] {name}: {detail}" if detail else f"[{status:4}] {name}")

    def count(self, status: str) -> int:
        return sum(1 for item in self.items if item["status"] == status)

    @property
    def failed(self) -> bool:
        return self.count(FAIL) > 0


def run(cmd, timeout=120, env=None):
    """Run a command; return (returncode, stdout+stderr text)."""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout,
            env=env,
        )
        return proc.returncode, proc.stdout
    except FileNotFoundError as exc:
        return 127, str(exc)
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout}s: {' '.join(str(c) for c in cmd)}"
    except OSError as exc:
        return 126, str(exc)


def _version_key(name: str):
    return [int(p) if p.isdigit() else p for p in re.split(r"[.\-]", name)]


def find_sdk_tool(tool_name: str, sdk: str | None) -> str | None:
    """Locate a tool in <sdk>/build-tools/<highest version>/ or PATH."""
    candidates = []
    if sdk:
        bt = Path(sdk) / "build-tools"
        if bt.is_dir():
            for entry in sorted(bt.iterdir(), key=lambda p: _version_key(p.name), reverse=True):
                exe = entry / tool_name
                if exe.is_file() and os.access(exe, os.X_OK):
                    return str(exe)
    found = shutil.which(tool_name)
    if found:
        candidates.append(found)
    return candidates[0] if candidates else None


def java_env():
    """Return an env dict with JAVA_HOME/bin first on PATH (for apksigner)."""
    env = os.environ.copy()
    java_home = env.get("JAVA_HOME", "")
    if java_home and os.path.isdir(os.path.join(java_home, "bin")):
        env["PATH"] = os.path.join(java_home, "bin") + os.pathsep + env.get("PATH", "")
    elif not shutil.which("java"):
        for guess in ("/tmp/toolchain/jdk17", "/tmp/dust3d-toolchain/jdk17"):
            if os.path.isfile(os.path.join(guess, "bin", "java")):
                env["JAVA_HOME"] = guess
                env["PATH"] = os.path.join(guess, "bin") + os.pathsep + env.get("PATH", "")
                break
    return env


def parse_elf(data: bytes):
    """Return basic ELF64 info + PT_LOAD alignments, or None if invalid."""
    if len(data) < 64 or data[:4] != b"\x7fELF":
        return None
    ei_class, ei_data = data[4], data[5]
    info = {"class": {1: 32, 2: 64}.get(ei_class, ei_class), "endian": ei_data}
    if ei_class != 2 or ei_data != 1:
        return info
    info["type"] = struct.unpack_from("<H", data, 16)[0]
    info["machine"] = struct.unpack_from("<H", data, 18)[0]
    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_phentsize = struct.unpack_from("<H", data, 54)[0]
    e_phnum = struct.unpack_from("<H", data, 56)[0]
    aligns = []
    for index in range(e_phnum):
        offset = e_phoff + index * e_phentsize
        if offset + 56 > len(data):
            break
        p_type = struct.unpack_from("<I", data, offset)[0]
        if p_type == 1:  # PT_LOAD
            aligns.append(struct.unpack_from("<Q", data, offset + 48)[0])
    info["load_aligns"] = aligns
    return info


def check_badging(text: str, results: Results) -> dict:
    parsed = {}
    match = re.search(r"^package: name='([^']*)' versionCode='([^']*)' versionName='([^']*)'", text, re.M)
    if match:
        parsed["package"] = match.group(1)
        parsed["version_code"] = match.group(2)
        parsed["version_name"] = match.group(3)
    for key, pattern in (
        ("sdk", r"^(?:minSdkVersion|sdkVersion):'(\d+)'"),
        ("target_sdk", r"^targetSdkVersion:'(\d+)'"),
        ("label", r"^application-label:'([^']*)'"),
        ("activity", r"^launchable-activity: name='([^']+)'"),
    ):
        match = re.search(pattern, text, re.M)
        if match:
            parsed[key] = match.group(1)
    parsed["native_code"] = re.findall(r"native-code: ([^\n]+)", text)
    gl_match = re.search(r"uses-gl-es:\s*'(0x[0-9a-fA-F]+)'", text)
    if gl_match:
        parsed["gl_es"] = int(gl_match.group(1), 16)
    parsed["permissions"] = re.findall(r"uses-permission: name='([^']+)'", text)

    if "package" in parsed:
        results.add(PASS if parsed["package"] == PACKAGE_NAME else FAIL,
                    "manifest package name",
                    f"expected {PACKAGE_NAME}, found {parsed['package']}")
    else:
        results.add(FAIL, "manifest package name", "package line not found in aapt2 badging")

    version_code = parsed.get("version_code", "")
    version_name = parsed.get("version_name", "")
    ok = bool(version_code) and version_code.isdigit() and int(version_code) > 0 and bool(version_name) and "%%" not in version_name
    results.add(PASS if ok else FAIL, "version metadata",
                f"versionCode={version_code!r} versionName={version_name!r}")

    label = parsed.get("label", "")
    results.add(PASS if label == APP_LABEL else FAIL, "application label",
                f"expected {APP_LABEL!r}, found {label!r}")

    activity = parsed.get("activity", "")
    results.add(PASS if activity == ACTIVITY_NAME else FAIL, "launchable activity",
                f"expected {ACTIVITY_NAME}, found {activity!r}")

    try:
        sdk_value = int(parsed.get("sdk", ""))
        results.add(PASS if sdk_value >= MIN_SDK_ALLOWED else FAIL, "minSdkVersion",
                    f"minSdk={sdk_value} (>= {MIN_SDK_ALLOWED})")
    except ValueError:
        results.add(FAIL, "minSdkVersion", "sdkVersion not found in badging")

    try:
        target_value = int(parsed.get("target_sdk", ""))
        low, high = TARGET_SDK_ALLOWED
        results.add(PASS if low <= target_value <= high else FAIL, "targetSdkVersion",
                    f"targetSdk={target_value} (expected {low}..{high})")
    except ValueError:
        results.add(FAIL, "targetSdkVersion", "targetSdkVersion not found in badging")

    native_blob = " ".join(parsed["native_code"])
    results.add(PASS if ABI in native_blob else FAIL, "native-code ABI",
                f"expected {ABI}, badging has: {native_blob.strip() or 'none'}")

    gl_es = parsed.get("gl_es")
    if gl_es is None:
        results.add(FAIL, "OpenGL ES feature", "uses-gl-es not found in badging")
    else:
        results.add(PASS if gl_es >= 0x30000 else FAIL, "OpenGL ES feature",
                    f"uses-gl-es=0x{gl_es:x} (expected >= 0x30000)")

    return parsed


def check_permissions(permissions, source: str, results: Results) -> None:
    bad = [perm for perm in permissions if perm in DISALLOWED_PERMISSIONS]
    if bad:
        results.add(FAIL, "permission policy", f"disallowed permissions declared: {', '.join(bad)}")
    else:
        results.add(PASS, "permission policy",
                    f"no disallowed permissions ({source}; {len(permissions)} permission(s) total)")


def verify(args) -> int:
    results = Results()
    apk = Path(args.apk)
    sdk = args.sdk or os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")

    if not apk.is_file():
        results.add(FAIL, "APK file", f"not found: {apk}")
        finish(results, args)
        return 1

    size = apk.stat().st_size
    results.add(PASS if size > 0 else FAIL, "APK file", f"{apk} ({size / (1024 * 1024):.1f} MiB)")

    # --- zip container ------------------------------------------------------
    entries = {}
    try:
        with zipfile.ZipFile(apk) as archive:
            for info in archive.infolist():
                entries[info.filename] = info
            bad_entry = archive.testzip()
            if bad_entry is not None:
                results.add(FAIL, "APK zip integrity", f"corrupt entry: {bad_entry}")
            else:
                results.add(PASS, "APK zip integrity", f"{len(entries)} entries")
    except (zipfile.BadZipFile, OSError) as exc:
        results.add(FAIL, "APK zip integrity", f"not a valid zip: {exc}")
        finish(results, args)
        return 1

    results.add(PASS if "AndroidManifest.xml" in entries else FAIL,
                "AndroidManifest.xml present", "package manifest entry")
    results.add(PASS if any(name.endswith(".dex") for name in entries) else FAIL,
                "classes.dex present", "DEX bytecode in APK")
    results.add(PASS if "resources.arsc" in entries else WARN,
                "resources.arsc present", "compiled resources table")

    # --- native libraries ---------------------------------------------------
    missing_libs = [lib for lib in REQUIRED_QT_LIBS if f"lib/{ABI}/{lib}" not in entries]
    if missing_libs:
        results.add(FAIL, "required Qt libraries", "missing: " + ", ".join(missing_libs))
    else:
        results.add(PASS, "required Qt libraries", f"{len(REQUIRED_QT_LIBS)} Qt libs in lib/{ABI}/")

    if MAIN_LIB in entries:
        main_size = entries[MAIN_LIB].file_size
        results.add(PASS if main_size > 1_000_000 else WARN, "main native library",
                    f"{MAIN_LIB} present ({main_size / (1024 * 1024):.1f} MiB)")
    else:
        results.add(FAIL, "main native library", f"missing {MAIN_LIB}")

    for plugin in EXPECTED_PLUGINS:
        if f"lib/{ABI}/{plugin}" in entries:
            results.add(PASS, "Qt plugin lib", plugin)
        else:
            results.add(WARN, "Qt plugin lib", f"{plugin} not found in lib/{ABI}/")

    other_abis = sorted({name.split("/")[1] for name in entries
                         if name.startswith("lib/") and len(name.split("/")) > 2})
    results.add(PASS, "packaged ABIs", ", ".join(other_abis) if other_abis else "none")

    # ELF validation for every arm64 library.
    elf_ok, elf_bad, elf_small_align = 0, [], []
    try:
        with zipfile.ZipFile(apk) as archive:
            lib_names = sorted(name for name in entries if name.startswith(f"lib/{ABI}/") and name.endswith(".so"))
            for name in lib_names:
                data = archive.read(name)
                info = parse_elf(data)
                if not info or info.get("class") != 64 or info.get("endian") != 1:
                    elf_bad.append(f"{name} (bad ELF header)")
                    continue
                if info.get("machine") != EM_AARCH64 or info.get("type") != ET_DYN:
                    elf_bad.append(f"{name} (machine={info.get('machine')} type={info.get('type')})")
                    continue
                elf_ok += 1
                aligns = info.get("load_aligns") or []
                if aligns and min(aligns) < 0x4000:
                    elf_small_align.append(f"{name} (min PT_LOAD align=0x{min(aligns):x})")
    except (OSError, zipfile.BadZipFile) as exc:
        elf_bad.append(f"could not read libs: {exc}")

    if elf_bad:
        results.add(FAIL, "arm64 ELF validity", "; ".join(elf_bad[:5]))
    else:
        results.add(PASS if elf_ok > 0 else FAIL, "arm64 ELF validity",
                    f"{elf_ok} shared library(ies) are ELF64 little-endian AArch64 ET_DYN")
    if elf_ok == 0:
        results.add(SKIP, "16 KB page alignment", "no valid arm64 ELF library to inspect")
    elif elf_small_align:
        results.add(WARN, "16 KB page alignment",
                    f"{len(elf_small_align)} lib(s) use 4 KB PT_LOAD alignment, e.g. {elf_small_align[0]}; "
                    "Android 15 16 KB-page devices may warn (consider -Wl,-z,max-page-size=16384)")
    else:
        results.add(PASS, "16 KB page alignment", "all packaged arm64 libs use >=16 KB PT_LOAD alignment")

    # --- aapt2 checks -------------------------------------------------------
    aapt2 = find_sdk_tool("aapt2", sdk)
    if not aapt2:
        status = SKIP if args.allow_missing else FAIL
        results.add(status, "aapt2 available",
                    "aapt2 not found (pass --sdk or install Android build-tools)"
                    + ("; skipping manifest checks (--allow-missing)" if args.allow_missing else ""))
    else:
        results.add(PASS, "aapt2 available", aapt2)

        rc, badging = run([aapt2, "dump", "badging", str(apk)])
        parsed = {}
        if rc != 0:
            results.add(FAIL, "aapt2 dump badging", (badging or "command failed").strip()[:300])
        else:
            parsed = check_badging(badging, results)
            perms = parsed.get("permissions", [])
            if perms:
                check_permissions(perms, "aapt2 badging", results)

        rc, xmltree = run([aapt2, "dump", "xmltree", str(apk), "--file", "AndroidManifest.xml"])
        if rc != 0:
            results.add(FAIL, "aapt2 dump xmltree", (xmltree or "command failed").strip()[:300])
        else:
            for attr in ("hardwareAccelerated", "largeHeap"):
                line = next((ln for ln in xmltree.splitlines() if attr in ln), None)
                if line is None:
                    results.add(FAIL, f"manifest {attr}", f"attribute {attr} missing")
                else:
                    value = line.rsplit("=", 1)[-1].strip()
                    truthy = value.lower() in ("true", "0xffffffff", "(type 0x12)0xffffffff", "=true")
                    if not truthy:
                        # Some aapt2 builds print "(type 0x12)0xffffffff"; check raw suffix.
                        truthy = value.endswith("0xffffffff") or value.endswith("true")
                    results.add(PASS if truthy else FAIL, f"manifest {attr}", line.strip())
            results.add(PASS if ACTIVITY_NAME in xmltree else FAIL, "manifest activity class",
                        ACTIVITY_NAME)
            leaks = sorted(set(re.findall(r"%%[A-Za-z0-9_]+%%", xmltree)))
            if leaks or "-- %%" in xmltree:
                results.add(FAIL, "manifest placeholder leaks",
                            f"unreplaced placeholders: {', '.join(leaks) or '-- %%'}")
            else:
                results.add(PASS, "manifest placeholder leaks", "no %% placeholders left in manifest")

        rc, perms_out = run([aapt2, "dump", "permissions", str(apk)])
        if rc == 0:
            perms = re.findall(r"uses-permission: name='([^']+)'", perms_out)
            check_permissions(perms, "aapt2 permissions", results)
        else:
            results.add(WARN, "aapt2 dump permissions", (perms_out or "command failed").strip()[:200])

        rc, resources_out = run([aapt2, "dump", "resources", str(apk)], timeout=180)
        if rc != 0:
            results.add(WARN, "aapt2 dump resources", (resources_out or "command failed").strip()[:200])
        else:
            leaks = sorted(set(PLACEHOLDER_RE.findall(resources_out)))
            if leaks:
                results.add(FAIL, "resource placeholder leaks", "unreplaced: " + ", ".join(leaks[:10]))
            else:
                results.add(PASS, "resource placeholder leaks", "no TODO placeholders in compiled resources")
            if APP_LABEL in resources_out:
                results.add(PASS, "app label resource", f"{APP_LABEL!r} present in resources")
            else:
                results.add(WARN, "app label resource", f"{APP_LABEL!r} not found in resource dump")

    # --- signature ----------------------------------------------------------
    apksigner = args.apksigner or find_sdk_tool("apksigner", sdk)
    if not apksigner:
        results.add(SKIP, "apksigner verify", "apksigner not found; signature check skipped")
    else:
        env = java_env()
        rc, sign_out = run([apksigner, "verify", "--verbose", "--print-certs", str(apk)], env=env)
        if rc == 0:
            dn = re.search(r"certificate DN: (.*)", sign_out)
            schemes = re.findall(r"Verified using (v\d+ scheme[^:]*): true", sign_out)
            results.add(PASS, "apksigner verify",
                        f"signature valid; signer: {dn.group(1).strip() if dn else 'unknown'}; "
                        f"schemes: {', '.join(schemes) if schemes else 'n/a'}")
        else:
            lower = sign_out.lower()
            java_missing = ("java" in lower and ("not found" in lower or "no such file" in lower)) or \
                           "java_home" in lower
            if java_missing:
                results.add(SKIP, "apksigner verify",
                            "could not run apksigner (Java missing): " + sign_out.strip()[:200])
            else:
                results.add(FAIL, "apksigner verify", sign_out.strip()[:300])

    finish(results, args)
    return 1 if results.failed else 0


def finish(results: Results, args) -> None:
    summary = {status: results.count(status) for status in (PASS, FAIL, WARN, SKIP)}
    print("")
    print(f"Summary: {summary[PASS]} passed, {summary[FAIL]} failed, {summary[WARN]} warnings, {summary[SKIP]} skipped")
    payload = {
        "tool": "verify_apk.py",
        "version": VERSION,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "apk": str(args.apk),
        "summary": summary,
        "ok": summary[FAIL] == 0,
        "results": results.items,
    }
    if getattr(args, "report", None):
        lines = [f"# Dust3D APK verification — {os.path.basename(str(args.apk))}",
                 f"Generated: {payload['generated_at']}", ""]
        for item in results.items:
            lines.append(f"[{item['status']}] {item['name']}: {item['detail']}")
        lines += ["", f"Summary: {summary}"]
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if getattr(args, "json", None):
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Static verification of the Dust3D Android APK.")
    parser.add_argument("--apk", required=True, help="path to the APK to verify")
    parser.add_argument("--sdk", help="Android SDK root (ANDROID_SDK_ROOT/ANDROID_HOME used when omitted)")
    parser.add_argument("--apk-signer", "--apksigner", dest="apksigner",
                        help="path to the apksigner executable")
    parser.add_argument("--report", help="write a human-readable report to this path")
    parser.add_argument("--json", help="write a JSON report to this path")
    parser.add_argument("--allow-missing", action="store_true",
                        help="treat missing optional tools (e.g. aapt2) as SKIP instead of FAIL")
    args = parser.parse_args(argv)
    return verify(args)


if __name__ == "__main__":
    sys.exit(main())
