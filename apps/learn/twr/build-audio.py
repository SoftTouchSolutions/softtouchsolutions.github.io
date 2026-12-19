#!/usr/bin/env python3
"""Pre-render the tutorial narration to audio/ so it works anywhere (GitHub Pages, offline).

  python3 build-audio.py [--force]

Reads every spoken line from index.html (slide bullets, paragraphs, the "tap for code" hint), speaks each
with the same engine as the Claude Stop hook (tts.py: piper by default) and writes audio/NNN.mp3 plus
audio/manifest.js, which maps each spoken text to its file. Unchanged lines are reused, so re-run it
whenever the slide text changes and commit the audio/ folder. Needs node and ffmpeg.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from html import unescape
from pathlib import Path

HERE = Path(__file__).resolve().parent
TTS_DIR = Path(os.environ.get('TTS_SCRIPTS', '/home/john/work/fav/rsr/ee/dds/skills/scripts'))
sys.path.insert(0, str(TTS_DIR))
import tts  # noqa: E402

OUT = HERE / 'audio'


def plain(h):  # must match plain() in index.html
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]*>', '', h))).strip()


def spoken_lines():
    src = (HERE / 'index.html').read_text(encoding='utf-8')
    script = src[src.rindex('<script>') + 8:src.rindex('</script>')]
    head = script[:script.index('/* ============================================================\n   Engine')]
    hint = re.search(r"const HINT = '([^']*)'", script).group(1)
    js = head + f"\nconsole.log(JSON.stringify({{S, hint: {json.dumps(hint)}}}));"
    out = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    lines = []
    for s in data['S']:
        for x in s.get('b', []):
            lines.append(plain(x))
        for i, x in enumerate(s.get('p', [])):
            last = i == len(s['p']) - 1
            lines.append(plain(x))
            if last and s.get('code'):                 # last paragraph is also read with the hint appended
                lines.append(plain(x + '. ' + data['hint']))
        if s.get('code') and s.get('b'):
            pass
    lines.append(plain(data['hint']))
    seen, uniq = set(), []
    for l in lines:
        if l and l not in seen:
            seen.add(l)
            uniq.append(l)
    return uniq


def main():
    force = '--force' in sys.argv
    OUT.mkdir(exist_ok=True)
    old = {}
    mf = OUT / 'manifest.js'
    if mf.exists() and not force:
        try:
            old = json.loads(mf.read_text(encoding='utf-8').split('=', 1)[1].rstrip().rstrip(';'))
        except (ValueError, IndexError):
            pass
    cfg = tts.load_config()
    engine = tts.pick_engine(cfg)
    if engine == 'system':
        sys.exit('Needs a neural engine (piper/kokoro/speechify); see tts.py setup-piper.')
    tts.ensure_dirs()
    server = tts.LocalServer(engine, cfg) if engine != 'speechify' else None

    lines = spoken_lines()
    manifest = {}
    for n, text in enumerate(lines, 1):
        name = f'{n:03d}.mp3'
        if old.get(text) == name and (OUT / name).exists():
            manifest[text] = name
            continue
        speech = tts.to_speech_text(text)
        wavs = []
        for chunk in tts.split_chunks(speech, 350 if server else 1500):
            wavs.append(server.synth(chunk) if server else tts.synth_speechify(cfg, chunk))
        with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as lst:
            lst.write(''.join(f"file '{w}'\n" for w in wavs))
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst.name,
                        '-ac', '1', '-codec:a', 'libmp3lame', '-b:a', '48k', str(OUT / name)], check=True)
        os.unlink(lst.name)
        for w in wavs:
            Path(w).unlink(missing_ok=True)
        manifest[text] = name
        print(f'{n}/{len(lines)} {text[:60]}')
    if server:
        server.close()
    for f in OUT.glob('*.mp3'):                         # drop clips for lines that no longer exist
        if f.name not in manifest.values():
            f.unlink()
    mf.write_text('window.NARRATION = ' + json.dumps(manifest, indent=1, ensure_ascii=False) + ';\n', encoding='utf-8')
    print(f'done: {len(manifest)} clips, {sum(f.stat().st_size for f in OUT.glob("*.mp3"))//1024} KB')


main()
