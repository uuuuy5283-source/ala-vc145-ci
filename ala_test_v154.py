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


def runas(cmd):
    return shell("run-as %s sh -c \"%s\" 2>&1" % (PKG, cmd))


def pick_guest(tag):
    nodes = dump(tag + "-vault")
    fab = find_id(nodes, "fab") or find(nodes, r"^\+$")
    if not fab:
        log(tag + "-NO-FAB"); FAILS.append("no-fab"); return None
    tapnode(fab, tag + "-fab"); time.sleep(4)
    nodes = dump(tag + "-picker"); shot(tag + "-picker")
    rows = []
    for n in nodes:
        t = (n["text"] or n["desc"]).strip()
        if t and t not in ("Navigate up", "Installed App", "CHOOSE", "Filter") and len(t) > 1:
            rows.append(n)
    log(tag + "-PICKER-ROWS " + " | ".join((r["text"] or r["desc"])[:25] for r in rows)[:300])
    want = None
    for pref in ("Gallery", "Photos", "WebView", "Camera"):
        for r in rows:
            if pref.lower() in (r["text"] or r["desc"]).lower():
                want = r; break
        if want: break
    if not want and rows:
        want = rows[0]
    if not want:
        log(tag + "-NO-ROW"); FAILS.append("no-row"); return None
    log(tag + "-CHOSEN " + (want["text"] or want["desc"])[:40])
    tapnode(want, tag + "-row"); time.sleep(4)
    nodes = dump(tag + "-afterrow")
    conf = find(nodes, r"^(CHOOSE|إضافة|تثبيت|نسخ|موافق|OK|Add|Install)$")
    if conf:
        tapnode(conf, tag + "-confirm")
    time.sleep(10)
    shot(tag + "-imported")
    return want


def launch_guest(tag):
    nodes = dump(tag + "-vault")
    guest = None
    for n in nodes:
        t = (n["text"] or n["desc"]).strip()
        if t and t not in ("Vault", "User 0", "Delete space", "SETTING", "More options", "TODO", "Empty"):
            guest = n; break
    if not guest:
        log(tag + "-NO-GUEST"); FAILS.append("no-guest"); return False
    log(tag + "-GUEST " + (guest["text"] or guest["desc"])[:50])
    tapnode(guest, tag + "-tap")
    for i in range(8):
        time.sleep(2)
        log(tag + "-T%02d focus=%s" % (i * 2, focus()[:130]))
        if i in (2, 5):
            shot("%s-t%d" % (tag, i))
            brightness_local("%s/%s-t%d.png" % (SHOTS, tag, i))
    shot(tag + "-final")
    brightness_local("%s/%s-final.png" % (SHOTS, tag))
    log(tag + "-SCREEN " + top_text(dump(tag + "-dump"))[:300])
    log(tag + "-GUESTWINDOW " + (shell("logcat -d -v time | grep -i 'guest window' | tail -20").replace("\n", " ; ") or "(no guest window line)"))
    log(tag + "-EXIT " + shell("dumpsys activity exit-info %s | head -16" % PKG).replace("\n", " ; ")[:800])
    log(tag + "-CRASH " + (shell("logcat -d | grep -A 12 'FATAL EXCEPTION' | head -25") or "none"))
    log(tag + "-TRACE " + runas("cat files/trace-*.txt 2>/dev/null | tail -20")[:900])
    return "view.main.MainActivity" not in focus()


def main():
    log("### ALA vc154 GUEST+MEDIA TEST " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    log("abilist: " + shell("getprop ro.product.cpu.abilist"))
    log("--- PHASE A: base vc152")
    log(run(["install", "-r", APK2], t=300))
    log("pkg152: " + shell("dumpsys package %s | grep -E 'versionCode' | head -1" % PKG).replace("\n", " ; "))
    shell("logcat -c")
    log(shell("am start -W -n %s" % CALC)); time.sleep(4)
    shot("01-launch")
    setup_pin_if_needed("B")
    shell("input keyevent 4"); time.sleep(2)
    v = unlock("C")
    if v is None:
        shot("02-vault-failed"); log("C-FAILED " + focus()[:200]); finish(); return
    shot("02-vault"); log("C-VAULT " + top_text(v)[:200]); log("PIN-USED " + PIN)
    pick_guest("I")
    log("A-VAULTLIST " + top_text(dump("I-list"))[:250])

    log("--- PHASE B: update to vc154 over vc152")
    log(run(["install", "-r", APK], t=300))
    log("pkg154: " + shell("dumpsys package %s | grep -E 'versionCode|lastUpdateTime' | head -3" % PKG).replace("\n", " ; "))
    shell("logcat -c")
    log(shell("am start -W -n %s" % CALC)); time.sleep(4)
    log("U-FOCUS " + focus()[:150]); log("U-SCREEN " + top_text(dump("U-first"))[:200])
    shot("03-after-update")
    if "PinSetupActivity" in focus():
        log("U-PINSETUP-SHOWN-DATA-WIPED"); FAILS.append("data-wiped")
        setup_pin_if_needed("U2"); shell("input keyevent 4"); time.sleep(2)
    v = unlock("U3")
    if v is None:
        shot("03-unlock-failed"); log("U3-FAILED " + focus()[:200]); finish(); return
    shot("03-vault-after-update"); log("U3-VAULT " + top_text(v)[:250])

    log("--- PHASE C: launch guest (vc154)")
    ok = launch_guest("G")
    if not ok:
        log("--- PHASE C2: retry with --abi armeabi-v7a")
        log(run(["install", "-r", "--abi", "armeabi-v7a", APK], t=300))
        log("ABI-AFTER " + shell("dumpsys package %s | grep -iE 'primaryCpuAbi|secondaryCpuAbi' | head -4" % PKG).replace("\n", " ; ")[:400])
        shell("am force-stop %s" % PKG); time.sleep(2); shell("logcat -c")
        log(shell("am start -W -n %s" % CALC)); time.sleep(4)
        v = unlock("R1")
        if v is not None:
            shot("05-vault-abi"); log("R1-VAULT " + top_text(v)[:200])
            launch_guest("R")

    log("--- PHASE D: provider + upload logs")
    log("P-PROVIDER " + shell("dumpsys package %s | grep -iE 'UploadProvider|upload' | head -6" % PKG).replace("\n", " ; ")[:700])
    log("P-QUERY " + shell("content query --uri content://top.niunaijun.blackboxa32.v2.upload/ --projection _display_name:_size 2>&1 | head -6").replace("\n", " ; ")[:500])
    log("P-FILES " + runas("ls -lR files 2>&1 | head -30")[:900])
    log("P-UPLOADLOG " + (shell("logcat -d -v time | grep -i 'vaultx-upload' | tail -20").replace("\n", " ; ") or "(no vaultx-upload line)"))
    log("MEDIA-LOCAL " + shell("ls -l /sdcard/Pictures/الآلة /sdcard/Download 2>&1 | head -20").replace("\n", " ; ")[:600])
    finish()


def finish():
    log("--- EXIT INFO")
    log("EXIT-INFO " + shell("dumpsys activity exit-info %s | head -25" % PKG).replace("\n", " ; ")[:1000])
    log("CRASH: " + (shell("logcat -d | grep -A 25 'FATAL EXCEPTION' | head -45") or "none"))
    shot("99-final")
    log("--- FAILS: " + (", ".join(FAILS) if FAILS else "none"))
    log("### END " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


main()
