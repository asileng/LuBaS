"""试音页探针：主持人 / 辩手都能试音、回放、确认返回。"""
from __future__ import annotations
import argparse, os
from pathlib import Path
from playwright.sync_api import sync_playwright
CHROME=os.environ.get("CHROME_BIN","/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome")
FAILS=[]; SHOTS=Path(__file__).resolve().parents[1]/"docs"/"logs"
def check(n,c,e=""):
    print(f"{'PASS' if c else 'FAIL'}  {n}"+(f"  | {e}" if e else ""),flush=True)
    if not c: FAILS.append(n)
def run(browser, base, url, key, back, shot):
    ctx=browser.new_context(viewport={"width":390,"height":844})
    pg=ctx.new_page(); errs=[]
    pg.on("pageerror",lambda e: errs.append(str(e)))
    pg.goto(base+url,wait_until="domcontentloaded")
    pg.click("#micBtn")
    pg.wait_for_function("() => !document.getElementById('recBtn').disabled",timeout=10000)
    check(f"{key} 麦克风已启用",True)
    pg.click("#recBtn")
    pg.wait_for_selector("#playback:not(.hidden)",timeout=15000)
    check(f"{key} 有回放",True)
    pg.wait_for_selector("#okBtn:not(.hidden)",timeout=5000)
    pg.screenshot(path=str(SHOTS/shot))
    pg.click("#okBtn")
    pg.wait_for_url("**"+back,timeout=10000)
    saved=pg.evaluate(f"localStorage.getItem('micChecked:{key}')")
    check(f"{key} 确认已记录",bool(saved),str(saved))
    check(f"{key} 无 JS 错误",not errs,"; ".join(errs[:3]))
    ctx.close()
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--base",default="http://127.0.0.1:8019"); ap.add_argument("--fake-mic",required=True)
    args=ap.parse_args(); base=args.base.rstrip("/")
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=CHROME,headless=True,args=["--no-sandbox","--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream",f"--use-file-for-fake-audio-capture={args.fake_mic}"])
        run(b,base,"/mic?role=host&back=/host","host","/host","2026-11-18-mic-host.png")
        run(b,base,"/mic?seat=OO1&back=/","OO1","/","2026-11-18-mic-seat.png")
        b.close()
    if FAILS:
        print("FAILED",FAILS); raise SystemExit(1)
    print("MIC UI PROBE ALL CHECKS PASSED")
if __name__=="__main__": main()
