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
    run(["shell", "screencap -p /sdcard/s.png"])
    run(["pull", "/sdcard/s.png", "%s/%s.png" % (SHOTS, tag)])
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


def link_flow(tag, url):
    log("===== LINK-FLOW %s %s" % (tag, url))
    nodes = dump(tag + "-vault")
    more = find(nodes, r"More options|خيارات|المزيد")
    item = None
    if more:
        tapnode(more, tag + "-more"); time.sleep(2.5)
        nodes = dump(tag + "-menu"); shot(tag + "-menu")
        item = find(nodes, r"تحميل من رابط")
    if not item:
        fab = find_id(nodes, "fab")
        if fab:
            tapnode(fab, tag + "-fab"); time.sleep(3)
            nodes = dump(tag + "-fabmenu")
            item = find(nodes, r"تحميل من رابط")
    if not item:
        log(tag + "-NO-LINK-ITEM"); FAILS.append(tag + ":no-link-item"); return None
    tapnode(item, tag + "-openlink"); time.sleep(4)
    nodes = dump(tag + "-paste"); shot(tag + "-paste")
    et = next((n for n in nodes if "EditText" in n["cls"]), None)
    if not et:
        log(tag + "-NO-FIELD"); FAILS.append(tag + ":no-field"); return None
    tapnode(et, tag + "-field"); time.sleep(1)
    shell("input text '%s'" % url); time.sleep(1.5)
    nodes = dump(tag + "-typed")
    btn = find(nodes, r"^تحميل$") or find(nodes, r"جلب|^تنزيل$")
    if not btn:
        log(tag + "-NO-GO"); FAILS.append(tag + ":no-go"); return None
    tapnode(btn, tag + "-go")
    for w in range(12):
        time.sleep(4)
        nodes = dump(tag + "-poll%d" % w, quiet=True)
        txt = top_text(nodes)
        if re.search(r"صورة|فيديو|نزّل|اتحفظ|فشل|مفيش|مش لاقي", txt):
            log(tag + "-RESULT " + txt[:700]); shot(tag + "-result")
            return nodes
    log(tag + "-NO-RESULT " + top_text(dump(tag + "-final", quiet=True))[:400])
    return None


def tap_media_button(tag, kind_ar):
    """kind_ar: 'صورة' or 'فيديو'"""
    nodes = dump(tag + "-before")
    btn = find(nodes, kind_ar)
    if not btn:
        log(tag + "-NO-%s-BUTTON" % kind_ar)
        FAILS.append(tag + ":no-" + kind_ar)
        return False
    log(tag + "-BUTTON %s" % (btn["text"] or btn["desc"])[:80])
    tapnode(btn, tag + "-tap")
    for w in range(10):
        time.sleep(3)
        nodes = dump(tag + "-w%d" % w, quiet=True)
        txt = top_text(nodes)
        log(tag + "-W%d :: %s" % (w, txt[:250]))
        if re.search(r"اتحفظ|خلص|فشل|مش قادر|مفيش|حفظت|Download|المعرض", txt):
            shot(tag + "-done")
            return True
    shot(tag + "-after")
    return True


def main():
    log("### ALA vc148 TEST " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    log("device: " + shell("getprop ro.build.version.release") + " sdk=" + shell("getprop ro.build.version.sdk"))
    log("abilist: " + shell("getprop ro.product.cpu.abilist"))
    log("webview: " + shell("dumpsys webviewupdate | grep -E 'Current WebView package|versionName' | head -4").replace("\n", " ; ")[:300])
    log("webview-pkgs: " + shell("pm list packages | grep -iE 'webview|chrome' | head -5").replace("\n", " ; ")[:300])
    log(run(["uninstall", PKG], t=120))
    log("--- INSTALL")
    log(run(["install", "-r", APK], t=300))
    log("pkg: " + shell("dumpsys package %s | grep -E 'versionCode|targetSdk' | head -3" % PKG))

    log("--- LAUNCH")
    shell("logcat -c")
    log(shell("am start -W -n %s" % CALC))
    for i in range(6):
        time.sleep(2)
        log("L-T%02d focus=%s" % (i * 2, focus()[:120]))
    shot("01-launch")
    log("A-SCREEN " + top_text(dump("A-launch"))[:400])

    setup_pin_if_needed("B")
    shell("input keyevent 4"); time.sleep(2)
    v = unlock("C")
    if v is None:
        shot("02-vault-failed"); log("C-FAILED focus=" + focus()[:200]); finish(); return
    shot("02-vault")
    log("C-VAULT " + top_text(v)[:500])

    log("--- IMPORT GUEST")
    nodes = dump("I-vault")
    fab = find_id(nodes, "fab") or find(nodes, r"^\+$")
    if fab:
        tapnode(fab, "I-fab"); time.sleep(4)
        nodes = dump("I-picker"); shot("I-picker")
        row = None
        for n in nodes:
            t = (n["text"] or n["desc"]).strip()
            if t and t not in ("Navigate up", "Installed App", "CHOOSE", "Filter") and "blackbox" not in t.lower() and len(t) > 1:
                row = n; break
        if row:
            tapnode(row, "I-approw"); time.sleep(4)
            nodes = dump("I-afterrow")
            conf = find(nodes, r"^(CHOOSE|إضافة|تثبيت|نسخ|موافق|OK|Add|Install)$")
            if conf:
                tapnode(conf, "I-confirm")
            for w in range(10):
                time.sleep(3)
                nodes = dump("I-wait%d" % w, quiet=True)
                if re.search(r"Vault", top_text(nodes)) and not re.search(r"Installed App", top_text(nodes)):
                    break
            shot("I-imported")
            log("I-VAULTLIST " + top_text(dump("I-list"))[:500])
        else:
            log("I-NO-ROW"); FAILS.append("no-app-row")
    else:
        log("I-NO-FAB"); FAILS.append("no-fab")

    log("--- OPEN GUEST INSIDE VAULT")
    nodes = dump("G-vault")
    guest = None
    for n in nodes:
        t = (n["text"] or n["desc"]).strip()
        if t and t not in ("Vault", "User 0", "Delete space", "SETTING", "More options", "TODO", "Empty"):
            guest = n; break
    if guest:
        log("G-GUEST " + (guest["text"] or guest["desc"])[:60])
        tapnode(guest, "G-tap")
        for i in range(6):
            time.sleep(2)
            log("G-T%02d focus=%s" % (i * 2, focus()[:120]))
        shot("G-guest")
        log("G-SCREEN " + top_text(dump("G-final"))[:400])
        shell("input keyevent 4"); time.sleep(2)
        shell("input keyevent 4"); time.sleep(2)
    else:
        log("G-NO-GUEST"); FAILS.append("no-guest")

    log("===== IMAGE SAVE TEST")
    nodes = dump("P-vault")
    if "view.main.MainActivity" not in focus():
        shell("am start -n %s" % CALC); time.sleep(5)
        unlock("P")
    link_flow("P", "http://127.0.0.1:8080/img")
    tap_media_button("P", "صورة")
    d, ts = media_newest("images")
    if d and ts >= START:
        log("P-SAVED %s (added %d)" % (d, ts))
        brightness(d)
    else:
        log("P-NOT-SAVED newest=%s ts=%s start=%s" % (d, ts, START))
    log("P-DOWNLOAD " + shell("ls -l /sdcard/Download/ /sdcard/Pictures/ /sdcard/DCIM/Camera/ 2>&1 | tail -20").replace("\n", " ; ")[:800])
    shell("input keyevent 4"); time.sleep(2)

    log("===== VIDEO SAVE TEST")
    nodes = dump("V-vault")
    if "view.main.MainActivity" not in focus():
        shell("am start -n %s" % CALC); time.sleep(5)
        unlock("V")
    link_flow("V", "http://127.0.0.1:8080/vid")
    tap_media_button("V", "فيديو")
    d2, ts2 = media_newest("video")
    if d2 and ts2 >= START:
        log("V-SAVED %s (added %d)" % (d2, ts2))
    else:
        log("V-NOT-SAVED newest=%s ts=%s" % (d2, ts2))
    log("V-DOWNLOAD " + shell("ls -l /sdcard/Download/ /sdcard/Movies/ 2>&1 | tail -20").replace("\n", " ; ")[:800])

    log("--- MEDIA LOG")
    log("MEDIA-LOG " + shell("logcat -d -v time | grep -E 'vaultx-(media|save|link|photos|download)' | tail -40").replace("\n", " ; ")[:2500])
    finish()


def finish():
    log("--- EXIT INFO")
    log("EXIT-INFO " + shell("dumpsys activity exit-info %s | head -40" % PKG).replace("\n", " ; ")[:1500])
    log("CRASH: " + (shell("logcat -d | grep -A 25 'FATAL EXCEPTION' | head -50") or "none"))
    log("PI: " + (shell("logcat -d -v time | grep -iE 'PendingIntent' | tail -20").replace("\n", " ; ")[:1200] or "none"))
    shot("99-final")
    log("--- FAILS: " + (", ".join(FAILS) if FAILS else "none"))
    log("### END " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


main()
