"""WebView2 integration of agent controls and local fallback without live model calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
from support.desktop import DesktopCheck, run_window
from tradememory.desktop import create_window


def check(root):
    window = create_window(root)
    bridge = window._js_api
    bridge.dictate_once = lambda: {"text": "本机听写样本"}

    def verify():
        t = DesktopCheck(window, root)
        t.setup()
        t.fill("保留草稿")
        t.click("#agent-hub")
        t.wait("document.querySelectorAll('[data-region]').length===6")
        t.wait("document.querySelector('.lens img')?.naturalWidth>0 || document.querySelector('.lens canvas')?.style.visibility==='visible'")
        t.click("[data-region=input]")
        t.wait("!!document.querySelector('.inspector input:enabled')")
        t.click(".inspector label:nth-of-type(2) input")
        t.wait("!!document.querySelector('[aria-label=语音输入]')")
        assert bridge.agent_preferences()["values"]["dictate"]
        t.click(".hub-back")
        t.click("[data-region=skills]")
        t.wait("document.querySelectorAll('.inspector input:enabled').length===9")
        t.click(".inspector input")
        t.wait("!!document.querySelector('.inspector input:enabled:not(:checked)')")
        assert len(bridge.agent_preferences()["values"]["disabled_skills"])==1
        t.click(".hub-back")
        t.click("[data-region=output]")
        t.js("const select=document.querySelector('.inspector select'); select.value='brief'; select.dispatchEvent(new Event('change'))")
        t.wait("!!document.querySelector('.inspector select:enabled')")
        assert bridge.agent_preferences()["values"]["style"]=="brief"
        t.js("window.speechSynthesis.getVoices()")
        print("WebView2 local voice languages", t.js("speechSynthesis.getVoices().filter(v=>v.localService).map(v=>v.lang)"))
        t.click(".hub-close")
        t.click("[aria-label=语音输入]")
        t.wait("d().value==='保留草稿本机听写样本'")
        t.click(".selector")
        t.click(".manage button")
        t.wait("!!document.querySelector('.agent-hub[open] #model-name')")
        t.js("const e=document.querySelector('#model-name');e.value='test';e.dispatchEvent(new Event('input'))")
        t.click(".hub-back")
        t.wait("!!document.querySelector('.confirm-settings[open]')")
        t.click(".confirm-settings .outline")
        t.wait("!document.querySelector('.confirm-settings').open && document.querySelector('#model-name').value==='test'")
        t.click(".hub-close")
        t.wait("!!document.querySelector('.confirm-settings[open] .primary')")
        t.click(".confirm-settings .primary")
        t.wait("!document.querySelector('dialog[open]')")
        assert t.js("d().value")== "保留草稿本机听写样本"
        print("Hub routing, skills, input, output, mocked dictation, discard/cancel and draft preservation passed")
    run_window(window, verify)


if __name__=="__main__":
    with TemporaryDirectory() as folder:
        check(Path(folder))
