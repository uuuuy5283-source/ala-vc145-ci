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
        log("DUMP %s :: %s" % (tag, " | ".join((x["text"] or x["desc"])[:55] for x in nodes)[:1600]))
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
    return " | ".join((x["text"] or x["desc"]) for x in nodes)[:1500]


def focus():
    return shell("dumpsys window | grep -E 'mCurrentFocus' | head -2").replace("\n", " ; ")


def pid():
    return shell("pidof %s" % PKG).strip()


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


def main():
    log("### ALA vc146 TEST " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    log("device: " + shell("getprop ro.build.version.release") + " sdk=" + shell("getprop ro.build.version.sdk"))
    log("abilist: " + shell("getprop ro.product.cpu.abilist"))
    log(run(["uninstall", PKG], t=120))
    log("--- INSTALL")
    log(run(["install", "-r", APK], t=300))
    log("pkg: " + shell("dumpsys package %s | grep -E 'versionCode|targetSdk' | head -3" % PKG))

    log("--- LAUNCH (splash/welcome -> calculator?)")
    shell("logcat -c")
    log(shell("am start -W -n %s" % CALC))
    for i in range(8):
        time.sleep(2)
        f = focus()
        log("L-T%02d focus=%s pid=%s" % (i * 2, f[:130], pid()))
        if i in (0, 2, 4, 7):
            shot("L-%02d" % (i * 2))
    nodes = dump("A-after-launch")
    log("A-SCREEN " + top_text(nodes)[:600])
    log("A-CRASH " + (shell("logcat -d | grep -A 25 'FATAL EXCEPTION' | head -50") or "none"))

    setup_pin_if_needed("B")
    shell("input keyevent 4"); time.sleep(2)
    v = unlock("C")
    if v is None:
        shot("C-vault-failed")
        log("C-FAILED focus=" + focus()[:200])
        log("C-CRASH " + (shell("logcat -d | grep -A 25 'FATAL EXCEPTION' | head -50") or "none"))
        finish(); return
    shot("C-vault")
    log("C-VAULT " + top_text(v)[:600])

    log("--- IMPORT A GUEST APP")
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
            nodes = dump("I-afterrow"); shot("I-afterrow")
            conf = find(nodes, r"^(CHOOSE|إضافة|تثبيت|نسخ|موافق|OK|Add|Install)$")
            if conf:
                tapnode(conf, "I-confirm")
            for w in range(12):
                time.sleep(3)
                nodes = dump("I-wait%d" % w, quiet=True)
                if re.search(r"Vault", top_text(nodes)) and not re.search(r"Installed App", top_text(nodes)):
                    break
            shot("I-imported")
            log("I-VAULTLIST " + top_text(dump("I-list"))[:600])
        else:
            log("I-NO-ROW"); FAILS.append("no-app-row")
    else:
        log("I-NO-FAB"); FAILS.append("no-fab")

    log("--- OPEN THE GUEST INSIDE THE VAULT")
    nodes = dump("G-vault")
    guest = None
    for n in nodes:
        t = (n["text"] or n["desc"]).strip()
        if t and t not in ("Vault", "User 0", "Delete space", "SETTING", "More options", "TODO", "Empty"):
            guest = n; break
    if guest:
        log("G-GUEST " + (guest["text"] or guest["desc"])[:60])
        shell("logcat -c")
        tapnode(guest, "G-tap")
        for i in range(10):
            time.sleep(2)
            f = focus()
            log("G-T%02d focus=%s pid=%s" % (i * 2, f[:130], pid()))
            if i in (0, 2, 5, 9):
                shot("G-%02d" % (i * 2))
        log("G-SCREEN " + top_text(dump("G-final"))[:500])
        log("G-CRASH " + (shell("logcat -d | grep -A 25 'FATAL EXCEPTION' | head -50") or "none"))
        log("G-GUESTLOG " + shell("logcat -d -v time | grep -iE 'blackbox|guest|com.facebook|ActivityManager: Start proc' | tail -25").replace("\n", " ; ")[:1500])
        log("G-PENDINGINTENT " + (shell("logcat -d -v time | grep -iE 'PendingIntent' | tail -30").replace("\n", " ; ")[:2000] or "none"))
    else:
        log("G-NO-GUEST"); FAILS.append("no-guest-entry")

    finish()


def finish():
    log("--- PENDINGINTENT HOOK LINES (whole run)")
    log("PI-ALL " + (shell("logcat -d -v time | grep -iE 'PendingIntent' | tail -40").replace("\n", " ; ")[:2500] or "none"))
    log("--- FINAL CRASH CHECK")
    log("CRASH: " + (shell("logcat -d | grep -A 25 'FATAL EXCEPTION' | head -60") or "none"))
    shot("99-final")
    log("--- FAILS: " + (", ".join(FAILS) if FAILS else "none"))
    log("### END " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


main()
