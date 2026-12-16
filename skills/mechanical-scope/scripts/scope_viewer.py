# -*- coding: utf-8 -*-
r"""
mechanical-scope 조사 흐름 뷰어(Liner 화면 본뜸) — RUN 폴더들의 상위 폴더(보통 research_runs)를 로컬 서버(127.0.0.1)로 띄우고
Edge/Chrome 앱 창(팝업)으로 연다. 왼쪽 사이드바 "최근 기록"에 같은 상위 폴더의 조사들이 모두 나오고, 고른 조사의 events.jsonl을 1초마다 다시 읽는다.

사용
  python scope_viewer.py RUN                 서버를 띄우고(이미 떠 있으면 그대로) RUN을 연 팝업 창을 연다
                                             기본 = Liner 크기 창(약 860×650)을 Claude 앱 창 바깥 빈자리에 놓는다(2026-12-13 사용자 지시)
  python scope_viewer.py                     조사 없이 새 조사 화면으로 연다(기록 폴더는 스킬 폴더와 같은 위치의 research_runs)
  python scope_viewer.py RUN --big           넓은 창(사이드바 + 대화 + 출처 패널)으로 연다
  python scope_viewer.py RUN --tall          화면 오른쪽 끝 좁고 긴 창(480 폭)으로 연다
  python scope_viewer.py RUN --here          Claude 창이 꽉 차 있어도 다른 모니터로 보내지 않고 같은 모니터 끝에 연다
  (팝업은 늘 하나만 둔다 — 새로 열면 이 뷰어 전용 프로필의 옛 창은 닫힌다. 다른 조사는 창 안 사이드바에서 고른다)
  python scope_viewer.py RUN --no-popup      서버만 띄우고 주소만 출력
  python scope_viewer.py RUN --stop          서버를 끈다(같은 상위 폴더의 모든 조사 창이 멈춘다)
  python scope_viewer.py RUN --restart       서버만 같은 포트·같은 키로 다시 띄운다(scope_server.js를 고친 뒤, 열린 창은 그대로 이어짐)
서버는 scope_server.js(node, 설치 없음)이고 127.0.0.1에만 묶인다. 팝업 입력창·후속 질문·되묻기 답은 이 서버가 받아
Claude Code(`claude -p`, 조사마다 대화를 이어 감)를 돌리고 진행을 events.jsonl에 기록한다. 쓰기 요청은 창마다 새로 만든 비밀 키로만 받는다.
claude 명령이 로그인되어 있어야 한다(터미널에서 claude 실행 → /login, 한 번만). 함수 정의 없이 인라인.
"""
import sys, os, json, shutil, socket, subprocess, time, urllib.request, urllib.parse, webbrowser, tempfile, secrets

if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
    print(__doc__); sys.exit(0)
HERE = os.path.dirname(os.path.realpath(__file__))     # 정션(~/.claude/skills/mechanical-scope)을 거쳐도 실제 폴더 기준
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]; OPT = set(a for a in sys.argv[1:] if a.startswith("--"))
if ARGS:
    RUN = os.path.abspath(ARGS[0]); ROOT = os.path.dirname(RUN); NAME = os.path.basename(RUN)
else:                    # 조사 없이 열기 → 새 조사 화면
    ROOT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "research_runs"); RUN = None; NAME = ""
VDIR = os.path.join(ROOT, "_viewer"); INFO = os.path.join(VDIR, "server.json")
if RUN: os.makedirs(RUN, exist_ok=True)
os.makedirs(VDIR, exist_ok=True)

if "--stop" in OPT:
    if os.path.exists(INFO):
        pid = json.load(open(INFO, encoding="utf-8")).get("pid")
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        os.remove(INFO); print("뷰어 서버를 껐다(pid %s)" % pid)
    else:
        print("떠 있는 뷰어 서버가 없다")
    sys.exit(0)

for _fn in os.listdir(os.path.join(HERE, "viewer")):   # 화면 파일(index.html·logo.png) 항상 최신판으로
    shutil.copyfile(os.path.join(HERE, "viewer", _fn), os.path.join(VDIR, _fn))
if RUN and not os.path.exists(os.path.join(RUN, "events.jsonl")):
    open(os.path.join(RUN, "events.jsonl"), "a", encoding="utf-8").close()

base = None; key = ""; reuse = None
if "--restart" in OPT and os.path.exists(INFO):   # 같은 포트·키로 서버만 새로 띄움
    old = json.load(open(INFO, encoding="utf-8"))
    subprocess.run(["taskkill", "/PID", str(old.get("pid")), "/F"], capture_output=True); time.sleep(0.5)
    if old.get("key"): reuse = (int(old["base"].rsplit(":", 1)[1]), old["key"])
    os.remove(INFO); OPT.add("--no-popup")
if os.path.exists(INFO):        # 이미 떠 있는 서버가 살아 있으면 그대로 쓴다
    old = json.load(open(INFO, encoding="utf-8"))
    try:
        urllib.request.urlopen(old["base"] + "/_api/runs", timeout=1).read(64); base = old["base"]; key = old.get("key", "")
    except Exception:
        base = None
        subprocess.run(["taskkill", "/PID", str(old.get("pid")), "/F"], capture_output=True)   # 응답 없는 옛 서버 정리
    if base and not key:          # 옛 서버(파이썬 http.server)면 끄고 새로 띄운다
        subprocess.run(["taskkill", "/PID", str(old.get("pid")), "/F"], capture_output=True); base = None
if base is None:
    s = socket.socket(); s.bind(("127.0.0.1", reuse[0] if reuse else 0)); port = s.getsockname()[1]; s.close()
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS) if os.name == "nt" else 0
    node = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
    key = reuse[1] if reuse else secrets.token_hex(16)
    env = dict(os.environ, SCOPE_KEY=key, SCOPE_CLAUDE=shutil.which("claude") or os.path.expanduser(r"~\.local\bin\claude.exe"))
    p = subprocess.Popen([node, os.path.join(HERE, "scope_server.js"), ROOT, str(port)], env=env,
                         stdout=subprocess.DEVNULL, stderr=open(os.path.join(VDIR, "server_stderr.log"), "a", encoding="utf-8"), stdin=subprocess.DEVNULL, creationflags=flags)
    base = "http://127.0.0.1:%d" % port
    for i in range(50):
        try:
            urllib.request.urlopen(base + "/_api/runs", timeout=0.5).read(64); break
        except Exception:
            time.sleep(0.1)
    json.dump({"pid": p.pid, "base": base, "root": ROOT, "key": key}, open(INFO, "w", encoding="utf-8"), ensure_ascii=False)
url = base + "/_viewer/index.html?" + ("run=" + urllib.parse.quote(NAME) + "&" if NAME else "") + "k=" + key
print("뷰어 주소:", url)

if "--no-popup" not in OPT:
    cand = [shutil.which("msedge"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            shutil.which("chrome"), r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    exe = next((c for c in cand if c and os.path.exists(c)), None)
    if exe:
        prof = os.path.join(tempfile.gettempdir(), "mechanical-scope-viewer-profile")   # 따로 쓰는 프로필 → 평소 브라우저와 섞이지 않는 독립 창
        sw, sh = 1920, 1080
        try:
            import ctypes
            sw, sh = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
        except Exception:
            pass
        if "--big" in OPT:
            ww, wh = min(1440, sw - 40), min(900, sh - 80); wx, wy = max(0, (sw - ww) // 2), 30
        elif "--tall" in OPT:   # 화면 오른쪽 끝 좁고 긴 창
            ww, wh = 480, max(600, min(sh - 70, 1000)); wx, wy = max(0, sw - ww - 8), 8
        else:                   # 기본: Liner 크기 창을 Claude 앱 창 바깥 빈자리에(2026-12-13)
            ww, wh = 860, 650; wx, wy = max(0, sw - ww - 16), max(0, (sh - 48 - wh) // 2)
            ps = ("Add-Type -AssemblyName System.Windows.Forms; Add-Type 'using System; using System.Runtime.InteropServices; public class WR { [StructLayout(LayoutKind.Sequential)] public struct R { public int L,T,Rt,B; } [DllImport(\"user32.dll\")] public static extern bool GetWindowRect(IntPtr h, out R r); }';"
                  "$o=@{}; $c=Get-Process claude -EA SilentlyContinue | ? { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -eq 'Claude' } | select -First 1;"
                  "if($c){ $r=New-Object WR+R; [void][WR]::GetWindowRect($c.MainWindowHandle,[ref]$r); $o.c=@($r.L,$r.T,$r.Rt,$r.B); $w=[System.Windows.Forms.Screen]::FromHandle($c.MainWindowHandle).WorkingArea; $o.w=@($w.X,$w.Y,$w.Right,$w.Bottom) }; $o.s=@([System.Windows.Forms.Screen]::AllScreens | % { ,@($_.WorkingArea.X,$_.WorkingArea.Y,$_.WorkingArea.Right,$_.WorkingArea.Bottom) });"
                  "$o | ConvertTo-Json -Compress")
            try:
                g = json.loads(subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=15).stdout or "{}")
            except Exception:
                g = {}
            if g.get("c") and g.get("w"):
                cl, ct, cr, cb = g["c"]; wl, wt, wr, wb = g["w"]
                cl, cr = max(cl, wl), min(cr, wr)                  # 최대화 창 테두리 보정
                fr, fl = wr - cr, cl - wl                          # Claude 창 오른쪽·왼쪽 빈 폭
                wh = min(wh, wb - wt - 16); wy = wt + max(8, (wb - wt - wh) // 2)
                if max(fr, fl) >= 640:                             # 빈자리에 쏙(폭은 빈자리에 맞춰 860까지)
                    ww = min(860, max(fr, fl) - 12); wx = cr + 6 if fr >= fl else cl - ww - 6
                else:
                    oth = [x for x in (g.get("s") or []) if isinstance(x, list) and x != [wl, wt, wr, wb] and x[2] - x[0] >= 700 and x[3] - x[1] >= 560]
                    if oth and "--here" not in OPT:              # Claude 모니터에 자리가 없으면 다른 모니터로(Claude 창 밖)
                        ol, ot, orr, ob = oth[0]; wh = min(650, ob - ot - 16); ww = min(860, orr - ol - 16)
                        wx = orr - ww - 8 if ol < wl else ol + 8    # 주 모니터 쪽 가장자리에 붙임
                        wy = ot + max(8, (ob - ot - wh) // 2)
                    else:                                          # 모니터가 하나면 넓은 쪽 끝에 붙여 Claude를 덜 가림
                        wx = wr - ww - 8 if fr >= fl else wl + 8
                print("Claude 창 %s, 팝업 위치 (%d,%d) 크기 %d×%d" % (g["c"], wx, wy, ww, wh))
        # 팝업은 하나만: 이 뷰어 전용 프로필로 떠 있는 옛 창을 먼저 닫는다(같은 자리에 창이 겹쳐 쌓여 예전 창이 앞에 오던 문제, 2026-12-11)
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' or Name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*mechanical-scope-viewer-profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                       capture_output=True); time.sleep(0.8)
        subprocess.Popen([exe, "--app=" + url, "--window-size=%d,%d" % (ww, wh), "--window-position=%d,%d" % (wx, wy), "--user-data-dir=" + prof, "--no-first-run", "--no-default-browser-check"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Edge는 다른 모니터 좌표(음수 등)를 무시하기도 해서, 창이 뜨면 직접 옮긴다
        mv = ("Add-Type 'using System; using System.Runtime.InteropServices; public class WM { [DllImport(\"user32.dll\")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int w, int hh, uint f); }';"
              "for($i=0;$i -lt 40;$i++){ $p=Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' or Name='chrome.exe'\" | ? { $_.CommandLine -like '*mechanical-scope-viewer-profile*' } | % { Get-Process -Id $_.ProcessId -EA SilentlyContinue } | ? { $_.MainWindowHandle -ne 0 } | select -First 1;"
              " if($p){ [void][WM]::SetWindowPos($p.MainWindowHandle,[IntPtr]::Zero,@XYWH@,0x0044); Start-Sleep -Milliseconds 150; [void][WM]::SetWindowPos($p.MainWindowHandle,[IntPtr]::Zero,@XYWH@,0x0044); 'moved'; break }; Start-Sleep -Milliseconds 250 }").replace("@XYWH@", "%d,%d,%d,%d" % (wx, wy, ww, wh))
        subprocess.run(["powershell", "-NoProfile", "-Command", mv], capture_output=True, timeout=30)
        print("팝업 창을 열었다:", os.path.basename(exe))
    else:
        webbrowser.open(url); print("Edge/Chrome을 찾지 못해 기본 브라우저로 열었다")
