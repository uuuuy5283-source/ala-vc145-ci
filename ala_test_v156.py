import os, re, subprocess, sys, time, random
import xml.etree.ElementTree as ET

S = "localhost:5555"
PKG = os.environ.get("ALA_PKG", "top.niunaijun.blackboxa32.v2")
CALC = PKG + "/top.niunaijun.blackboxa.view.vault.CalculatorActivity"
APK = os.environ.get("ALA_APK", "/tmp/apk/ala.apk")
APK2 = os.environ.get("ALA_APK2", "/tmp/apk/ala152.apk")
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



def brightness_local(local):
    try:
        p = subprocess.run(["ffmpeg", "-v", "error", "-i", local, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, timeout=60)
        b = p.stdout[0] if p.stdout else None
        log("BRIGHT-LOCAL %s = %s" % (local, b))
        return b
    except Exception as e:
        log("BRIGHT-LOCAL-ERR " + str(e))
        return None


def unlock_retry(tag):
    for a in range(3):
        v = unlock("%s%d" % (tag, a))
        if v is not None:
            return v
        log("%s%d-RETRY focus=%s" % (tag, a, focus()[:120]))
        shot("%s%d-retry" % (tag, a))
        if "PinSetupActivity" in focus():
            setup_pin_if_needed("%s%dS" % (tag, a)); shell("input keyevent 4"); time.sleep(2)
        elif "CalculatorActivity" in focus():
            time.sleep(2)
        else:
            shell("am start -n %s" % CALC); time.sleep(4)
    return None


def main():
    log("### ALA vc154 GUEST-DIAG2 " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    log("ABILIST " + shell("getprop ro.product.cpu.abilist"))
    log("BRIDGE " + shell("getprop ro.dalvik.vm.native.bridge; getprop ro.enable.native.bridge.exec").replace("\n", " ; "))
    log("--- INSTALL vc154 --abi armeabi-v7a")
    log(run(["install", "-r", "--abi", "armeabi-v7a", APK], t=300))
    log("pkg " + shell("dumpsys package %s | grep -E 'versionCode' | head -1" % PKG).replace("\n", " ; "))
    log("ABI " + shell("dumpsys package %s | grep -iE 'primaryCpuAbi|secondaryCpuAbi' | head -3" % PKG).replace("\n", " ; ")[:300])
    shell("logcat -c")
    log(shell("am start -W -n %s" % CALC)); time.sleep(5)
    shot("01-launch")
    log("A-SCREEN " + top_text(dump("A-first"))[:200])
    if "PinSetupActivity" in focus():
        setup_pin_if_needed("B"); shell("input keyevent 4"); time.sleep(2)
    v = unlock_retry("C")
    if v is None:
        shot("02-vault-failed"); log("C-FAILED " + focus()[:200]); finish(); return
    shot("02-vault"); log("C-VAULT " + top_text(v)[:200])
    log("PROCS-BEFORE " + shell("ps -A | grep -E 'blackbox' | head -8").replace("\n", " ; ")[:500])
    log("--- import guest")
    nodes = dump("I-vault")
    fab = find_id(nodes, "fab") or find(nodes, r"^\+$")
    if fab:
        tapnode(fab, "I-fab"); time.sleep(4)
        nodes = dump("I-picker"); shot("I-picker")
        rows = [n for n in nodes if (n["text"] or n["desc"]).strip() and (n["text"] or n["desc"]).strip() not in ("Navigate up", "Installed App", "CHOOSE", "Filter")]
        log("I-ROWS " + " | ".join((r["text"] or r["desc"])[:25] for r in rows)[:300])
        if rows:
            tapnode(rows[0], "I-row"); time.sleep(4)
            conf = find(dump("I-afterrow"), r"^(CHOOSE|إضافة|تثبيت|نسخ|موافق|OK|Add|Install)$")
            if conf: tapnode(conf, "I-confirm")
            time.sleep(12)
            shot("I-imported")
            log("I-LIST " + top_text(dump("I-list"))[:250])
    log("--- launch guest")
    nodes = dump("G-vault")
    guest = None
    for n in nodes:
        t = (n["text"] or n["desc"]).strip()
        if t and t not in ("Vault", "User 0", "Delete space", "SETTING", "More options", "TODO", "Empty"):
            guest = n; break
    if not guest:
        log("G-NO-GUEST"); FAILS.append("no-guest"); finish(); return
    shell("logcat -c")
    tapnode(guest, "G-tap")
    prev = 0
    for w in (3, 6, 10, 15, 22):
        time.sleep(w - prev); prev = w
        log("G+%ds focus=%s" % (w, focus()[:120]))
        log("G+%ds PROCS %s" % (w, shell("ps -A | grep -E 'blackbox' | head -6").replace("\n", " ; ")[:400]))
        log("G+%ds ACT %s" % (w, shell("dumpsys activity activities | grep -E 'mResumedActivity|ResumedActivity|ProxyActivity' | head -4").replace("\n", " ; ")[:300]))
        shot("G+%d" % w)
        brightness_local("%s/G+%d.png" % (SHOTS, w))
    log("G-LOGCAT " + shell("logcat -d -v time | grep -iE 'blackbox|Proxy|dlopen|EM_ARM|UnsatisfiedLink|vaultx|LOADING|nativebridge|nb_' | tail -70").replace("\n", " ; ")[:3500])
    log("G-CRASH " + (shell("logcat -d | grep -A 15 'FATAL EXCEPTION' | head -30") or "none"))
    finish()


def finish():
    log("--- EXIT INFO")
    log("EXIT-INFO " + shell("dumpsys activity exit-info %s | head -25" % PKG).replace("\n", " ; ")[:1200])
    log("CRASH: " + (shell("logcat -d | grep -A 25 'FATAL EXCEPTION' | head -45") or "none"))
    shot("99-final")
    log("--- FAILS: " + (", ".join(FAILS) if FAILS else "none"))
    log("### END " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


main()
