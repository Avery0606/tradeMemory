"""Measure real WebView2 frame intervals and long tasks in an isolated sample workspace."""
import json
import os
import platform
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from support.desktop import DesktopCheck, run_window
from tradememory.desktop import create_window


def measure(t, active):
    def metrics():
        return {m["name"]: m["value"] for m in t.cdp("Performance.getMetrics")["metrics"]}

    before = metrics()
    t.js("""
        window.framesMs = []
        window.tasksMs = []
        window.animations = []
        window.taskObserver = new PerformanceObserver(list => {
          for (const entry of list.getEntries()) tasksMs.push(entry.duration)
        })
        taskObserver.observe({type:'longtask'})
        window.sampleStart = performance.now()
        window.previousFrame = 0
        function sample(now) {
          if (previousFrame) framesMs.push(now-previousFrame)
          previousFrame = now
          if (now-sampleStart < 10000) requestAnimationFrame(sample)
          else window.finishedSample = true
        }
        window.finishedSample = false
        requestAnimationFrame(sample)
        window.onMotion = e => animations.push(e.animationName)
        document.addEventListener('animationstart', onMotion)
        document.addEventListener('transitionstart', onMotion)
    """)
    if active:
        t.js("""
            for(let i=0;i<10;i++) {
              setTimeout(()=>{
                const mark=document.querySelector('.empty .brandmark')
                const box=mark.getBoundingClientRect()
                mark.dispatchEvent(new PointerEvent('pointermove',{clientX:box.left+8,clientY:box.top+8}))
              },i*1000)
              setTimeout(()=>document.querySelector('.empty .brandmark').dispatchEvent(new PointerEvent('pointerleave')),i*1000+160)
              setTimeout(()=>document.querySelector('#close-navigation').click(),i*1000+260)
              setTimeout(()=>document.querySelector('#nav-toggle')?.click(),i*1000+630)
            }
        """)
    time.sleep(10.1)
    t.wait("window.finishedSample")
    t.js("""
        taskObserver.disconnect()
        document.removeEventListener('animationstart', onMotion)
        document.removeEventListener('transitionstart', onMotion)
    """)
    after = metrics()
    raw = t.js("framesMs")
    intervals = sorted(raw)
    assert intervals
    median = intervals[len(intervals)//2]
    result = {
        "mode": "active" if active else "idle",
        "frames": len(intervals),
        "p50_ms": round(median, 2),
        "p95_ms": round(intervals[int(len(intervals)*.95)], 2),
        "max_ms": round(max(intervals), 2),
        "gaps_over_25ms": sum(ms > 25 for ms in intervals),
        "estimated_missed_intervals": sum(max(0, round(ms/median)-1) for ms in raw),
        "task_time_ms": round((after["TaskDuration"]-before["TaskDuration"])*1000, 2),
        "long_tasks_ms": t.js("tasksMs"),
        "css_starts": t.js("animations.length"),
        "remaining": t.js("document.getAnimations().length"),
    }
    print(json.dumps(result), flush=True)
    if os.getenv("TRADEMEMORY_SCREENSHOTS"):
        folder = Path(os.environ["TRADEMEMORY_SCREENSHOTS"])
        (folder / (result["mode"] + ".json")).write_text(
            json.dumps(dict(result, intervals_ms=[round(ms, 3) for ms in raw])), encoding="utf-8")
    if not active:
        assert not result["css_starts"] and not result["remaining"]


def check(t):
    t.setup()
    t.cdp("Performance.enable")
    print(platform.platform(), t.js("navigator.userAgent"), t.js("[innerWidth,innerHeight,devicePixelRatio]"))
    t.wait("document.getAnimations().length===0")
    measure(t, True)
    measure(t, False)
    t.click("#close-navigation")
    t.js("document.documentElement.dataset.motion='reduce'")
    t.wait("!document.getAnimations().length")
    t.click("#nav-toggle")
    t.wait("!!document.querySelector('#draft')")
    assert t.js("document.getAnimations().length===0")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        root = Path(directory)
        window = create_window(root, sample=True)
        run_window(window, lambda: check(DesktopCheck(window, root)))
