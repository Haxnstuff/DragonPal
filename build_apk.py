#!/usr/bin/env python3
"""Cross-platform APK builder for DragonPal (no Gradle required)."""

import glob
import os
import shutil
import subprocess
import sys
import zipfile


ROOT = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(ROOT, "app")
BUILD = os.path.join(ROOT, "build")


def _candidate_sdks():
    sdks = []
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        v = os.environ.get(var)
        if v:
            sdks.append(v)
    sdks.append(os.path.join(ROOT, "sdk"))
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            sdks.append(os.path.join(local, "Android", "Sdk"))
    else:
        sdks.append(os.path.expanduser("~/Android/Sdk"))
        sdks.append("/usr/local/lib/android/sdk")
    return [s for s in sdks if s and os.path.isdir(s)]


def find_android_jar(sdks):
    env_jar = os.environ.get("ANDROID_JAR")
    if env_jar and os.path.isfile(env_jar):
        return env_jar
    for sdk in sdks:
        for api in ("android-34", "android-35", "android-36", "android-36.1"):
            jar = os.path.join(sdk, "platforms", api, "android.jar")
            if os.path.isfile(jar):
                return jar
        matches = sorted(glob.glob(os.path.join(sdk, "platforms", "android-*", "android.jar")), reverse=True)
        if matches:
            return matches[0]
    raise SystemExit("android.jar not found. Set ANDROID_JAR, ANDROID_HOME, or place an SDK in ./sdk.")


def find_tool(name, sdks):
    found = shutil.which(name)
    if found:
        return found
    exts = (".exe", ".bat", ".cmd", "") if sys.platform.startswith("win") else ("",)
    for sdk in sdks:
        bt_dirs = sorted(glob.glob(os.path.join(sdk, "build-tools", "*")), reverse=True)
        for bt in bt_dirs:
            for ext in exts:
                cand = os.path.join(bt, name + ext)
                if os.path.isfile(cand):
                    return cand
    return None


def run_cmd(args, cwd=None):
    exe = args[0]
    if sys.platform.startswith("win") and exe.lower().endswith((".bat", ".cmd")):
        full = ["cmd.exe", "/d", "/c", "call"] + args
    else:
        full = args
    print("+", " ".join(args))
    res = subprocess.run(full, cwd=cwd)
    if res.returncode != 0:
        raise SystemExit("Command failed with exit code %d: %s" % (res.returncode, args[0]))


def main():
    sdks = _candidate_sdks()
    aj = find_android_jar(sdks)
    aapt2 = find_tool("aapt2", sdks)
    d8 = find_tool("d8", sdks)
    zipalign = find_tool("zipalign", sdks)
    apksigner = find_tool("apksigner", sdks)
    javac = shutil.which("javac")
    keytool = shutil.which("keytool")

    for label, path in [("aapt2", aapt2), ("d8", d8), ("apksigner", apksigner), ("javac", javac), ("keytool", keytool)]:
        if not path:
            raise SystemExit("Required build tool not found: " + label)

    print("Using android.jar:", aj)

    if os.path.exists(BUILD):
        shutil.rmtree(BUILD)
    gen_dir = os.path.join(BUILD, "gen")
    obj_dir = os.path.join(BUILD, "obj")
    dex_dir = os.path.join(BUILD, "dex")
    os.makedirs(gen_dir, exist_ok=True)
    os.makedirs(obj_dir, exist_ok=True)
    os.makedirs(dex_dir, exist_ok=True)

    res_zip = os.path.join(BUILD, "res.zip")
    resources_apk = os.path.join(BUILD, "resources.apk")
    unsigned_apk = os.path.join(BUILD, "unsigned.apk")
    aligned_apk = os.path.join(BUILD, "aligned.apk")
    out_apk = os.path.join(ROOT, "DragonPal.apk")

    print("== aapt2 compile ==")
    run_cmd([aapt2, "compile", "--dir", os.path.join(APP, "res"), "-o", res_zip])

    print("== aapt2 link ==")
    run_cmd([
        aapt2, "link", "-o", resources_apk,
        "-I", aj,
        "--manifest", os.path.join(APP, "AndroidManifest.xml"),
        "--java", gen_dir,
        "--min-sdk-version", "26",
        "--target-sdk-version", "34",
        res_zip,
    ])

    print("== javac ==")
    sources = []
    for base in (os.path.join(APP, "src"), gen_dir):
        for dp, _, fns in os.walk(base):
            for fn in fns:
                if fn.endswith(".java"):
                    sources.append(os.path.join(dp, fn))
    sources_txt = os.path.join(BUILD, "sources.txt")
    with open(sources_txt, "w", encoding="utf-8") as f:
        for s in sources:
            escaped = s.replace("\\", "\\\\").replace('"', '\\"')
            f.write('"' + escaped + '"\n')

    run_cmd([
        javac, "--release", "8", "-encoding", "UTF-8", "-Xlint:-options",
        "-classpath", aj, "-d", obj_dir, "@" + sources_txt,
    ])

    print("== strip MethodParameters (javac/d8 compatibility) ==")
    run_cmd([sys.executable, os.path.join(ROOT, "strip_mp.py"), obj_dir])

    print("== d8 (dex) ==")
    classes = []
    for dp, _, fns in os.walk(obj_dir):
        for fn in fns:
            if fn.endswith(".class"):
                classes.append(os.path.join(dp, fn))
    run_cmd([d8, "--release", "--lib", aj, "--min-api", "26", "--output", dex_dir] + classes)

    print("== package ==")
    shutil.copy2(resources_apk, unsigned_apk)
    with zipfile.ZipFile(unsigned_apk, "a") as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), "classes.dex", compress_type=zipfile.ZIP_DEFLATED)

    to_sign = unsigned_apk
    if zipalign:
        print("== zipalign ==")
        run_cmd([zipalign, "-f", "-p", "4", unsigned_apk, aligned_apk])
        to_sign = aligned_apk

    print("== sign ==")
    ks = os.path.join(ROOT, "keystore.jks")
    if not os.path.isfile(ks):
        run_cmd([
            keytool, "-genkeypair", "-keystore", ks, "-alias", "dragon",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
            "-storepass", "dragonpass", "-keypass", "dragonpass",
            "-dname", "CN=haxnstuff, O=haxnstuff, C=US",
        ])
    run_cmd([
        apksigner, "sign", "--ks", ks,
        "--ks-pass", "pass:dragonpass", "--key-pass", "pass:dragonpass",
        "--out", out_apk, to_sign,
    ])

    print("== verify ==")
    run_cmd([apksigner, "verify", out_apk])
    print("Built:", out_apk, "(%d bytes)" % os.path.getsize(out_apk))


if __name__ == "__main__":
    main()
