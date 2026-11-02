"""A character's portrait from GPT's image model through the Codex CLI (the way RA3-CampaignLab's
experimental/units/concept_gpt.py draws concept sheets): a frontal head-and-shoulders photo in the look of Red Alert 3's
live-action comms windows, the still a talking-head model is driven from.

  python -I -X utf8 tools/portrait_gpt.py <name> [<note for this round>]   -> work/cutscene_probe/portrait/<name>/p<N>.png
"""
import glob
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'work', 'cutscene_probe', 'portrait')
CODEX_IMAGES = os.path.join(os.path.expanduser('~'), '.codex', 'generated_images')

STYLE = '''Style: a still from the live-action comms videos of Red Alert 3 (2008): a real actor shot in a studio set,
slightly theatrical lighting, a little saturated and glossy like 2000s TV, shallow depth of field. Photorealistic
live-action photograph of a real person, NOT a painting, NOT 3D, NOT anime, NOT a game render.
Framing (important, a talking-head video model is driven from this single image): square 1:1 image, one person only,
head and shoulders, the face large (head fills about 55 percent of the frame height), perfectly frontal, eyes looking
straight into the camera, shoulders level, neutral calm expression, mouth gently CLOSED, teeth not visible, hair not
covering the face, nothing in front of the face (no hand, microphone or headset boom), even soft key light on the face.
Background: an Allied military command room, blurred: dark blue-grey walls, tactical map screens glowing cyan and
white, a little equipment, out of focus. No text, no logos, no captions, no watermark, no on-screen interface.'''

PEOPLE = {
    'voss': '''Subject: Lena Voss, an Allied (Peacekeeper) intelligence officer, a British woman of about thirty. Crisp,
alert, dry and slightly ironic bearing; sharp intelligent eyes, a hint of scepticism. Short practical dark-blonde hair
tied back, light make-up. She wears a dark navy-and-steel-grey Allied officer's uniform jacket with a high collar,
small rank insignia and a subtle pale-blue Allied emblem patch on the shoulder, over a white shirt collar.''',
}


def codex():
    if os.environ.get('CNV_CODEX'):
        return os.environ['CNV_CODEX']
    loc = subprocess.run(['pwsh', '-NoProfile', '-Command', '(Get-AppxPackage OpenAI.Codex).InstallLocation'],
                         capture_output=True, text=True).stdout.strip()
    exe = os.path.join(loc, 'app', 'resources', 'codex.exe')
    if not loc or not os.path.exists(exe):
        raise SystemExit('codex.exe not found (set CNV_CODEX)')
    return exe


def generate(name, note=''):
    out = os.path.join(OUT, name)
    os.makedirs(out, exist_ok=True)
    n = 1 + sum(1 for f in os.listdir(out) if f.startswith('p') and f.endswith('.png'))
    run = os.path.join(out, f'p{n}_run')
    os.makedirs(run, exist_ok=True)
    text = ('Generate one image with your image generation tool, and reply only with "done".\n\n'
            + PEOPLE[name] + '\n\n' + STYLE + (f'\n\nThis round: {note}' if note else ''))
    open(os.path.join(run, 'prompt.txt'), 'w', encoding='utf-8').write(text)
    cmd = [codex(), 'exec', '--skip-git-repo-check', '-s', 'read-only', '-C', run, '--json',
           '-o', os.path.join(run, 'last.txt'), '-']
    with open(os.path.join(run, 'events.jsonl'), 'w', encoding='utf-8') as ev, \
            open(os.path.join(run, 'stderr.txt'), 'w', encoding='utf-8') as err:
        subprocess.run(cmd, input=text, text=True, encoding='utf-8', stdout=ev, stderr=err, check=True, cwd=run)
    thread = None
    for line in open(os.path.join(run, 'events.jsonl'), encoding='utf-8'):
        e = json.loads(line)
        if e.get('type') == 'thread.started':
            thread = e['thread_id']
    images = sorted(glob.glob(os.path.join(CODEX_IMAGES, thread or '-', '*.png')), key=os.path.getmtime)
    if not images:
        raise SystemExit(f'no image from thread {thread}; see {run}')
    dst = os.path.join(out, f'p{n}.png')
    shutil.copy(images[-1], dst)
    print(dst)
    return dst


if __name__ == '__main__':
    generate(sys.argv[1], ' '.join(sys.argv[2:]))
