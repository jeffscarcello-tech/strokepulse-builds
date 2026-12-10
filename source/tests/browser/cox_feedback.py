# Cox mode anti-feedback: a steady whine on the mic is caught (speakers cut, notch set, volume down, toast);
# a voice-like signal passes to the speakers; silence keeps the speaker path closed. Uses Chromium's fake mic fed from WAV files.
import asyncio, sys, os, wave, numpy as np
from playwright.async_api import async_playwright
U = sys.argv[1] if len(sys.argv) > 1 else 'https://127.0.0.1:8787/'
OK = []
def check(c, msg, extra=''): OK.append(c); print('PASS' if c else 'FAIL', msg, extra)
def wav(name, x, sr=48000):
    p = '/tmp/' + name; x = (np.clip(x, -1, 1) * 32767).astype('<i2'); f = wave.open(p, 'wb'); f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr); f.writeframes(x.tobytes()); f.close(); return p
sr = 48000; t = np.arange(sr * 12) / sr; rng = np.random.default_rng(1)
f0 = 140 + 40 * np.sin(2 * np.pi * 0.7 * t) + 15 * np.sin(2 * np.pi * 3.1 * t); ph = 2 * np.pi * np.cumsum(f0) / sr
voice = sum((0.5 / k) * np.sin(k * ph) for k in range(1, 25)); env = np.convolve((np.sin(2 * np.pi * 2.2 * t) > -0.2).astype(float), np.ones(400) / 400, 'same')
FILES = { 'howl': wav('howl.wav', 0.3 * np.sin(2 * np.pi * 2600 * t) + 0.002 * rng.standard_normal(len(t))),
          'voice': wav('voice.wav', 0.25 * voice * env + 0.003 * rng.standard_normal(len(t))),
          'quiet': wav('quiet.wav', 0.0015 * rng.standard_normal(len(t))) }
async def run(p, kind, w=390, h=844):
    b = await p.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', '--use-file-for-fake-audio-capture=' + FILES[kind], '--autoplay-policy=no-user-gesture-required'])
    ctx = await b.new_context(viewport={'width':w,'height':h}, has_touch=True, is_mobile=w < 600, ignore_https_errors=True, service_workers='block', permissions=['microphone'])
    pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(U); await pg.wait_for_timeout(800)
    await pg.evaluate("()=>{ localStorage.clear(); localStorage.setItem('sp_cox', JSON.stringify({ on:true, pass:'1', vol:1, live:'0' })); }"); await pg.reload(); await pg.wait_for_timeout(1500)
    await pg.tap('#cbMic'); await pg.wait_for_timeout(4000)
    toast = await pg.evaluate("document.getElementById('toast').textContent")
    s = await pg.evaluate("(()=>{ const M=COX._mic(); return { stream:!!M.stream, howls:M.howls||0, cut:M.cut, gate:M.gate.gain.value, notches:M.notch.map(n=>[Math.round(n.frequency.value), n.gain.value]), vol:M.gain.gain.value, agc:(M.stream.getAudioTracks()[0].getSettings()||{}).autoGainControl } })()")
    if kind == 'howl':
        check(s['howls'] >= 1, f'{w}px whine is caught as feedback', s['howls'])
        check(sum(1 for f, g in s['notches'] if abs(f - 2600) < 60 and g < -20) == 1, f'{w}px one notch placed on the whine', s['notches'])
        check(s['cut'] < 1 and s['vol'] < 1, f'{w}px speaker volume stepped down', [round(s['cut'], 2), round(s['vol'], 2)])
        check('Feedback' in toast, f'{w}px toast tells the cox', toast)
        await pg.wait_for_timeout(3000)
        s2 = await pg.evaluate("COX._mic().cut")
        check(s2 >= 0.5, f'{w}px volume never cut below half', round(s2, 2))
    if kind == 'voice':
        check(s['howls'] == 0, f'{w}px a voice is not mistaken for feedback', s['howls'])
        opened = await pg.evaluate("new Promise(ok=>{ let n=0, k=0; const T=setInterval(()=>{ if(COX._mic().gate.gain.value>0.5) n++; if(++k>=100){ clearInterval(T); ok(n) } },30) })")
        check(opened > 20, f'{w}px voice opens the speaker path', opened)
    if kind == 'quiet':
        mx = await pg.evaluate("new Promise(ok=>{ let m=0, k=0; const T=setInterval(()=>{ m=Math.max(m, COX._mic().gate.gain.value); if(++k>=60){ clearInterval(T); ok(m) } },30) })")
        check(mx < 0.05 and s['howls'] == 0, f'{w}px silence keeps the speakers closed', round(mx, 3))
    check(s['agc'] is False or s['agc'] is None, f'{w}px auto gain off', s['agc'])
    check(not errs, f'{w}px no page errors ({kind})', errs)
    await b.close()
async def main():
    async with async_playwright() as p:
        for k in ('howl', 'voice', 'quiet'): await run(p, k)
        await run(p, 'howl', 1280, 900)
    print('ALL PASS' if all(OK) else 'SOME FAILED')
asyncio.run(main())
