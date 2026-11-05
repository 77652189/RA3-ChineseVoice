r"""Online-sync regression for the high-fps plugin (SAGE-Unlocked, our CnCFpsUnlocker.dll), one command:

  pwsh -NoProfile -Command "python -I -X utf8 tools/fps_regress.py"            # 30, 60 and 120 fps, to the end of the replay
  python -I -X utf8 tools/fps_regress.py --fps 120 --speed 1                    # one setting, real time
  python -I -X utf8 tools/fps_regress.py --dll path\to\CnCFpsUnlocker.dll       # a build that is not the bench's own

What it does: plays tools/fps_regress/fix120.RA3Replay (a 16 minute skirmish on the CNV_Chaos map, four brutal AIs, recorded at
120 fps with the logic-rate fix) on the test bench, once per fps setting, to the end. The replay carries the game logic's CRC
every 45 logic frames; when the playback's logic differs from the recording's the game shows the "数据不同步" box. That box is
what an online desync looks like too: a game logic that depends on the fps setting. Pass = no box in any shot AND the
statistics screen at the end shows up on time (the whole replay ran; a logic that differs can also end the replay early). Replay and map must stay as they are (the CNVChaos mod is
rebuilt by RA3-CampaignLab's chaos_map.py if it is gone).

The bench is shared: this waits for its lock like any other run, and puts SAGEUnlocked.ini (and the dll, with --dll) back.
Exit code 0 = all settings passed, 1 = a desync, 2 = a run did not finish (no end screen, crash, bench trouble).
Background and how the check was built: SAGE-Unlocked/desync/UPSTREAM.md.
"""
import argparse
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

from PIL import Image, ImageChops, ImageStat

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, 'fps_regress')
ROOT = os.path.dirname(HERE)
LAB = os.path.dirname(ROOT)
CAMPAIGN = os.path.join(LAB, 'RA3-CampaignLab')
BENCH = os.environ.get('RA3_BENCH_DIR') or os.path.join(CAMPAIGN, 'work', 'testbench', 'RA3')
BENCH_DATA = os.path.join(BENCH, 'Data')
RUN_BENCH = os.path.join(CAMPAIGN, 'experimental', 'testbench', 'run_bench.ps1')
CHAOS_MAP = os.path.join(CAMPAIGN, 'experimental', 'testbench', 'chaos_map.py')
LOCK = os.path.join(os.environ.get('RA3_SHARED') or os.path.join(LAB, 'shared'), 'locks', 'bench.json')
DOCS = os.path.join(os.path.expanduser('~'), 'Documents', 'Red Alert 3')
REPLAYS = os.path.join(DOCS, 'Replays')
MOD = os.path.join(DOCS, 'Mods', 'CNVChaos', 'CNVChaos_1.0.skudef')
REPLAY_SRC = os.path.join(DATA_DIR, 'fix120.RA3Replay')
REPLAY_NAME = 'fps_regress.RA3Replay'
REPLAY_SECONDS = 960            # what the recording plays for at normal speed
# when the statistics screen shows up (seconds after the game started: ~60 s of menus and loading + the replay), measured on the bench
# 2026-11-05 with the fixed dll. A logic that differs from the recording does not always show the "数据不同步" box: the control run
# (hide=logicrate, 1x) went to the statistics screen after 255 s, the players of the replay were beaten early. So an end screen
# that is far too early counts as a desync too.
EXPECT_END = {1: 985, 3: 270}
END_TOLERANCE = 45
OUT = os.path.join(ROOT, 'work', 'fps_regress')

# window pixels (1280x720 bench window): the 1x/2x/3x game speed bar bottom left, the replay list rows, the buttons
SPEED_BAR = {1: (80, 688), 2: (130, 688), 3: (180, 688)}
DESYNC_BOX = (560, 185, 720, 212)     # tpl_desync.png
STATS_HEAD = (180, 20, 380, 80)       # tpl_stats.png: the statistics screen after the last frame of the replay


def log(*a):
    print(*a, flush=True)


def sha1(p):
    return hashlib.sha1(open(p, 'rb').read()).hexdigest()


def ensure_mod():
    if os.path.exists(MOD):
        return
    log('CNVChaos mod missing, rebuilding it with chaos_map.py')
    subprocess.run([sys.executable, '-I', '-X', 'utf8', CHAOS_MAP], cwd=CAMPAIGN, check=True, stdout=subprocess.DEVNULL)


def ensure_replay():
    dst = os.path.join(REPLAYS, REPLAY_NAME)
    os.makedirs(REPLAYS, exist_ok=True)
    if not os.path.exists(dst) or sha1(dst) != sha1(REPLAY_SRC):
        shutil.copy2(REPLAY_SRC, dst)


ROW_Y0, ROW_DY = 188, 19.5            # first row of the replay list and the row spacing (1280x720 window)
LIST_ACTS = '42:click:633,430;46:click:633,430;50:click:340,392;52:click:385,558'   # main menu -> 对决 -> 重播 list


def mask(img, thresh=90):
    return img.convert('L').point(lambda v: 255 if v > thresh else 0)


def locate_row():
    """Which row of the replay list is our copy: open the list on the bench, find its name by shape (the list is sorted by the
    time inside the replays, so the row depends on what else is in Replays\\; orange or white text is the same shape)."""
    wait_bench()
    out = os.path.join(OUT, 'row')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    cmd = ['pwsh', '-NoProfile', '-File', RUN_BENCH, '-Mod', MOD, '-Actions', LIST_ACTS, '-Seconds', '58', '-Shots', '56']
    subprocess.run(cmd, capture_output=True, text=True, errors='replace')
    for _ in range(90):
        if not _ra3_running():
            break
        time.sleep(1)
    shot = os.path.join(BENCH, 'shots', '056s.png')
    if not os.path.exists(shot):
        raise SystemExit('no list screenshot from the bench (is the bench busy or the game not starting?)')
    shutil.copy2(shot, out)
    tpl = mask(Image.open(os.path.join(DATA_DIR, 'tpl_row_name.png')))
    img = Image.open(shot)
    best = []
    for r in range(1, 12):
        y = int(ROW_Y0 + ROW_DY * (r - 1))
        patch = mask(img.crop((303, y - 9, 385, y + 8)))
        d = ImageStat.Stat(ImageChops.difference(patch, tpl)).mean[0]
        best.append((d, r))
    best.sort()
    if best[0][0] > 40:
        raise SystemExit('replay %s not found in the list (best match %.0f at row %d); see %s' % (REPLAY_NAME, best[0][0], best[0][1], out))
    return best[0][1]


def wait_bench(timeout=3600):
    """Queue behind other bench users (their run_bench holds bench.json while it runs)."""
    t0 = time.time()
    while os.path.exists(LOCK) or _ra3_running():
        if time.time() - t0 > timeout:
            raise SystemExit('bench is busy for more than %d s' % timeout)
        time.sleep(10)


def _ra3_running():
    r = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, errors='replace')
    return bool(re.search(r'"ra3[^"]*"', r.stdout, re.I))


CRLF = chr(13) + chr(10)


def set_ini_fps(ini_path, fps, extra=()):
    text = open(ini_path, encoding='ascii').read()
    new, n = re.subn(r'(?m)^fps=\d+', 'fps=%d' % fps, text)
    if n != 1:
        raise SystemExit('SAGEUnlocked.ini has no single fps= line')
    for line in extra:     # e.g. hide=logicrate, the negative control: the check must then report an out-of-sync
        new = new.rstrip() + CRLF + line + CRLF
    open(ini_path, 'w', encoding='ascii', newline='').write(new)


def actions(row, speed, seconds):
    # main menu -> 对决 -> 重播 -> row -> 播放 (coordinates from SAGE-Unlocked/desync/bisect.ps1 and the 2026-10-23 runs)
    acts = LIST_ACTS.split(';') + ['55:click:300,%d' % int(ROW_Y0 + ROW_DY * (row - 1)), '56:click:877,676']
    if speed > 1:
        x, y = SPEED_BAR[speed]
        acts.append('75:click:%d,%d' % (x, y))
    return ';'.join(acts)


def shot_list(seconds, speed, every):
    end = int(REPLAY_SECONDS / speed) + 60       # load + replay at the chosen speed
    ts = list(range(90, seconds - 2, every))
    # the end screen stays up, so a few late shots are enough; dense ones around the expected end
    ts += list(range(max(90, end - 40), seconds - 2, 10))
    return sorted(set(t for t in ts if 60 < t < seconds - 1))


def match(img_path, box, tpl_path, limit):
    tpl = Image.open(tpl_path).convert('L')
    patch = Image.open(img_path).convert('L').crop(box)
    return ImageStat.Stat(ImageChops.difference(patch, tpl)).mean[0] < limit


def analyse(shots_dir):
    desync = stats = None
    files = sorted(glob.glob(os.path.join(shots_dir, '[0-9]*s.png')))
    for f in files:
        t = int(os.path.basename(f).split('s')[0])
        if desync is None and match(f, DESYNC_BOX, os.path.join(DATA_DIR, 'tpl_desync.png'), 20):
            desync = t
        if stats is None and match(f, STATS_HEAD, os.path.join(DATA_DIR, 'tpl_stats.png'), 20):
            stats = t
    return desync, stats, len(files)


def run_one(fps, row, speed, dll, tag, seconds, every, extra=()):
    ini = os.path.join(BENCH_DATA, 'SAGEUnlocked.ini')
    bdll = os.path.join(BENCH_DATA, 'CnCFpsUnlocker.dll')
    orig_ini = open(ini, 'rb').read()
    orig_dll = open(bdll, 'rb').read()
    out = os.path.join(OUT, tag)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    wait_bench()
    try:
        if dll:
            shutil.copyfile(dll, bdll)
        set_ini_fps(ini, fps, extra)
        shots = ','.join(str(t) for t in shot_list(seconds, speed, every))
        cmd = ['pwsh', '-NoProfile', '-File', RUN_BENCH, '-Mod', MOD, '-Actions', actions(row, speed, seconds),
               '-Seconds', str(seconds), '-Shots', shots]
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, errors='replace')
        res = re.findall(r'^(?:RESULT|ABORT|CRASH).*$', r.stdout, re.M)
        plugin_log = os.path.join(BENCH_DATA, 'SAGEUnlocked.log')
        head = open(plugin_log, encoding='utf-8', errors='replace').read().split('\n')[0] if os.path.exists(plugin_log) else ''
        notes = [l for l in (open(plugin_log, encoding='utf-8', errors='replace').read().split('\n') if os.path.exists(plugin_log) else [])
                 if l.startswith(('OFF ', 'WARNING'))]
    finally:
        for _ in range(90):
            if not _ra3_running():
                break
            time.sleep(1)
        open(ini, 'wb').write(orig_ini)
        open(bdll, 'wb').write(orig_dll)
    for f in glob.glob(os.path.join(BENCH, 'shots', '*.png')):
        shutil.copy2(f, out)
    desync, stats, n = analyse(out)
    # keep the decisive frames and the first and last, drop the rest (2 MB each)
    keep = {desync, stats}
    files = sorted(glob.glob(os.path.join(out, '[0-9]*s.png')))
    for f in files:
        if int(os.path.basename(f).split('s')[0]) not in keep and f not in (files[0], files[-1]):
            os.remove(f)
    return dict(fps=fps, desync=desync, end=stats, shots=n, seconds=round(time.time() - t0), result=' / '.join(res), head=head,
                notes=notes)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--fps', default='30,60,120', help='comma separated settings to play the replay at (default 30,60,120)')
    ap.add_argument('--speed', type=int, default=1, choices=(1, 3),
                    help='game speed bar position for the playback (default 1: real time, 17 minutes a setting; 3 = about 4.5 minutes, but the '
                         'hide=logicrate control run was NOT caught at 3x, so it is only a quick smoke test)')
    ap.add_argument('--dll', help='CnCFpsUnlocker.dll to test instead of the one on the bench (put back afterwards)')
    ap.add_argument('--row', type=int, help='row of the replay list to play (default: found by looking at the list first)')
    ap.add_argument('--ini', action='append', default=[], metavar='KEY=VALUE',
                    help='extra SAGEUnlocked.ini line for the runs, repeatable (negative control: --ini hide=logicrate --fps 120 must FAIL)')
    ap.add_argument('--seconds', type=int, help='cap the length of a run (default: long enough for the whole replay; use with a negative control)')
    ap.add_argument('--every', type=int, default=30, help='seconds between shots (default 30)')
    a = ap.parse_args()
    for p in (RUN_BENCH, REPLAY_SRC):
        if not os.path.exists(p):
            raise SystemExit('missing ' + p)
    ensure_mod()
    ensure_replay()
    row = a.row or locate_row()
    seconds = a.seconds or int(REPLAY_SECONDS / a.speed) + 150          # menus + loading + replay + the end screen
    settings = [int(v) for v in a.fps.split(',')]
    log('replay row %d, speed %dx, %d s per run, settings %s' % (row, a.speed, seconds, settings))
    results = []
    for fps in settings:
        log('--- fps=%d' % fps)
        r = run_one(fps, row, a.speed, a.dll, 'fps%d' % fps, seconds, a.every, a.ini)
        results.append(r)
        log('    %s | %s' % (r['head'][:120], r['result']))
        for n in r['notes']:
            log('    plugin: ' + n[:160])
        log('    desync box: %s, end screen: %s (%d shots, %d s)' % (
            'at %d s' % r['desync'] if r['desync'] else 'none', 'at %d s' % r['end'] if r['end'] else 'NOT SEEN', r['shots'], r['seconds']))
    log('')
    log('fps   desync box   end screen at (expected %d +-%d)' % (EXPECT_END[a.speed], END_TOLERANCE))
    early = []
    for r in results:
        e = r['end']
        too_early = bool(e) and e < EXPECT_END[a.speed] - END_TOLERANCE
        if too_early:
            early.append(r['fps'])
        log('%-5d %-11s %s' % (r['fps'], 'YES' if r['desync'] else 'no', ('%d s%s' % (e, ' TOO EARLY' if too_early else '')) if e else 'not seen'))
    if any(r['desync'] for r in results) or early:
        log('RESULT FAIL: out of sync (%s; shots in %s)' % ('"数据不同步" box' if any(r['desync'] for r in results) else 'replay ended early, the logic differs from the recording', OUT))
        return 1
    if a.seconds:
        log('RESULT (capped run, no verdict on the end of the replay)')
        return 0
    if not all(r['end'] for r in results):
        log('RESULT INCOMPLETE: a run never reached the statistics screen (shots in %s)' % OUT)
        return 2
    log('RESULT PASS: no desync at %s, every run reached the end of the replay on time' % ', '.join(map(str, settings)))
    return 0

if __name__ == '__main__':
    sys.exit(main())
