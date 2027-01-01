import os, re, subprocess, sys, time, random
import xml.etree.ElementTree as ET

S = "localhost:5555"
PKG = os.environ.get("ALA_PKG", "top.niunaijun.blackboxa32.v2")
CALC = PKG + "/top.niunaijun.blackboxa.view.vault.CalculatorActivity"
APK = os.environ.get("ALA_APK", "/tmp/apk/ala.apk")
PIN = "".join(random.choice("0123456789") for _ in range(6))
SHOTS = "shots"
os.makedirs(SHOTS, exist_ok=True)
FAILS = []
START = int(time.time())


def run(args, t=240):
    try:
        p = subprocess.run(["adb", "-s", S] + args, capture_output=True, timeout=t)
        return ((p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")).strip()
    except Exception as e:
        return "ERR " + str(e)


def shell(cmd, t=240):
    return run(["shell", cmd], t)


def log(m):
    print(m, flush=True)


def shot(tag):
    run(["shell", "mkdir -p /sdcard/.ci"])
    run(["shell", "screencap -p /sdcard/.ci/%s.png" % tag])
    run(["pull", "/sdcard/.ci/%s.png" % tag, "%s/%s.png" % (SHOTS, tag)])
    log("SHOT " + tag)


def dump(tag, quiet=False):
    shell("uiautomator dump /sdcard/ui.xml >/dev/null 2>&1")
    run(["pull", "/sdcard/ui.xml", "/tmp/ui.xml"])
    try:
        root = ET.parse("/tmp/ui.xml").getroot()
    except Exception as e:
        if not quiet:
            log("DUMP-FAIL %s %s" % (tag, e))
        return []
    nodes = []
    for n in root.iter("node"):
        txt = (n.get("text") or "").strip()
        desc = (n.get("content-desc") or "").strip()
        m = re.findall(r"\d+", n.get("bounds") or "")
        if len(m) == 4 and (txt or desc):
            nodes.append({"text": txt, "desc": desc, "cls": n.get("class") or "",
                          "id": n.get("resource-id") or "",
                          "click": n.get("clickable") or "",
                          "b": [int(x) for x in m]})
    if not quiet:
        log("DUMP %s :: %s" % (tag, " | ".join((x["text"] or x["desc"])[:55] for x in nodes)[:1500]))
    return nodes


def center(b):
    return ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2)


def tapnode(n, tag=""):
    x, y = center(n["b"])
    shell("input tap %d %d" % (x, y))
    log("TAP[%s] %d,%d :: %s" % (tag, x, y, (n["text"] or n["desc"])[:60]))
    time.sleep(1.5)


def find(nodes, pat):
    rx = re.compile(pat)
    for n in nodes:
        if rx.search(n["text"]) or rx.search(n["desc"]) or rx.search(n["id"]):
            return n
    return None


def find_id(nodes, ident):
    for n in nodes:
        if n["id"].endswith(":id/" + ident) or n["id"].endswith("/" + ident):
            return n
    return None


def top_text(nodes):
    return " | ".join((x["text"] or x["desc"]) for x in nodes)[:1200]


def focus():
    return shell("dumpsys window | grep -E 'mCurrentFocus' | head -2").replace("\n", " ; ")


def type_pin():
    for ch in PIN:
        shell("input keyevent KEYCODE_%s" % ch)
        time.sleep(0.3)


def setup_pin_if_needed(tag):
    nodes = dump(tag + "-first")
    p1 = find_id(nodes, "pin1")
    if not p1:
        log(tag + "-PIN-ALREADY-SET")
        return
    tapnode(p1, tag + "-pin1"); type_pin(); shell("input keyevent 4"); time.sleep(1)
    nodes = dump(tag + "-p1")
    p2 = find_id(nodes, "pin2")
    if p2:
        tapnode(p2, tag + "-pin2"); type_pin(); shell("input keyevent 4"); time.sleep(1)
    nodes = dump(tag + "-filled")
    sv = find_id(nodes, "save") or find(nodes, r"^SAVE$")
    if sv:
        tapnode(sv, tag + "-save")
    time.sleep(6)


def unlock(tag):
    shell("am start -n %s" % CALC)
    time.sleep(7)
    nodes = dump(tag + "-calc")
    if not find_id(nodes, "btnEq"):
        log(tag + "-NO-KEYPAD focus=" + focus()[:200])
        return None
    for i, d in enumerate(PIN):
        h = find_id(nodes, "btn" + d)
        if h:
            tapnode(h, tag + "-key%d" % i)
    eq = find_id(nodes, "btnEq")
    if eq:
        tapnode(eq, tag + "-eq")
    for w in range(10):
        time.sleep(2)
        if "view.main.MainActivity" in focus():
            log(tag + "-VAULT-OPEN YES")
            return dump(tag + "-vault")
    log(tag + "-VAULT-OPEN NO focus=" + focus()[:200])
    return None


def media_newest(kind):
    out = shell("content query --uri content://media/external/%s/media --projection _id:_data:date_added --sort 'date_added DESC' | head -3" % kind)
    log("MEDIA-%s %s" % (kind.upper(), out.replace("\n", " ; ")[:600]))
    m = re.search(r"_data=([^,]+), date_added=(\d+)", out)
    if m:
        return m.group(1).strip(), int(m.group(2))
    return None, 0


def brightness(remote):
    local = "/tmp/check_" + os.path.basename(remote)
    r = run(["pull", remote, local])
    if not os.path.exists(local):
        log("BRIGHT-PULL-FAIL " + r[:200])
        return None
    try:
        p = subprocess.run(["ffmpeg", "-v", "error", "-i", local, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, timeout=60)
        b = p.stdout[0] if p.stdout else None
        log("BRIGHT %s = %s" % (remote, b))
        return b
    except Exception as e:
        log("BRIGHT-ERR " + str(e))
        return None


def link_flow(tag, url, wait_rounds=10):
    log("===== LINK %s %s" % (tag, url))
    nodes = dump(tag + "-vault")
    more = find(nodes, r"More options|خيارات|المزيد")
    item = None
    if more:
        tapnode(more, tag + "-more"); time.sleep(2.5)
        nodes = dump(tag + "-menu")
        item = find(nodes, r"تحميل من رابط")
    if not item:
        log(tag + "-NO-LINK-ITEM"); FAILS.append(tag + ":no-link-item"); return None
    tapnode(item, tag + "-openlink"); time.sleep(4)
    nodes = dump(tag + "-paste")
    et = next((n for n in nodes if "EditText" in n["cls"]), None)
    if not et:
        log(tag + "-NO-FIELD"); FAILS.append(tag + ":no-field"); return None
    tapnode(et, tag + "-field"); time.sleep(1)
    shell("input text '%s'" % url); time.sleep(1.5)
    nodes = dump(tag + "-typed")
    btn = find(nodes, r"^تحميل$") or find(nodes, r"جلب|^تنزيل$")
    if not btn:
        log(tag + "-NO-GO"); FAILS.append(tag + ":no-go"); return None
    pid = shell("pidof %s" % PKG).strip()
    log(tag + "-PID " + pid)
    shell("logcat -c")
    tapnode(btn, tag + "-go")
    log(tag + "-TAPPED")
    for w in range(wait_rounds):
        time.sleep(4)
        nodes = dump(tag + "-p%d" % w, quiet=True)
        txt = top_text(nodes)
        log(tag + "-P%d :: %s" % (w, txt[:200]))
        if re.search(r"اتحفظ|تم الحفظ|صورة|فيديو|فشل|مفيش|خطأ|Error|Saved|Downloaded", txt):
            log(tag + "-RESULT " + txt[:400]); break
    shot(tag + "-after")
    return nodes


def tag_log(tag, pid):
    log(tag + "-TAGS >>>")
    out = shell("logcat -d -s vaultx-screensave vaultx-save vaultx-link vaultx-page vaultx-player vaultx-media vaultx-codec")
    log(out if out.strip() else "(empty)")
    log(tag + "-TAGS <<<")
    sr = shell("logcat -d -v time | grep -i 'saveResolved'")
    log(tag + "-SAVERESOLVED " + (sr if sr.strip() else "(none)"))
    exc = shell("logcat -d -v time | grep -E 'Exception|E/vaultx' | tail -10")
    log(tag + "-EXC " + (exc.replace("\n", " ; ")[:800] if exc.strip() else "(none)"))


def media_rows(tag):
    log(tag + "-IMG-ROWS " + shell("content query --uri content://media/external/images/media --projection _id:_data:date_added:mime_type --sort 'date_added DESC' 2>&1 | head -5").replace("\n", " ; ")[:800])
    log(tag + "-VID-ROWS " + shell("content query --uri content://media/external/video/media --projection _id:_data:date_added:mime_type --sort 'date_added DESC' 2>&1 | head -5").replace("\n", " ; ")[:800])
    log(tag + "-DIRS " + shell("ls -lR /sdcard/Pictures /sdcard/Movies /sdcard/DCIM /sdcard/Download 2>&1 | head -40").replace("\n", " ; ")[:1200])
    d, ts = media_newest("images")
    if d and ts >= START:
        log(tag + "-NEW-IMAGE %s (added %d)" % (d, ts))
        brightness(d)
    else:
        log(tag + "-NO-NEW-IMAGE newest=%s ts=%s start=%s" % (d, ts, START))
    d2, ts2 = media_newest("video")
    if d2 and ts2 >= START:
        log(tag + "-NEW-VIDEO %s (added %d)" % (d2, ts2))
        log(tag + "-VID-SIZE " + shell("ls -l '%s' 2>&1" % d2).strip())
    else:
        log(tag + "-NO-NEW-VIDEO newest=%s ts=%s start=%s" % (d2, ts2, START))


def main():
    log("### ALA vc151 SAVE TEST " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    log("--- INSTALL")
    log(run(["install", "-r", APK], t=300))
    log("pkg: " + shell("dumpsys package %s | grep -E 'versionCode' | head -2" % PKG).replace("\n", " ; "))
    shell("logcat -c")
    log(shell("am start -W -n %s" % CALC))
    time.sleep(4)
    shot("01-launch")
    setup_pin_if_needed("B")
    shell("input keyevent 4"); time.sleep(2)
    v = unlock("C")
    if v is None:
        shot("02-vault-failed"); log("C-FAILED " + focus()[:200]); finish(); return
    shot("02-vault"); log("C-VAULT " + top_text(v)[:200])
    pid = shell("pidof %s" % PKG).strip()
    log("MAIN-PID " + pid)

    tests = [
        ("D1", "http://127.0.0.1:8080/pic.png"),
        ("D2", "http://127.0.0.1:8080/img2"),
        ("D3", "http://127.0.0.1:8080/img"),
        ("D4", "http://127.0.0.1:8080/vid"),
    ]
    for tag, url in tests:
        log("===== TEST %s %s" % (tag, url))
        if "view.main.MainActivity" not in focus():
            shell("am start -n %s" % CALC); time.sleep(5); unlock(tag + "u")
        link_flow(tag, url, wait_rounds=6)
        tag_log(tag, pid)
        media_rows(tag)
        shell("input keyevent 4"); time.sleep(2); shell("input keyevent 4"); time.sleep(2)

    finish()


def finish():
    log("--- EXIT INFO")
    log("EXIT-INFO " + shell("dumpsys activity exit-info %s | head -20" % PKG).replace("\n", " ; ")[:800])
    log("CRASH: " + (shell("logcat -d | grep -A 20 'FATAL EXCEPTION' | head -40") or "none"))
    shot("99-final")
    log("--- FAILS: " + (", ".join(FAILS) if FAILS else "none"))
    log("### END " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


main()
