"""真实 Windows 便携运行时的 stdio 付费刷新基准。命令示例见 --help。"""
from __future__ import annotations

import argparse
import atexit
import cProfile
import hashlib
import json
import math
import os
from pathlib import Path
from queue import Queue
import runpy
import shutil
import statistics
import subprocess
import sys
import tempfile
from threading import Thread
from time import perf_counter_ns


SOURCE = Path(__file__).resolve().parents[1] / 'runtime'
MODES = ('adventure', 'expedition')
ROW = set('itemId name group category price locked lockUsed canLock eligible bought description token quality icon'.split())
SHOP = set('event developerShop credits creditFloor refreshPrice rows refreshToken commander removeOptions discardOptions removePrice canRefresh running'.split())


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def clone_runtime(source, work):
    # 生成器也改写 AP 根目录。独立复制代码、世界数据与便携解释器，禁用链接复用。
    ignore = shutil.ignore_patterns('__pycache__', '*.pyc', 'Runs', 'Saves', 'checkpoints', 'logs', 'output',
                                   'SlayTheStarCraftPlayers', 'SlayTheStarCraftPortable', 'slay_the_starcraft_state_*.json',
                                   '*.apsave', '_persistent_storage.yaml', 'slay_the_starcraft_run.json', 'host.yaml')
    for folder in ('Runtime/Python', 'Runtime/Archipelago', 'BattleUI'):
        shutil.copytree(source / folder, work / folder, ignore=ignore)
    for script in source.glob('*.py'):
        shutil.copyfile(script, work / script.name)
    return work / 'Runtime' / 'Python' / 'python.exe'


def environment(case):
    home = case / 'home'
    tmp = case / 'temp'
    for folder in (home, tmp, home / 'Roaming', home / 'Local', case / 'game', case / 'Config'):
        folder.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('SLAY_', 'KIVY_', 'SC2', 'PYTHON'))}
    return dict(env, SLAY_PORTABLE_ROOT=str(case), SLAY_LAUNCHER_MODE='1', SLAY_MANAGED_SC2_DATA='1',
                KIVY_HOME=str(case / 'kivy'), KIVY_NO_ARGS='1', SC2PATH=str(case / 'game'),
                SKIP_REQUIREMENTS_UPDATE='1', PYTHONIOENCODING='utf-8', PYTHONHASHSEED='0',
                PYTHONUNBUFFERED='1', PYTHONNOUSERSITE='1', HOME=str(home), USERPROFILE=str(home),
                APPDATA=str(home / 'Roaming'), LOCALAPPDATA=str(home / 'Local'), TEMP=str(tmp), TMP=str(tmp))


def install_profiles(directory):
    """在独立 worker 收集真实有效刷新及其紧随的 snapshot，启动和读管道在外。"""
    from shop import Shop
    refresh, snapshot = Shop.refresh, Shop.snapshot
    paid, reply = cProfile.Profile(), cProfile.Profile()
    def profile_refresh(self, token):
        if not token or token != getattr(self, 'refresh_token', None):
            return refresh(self, token)
        result = paid.runcall(refresh, self, token)
        self._bench_paid = result[0]
        return result
    def profile_snapshot(self):
        if getattr(self, '_bench_paid', False):
            self._bench_paid = False
            return reply.runcall(snapshot, self)
        return snapshot(self)
    Shop.refresh, Shop.snapshot = profile_refresh, profile_snapshot
    atexit.register(paid.dump_stats, str(directory / 'refresh.prof'))
    atexit.register(reply.dump_stats, str(directory / 'snapshot.prof'))


def worker():
    root, script, *args = sys.argv[2:]
    sys.path.insert(0, root)
    if os.environ.get('BENCH_SHOP_PROFILE') and script == 'session.py':
        install_profiles(Path(os.environ['BENCH_SHOP_PROFILE']))
    sys.argv = [str(Path(root) / script), *args]
    runpy.run_path(sys.argv[0], run_name='__main__')


class Session:
    def __init__(self, command, ap, env, log):
        self.proc = subprocess.Popen(command, cwd=ap, env=env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=log, text=True, encoding='utf-8')
        self.lines = Queue()
        def pump():
            try:
                for line in self.proc.stdout:
                    self.lines.put(line)
            finally:
                self.lines.put(None)
        self.reader = Thread(target=pump, daemon=True)
        self.reader.start()

    def send(self, action, **fields):
        self.proc.stdin.write(json.dumps(dict(action=action, **fields)) + '\n')
        self.proc.stdin.flush()

    def receive(self, event, *, reject=False):
        notices = []
        while True:
            line = self.lines.get(timeout=120)
            check(line is not None, f'worker stdout closed before {event} (exit={self.proc.poll()})')
            frame = json.loads(line)
            if frame['event'] == 'notice':
                check(reject, frame.get('message'))
                notices.append(frame['message'])
            elif frame['event'] == event:
                check(bool(notices) == reject, f'{event}: unexpected notice sequence {notices}')
                return frame, notices
            else:
                check(frame['event'] == 'console', f'unexpected frame waiting for {event}: {frame}')

    def finish(self):
        try:
            if self.proc.poll() is None:
                self.send('close')
            self.proc.stdin.close()
            check(self.proc.wait(timeout=30) == 0, f'worker exit={self.proc.returncode}')
        finally:
            if self.proc.poll() is None:
                subprocess.run(['taskkill', '/PID', str(self.proc.pid), '/T', '/F'], capture_output=True)
                self.proc.wait(timeout=20)
            self.reader.join(timeout=5)
            self.proc.stdout.close()


def normalized(frame, root):
    """报价凭据随机且本轮已验唯一，所以只比较存在性。图标保留相对目录。"""
    def norm(value, key=''):
        if key in ('refreshToken', 'token'):
            return '<issued>'
        if isinstance(value, dict):
            return {k: norm(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [norm(v) for v in value]
        if key == 'icon' and isinstance(value, str) and Path(value).is_absolute():
            return Path(value).relative_to(root).as_posix()
        return value
    return norm(frame)


def validate(frame, issued, commander):
    check(SHOP <= frame.keys() and frame['commander'] == commander and frame['running'] is False,
          'incomplete shop or inactive commander')
    check(type(frame['credits']) is int and type(frame['refreshPrice']) is int, 'invalid wallet/fee')
    rows = frame['rows']
    check(rows and all(ROW <= row.keys() and row['itemId'] and type(row['price']) is int for row in rows), 'incomplete stock')
    check(len({row['itemId'] for row in rows}) == len(rows), 'duplicate itemId')
    quotes = [frame['refreshToken'], *(row['token'] for row in [*rows, *frame['removeOptions'], *frame['discardOptions']])]
    check(all(isinstance(t, str) and t and t not in issued for t in quotes) and len(set(quotes)) == len(quotes), 'missing/reused quote')
    issued.update(quotes)


def execute(root, python, mode, seed, turns, out, profile, stress, conch, commander):
    name = f'{mode}-{seed}'
    case = root / name
    env = environment(case)
    ap = root / 'Runtime' / 'Archipelago'
    command = [str(python), str(Path(__file__).resolve()), '--worker', str(root)]
    race = {'kerrigan': 'zerg', 'artanis': 'protoss'}.get(commander, 'terran')
    request = dict(version=1, mode=mode, preset=2, races=[race], commander=commander,
                   player='Bench', name='Paid shop', seed=str(seed), custom=dict(difficulty='hard', starting_credits=100000))
    folder = out / name
    folder.mkdir()
    records = []
    issued = set()
    with (folder / 'worker.log').open('wb') as log, (folder / 'frames.jsonl').open('w', encoding='utf-8') as trace:
        def record(label, frame, ms=None, notices=None):
            validate(frame, issued, commander)
            data = normalized(frame, root)
            records.append([label, digest(data), digest(notices or [])])
            trace.write(json.dumps(dict(action=label, ms=ms, notices=notices or [], frame=frame), ensure_ascii=False) + '\n')
            trace.flush()
            return data
        generated = subprocess.run([*command, 'generate.py'], cwd=ap, env=env, input=json.dumps(request),
                                   stdout=subprocess.PIPE, stderr=log, text=True, encoding='utf-8', timeout=300, check=True)
        run = (case / 'Saves' / generated.stdout.strip().splitlines()[-1]).resolve(strict=True)
        check(run.parent == case / 'Saves', 'run is outside scratch Saves')
        manifest = json.loads((run / 'manifest.json').read_bytes())
        check(manifest['run_seed'] == seed and manifest['game_mode'] == mode, 'wrong fixture')
        def start(profiled):
            child_env = env.copy()
            child_env.pop('BENCH_SHOP_PROFILE', None)
            if profiled:
                child_env['BENCH_SHOP_PROFILE'] = str(folder)
            return Session([*command, 'session.py', str(run)], ap, child_env, log)
        def lock_offer(frame, label):
            target = next(row for row in frame['rows'] if row['canLock'])
            session.send('lock_tech', token=target['token'])
            locked, _ = session.receive('shop')
            record(label, locked)
            check(locked['credits'] == frame['credits'] and any(row['itemId'] == target['itemId'] and row['locked']
                                                               for row in locked['rows']), 'lock failed')
            return locked, target['itemId']
        session = start(profile)
        times = []
        try:
            route, _ = session.receive('route')
            check(route['mode'] == mode, 'wrong route')
            opening_credits = route['credits']
            opening_spent = json.loads((run / 'slay_state.json').read_bytes()).get('spent', 0)
            if conch:
                gift = 'initial_roaring_conch'
                gift_id = next(row['id'] for row in route['missions'] if row['kind'] == 'gift')
                session.send('select', mission=gift_id)
                choices, _ = session.receive('choices')
                check(any(row['id'] == gift for row in choices['options']), f'seed {seed} did not offer the conch')
                session.send('choose', mission=gift_id, option=gift)
                session.receive('route')
                rooms = json.loads((run / 'slay_state.json').read_bytes())['rooms']
                check(gift in rooms['expedition']['gear']['relics'], 'conch was not granted')
            if stress:
                session.send('facility')
                facility, _ = session.receive('facility')
                check(facility['commander'] == commander and facility['level'] >= 1, 'hero track unavailable')
                offer = next(row for row in facility['offers'] if row['eligible'] and row['price'] > 0)
                session.send('facility_buy', token=offer['token'])
                advanced, _ = session.receive('facility')
                check(facility['credits'] - advanced['credits'] == offer['price'], 'facility development failed')
                records.append(['develop', digest(normalized(advanced, root)), digest([])])
            # 整批测试在同一楼层，不启动 SC2。
            session.send('shop')
            current, _ = session.receive('shop')
            record('open', current)
            if stress:
                current, retained = lock_offer(current, 'lock-before-paid')
            for turn in range(1, turns + 1):
                previous = current
                token, cost = previous['refreshToken'], previous['refreshPrice']
                check(previous['canRefresh'] is True and cost > 0, 'refresh is free/disabled')
                started = perf_counter_ns()
                session.send('reroll_shop', token=token)
                current, _ = session.receive('shop')
                ms = (perf_counter_ns() - started) / 1e6
                check(previous['credits'] - current['credits'] == cost, f'wrong debit on refresh {turn}')
                record(f'paid-{turn}', current, ms)
                times.append(ms)
                if stress and turn == 1:
                    check(any(row['itemId'] == retained and row['lockUsed'] and not row['locked']
                              for row in current['rows']), 'locked technology was not retained')
            state = json.loads((run / 'slay_state.json').read_bytes())
            check(state['shop_reroll_nonce'] == turns and state['spent'] - opening_spent == opening_credits - current['credits'], 'paid state did not persist')
            final = normalized(current, root)
            session.send('reroll_shop', token=token)
            current, notices = session.receive('shop', reject=True)
            check(record('stale-refresh', current, notices=notices) == final, 'stale refresh mutated stock/wallet')
            current, _ = lock_offer(current, 'lock')
            locked = normalized(current, root)
        finally:
            session.finish()
        session = start(False)
        try:
            session.receive('route')
            session.send('shop')
            current, _ = session.receive('shop')
            check(record('reopen', current) == locked, 'shop changed across session restart')
            product = next(row for row in current['rows'] if row['category'] == 'technology' and row['eligible'] and row['price'] > 0)
            session.send('buy', token=product['token'])
            purchased, _ = session.receive('shop')
            bought = record('buy', purchased)
            check(current['credits'] - purchased['credits'] == product['price'], 'wrong purchase debit')
            session.send('buy', token=product['token'])
            current, notices = session.receive('shop', reject=True)
            check(record('stale-buy', current, notices=notices) == bought, 'replayed purchase changed stock/wallet')
        finally:
            session.finish()
    return records, times


def latency_summary(times):
    ordered = sorted(times)
    return (f'n={len(times)} min={ordered[0]:.1f} median={statistics.median(ordered):.1f} '
            f'p95={ordered[math.ceil(len(times) * .95) - 1]:.1f} max={ordered[-1]:.1f} ms '
            f'>=500ms={sum(t >= 500 for t in times)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog='从 star-spire 执行 python scripts/bench-paid-shop.py --output <新目录>。第二次用 --compare <旧目录>/fingerprints.json。可加 --profile，单独运行以采样 refresh 与 snapshot。')
    parser.add_argument('--runtime', type=Path, default=SOURCE, help='独立复制这份便携 runtime，默认取当前工作树')
    parser.add_argument('--mode', nargs='+', choices=MODES)
    parser.add_argument('--seeds', nargs='+', type=int)
    parser.add_argument('--turns', type=int, default=12)
    parser.add_argument('--output', type=Path, help='必须是新目录。默认在系统临时目录创建并打印路径')
    parser.add_argument('--compare', type=Path, help='同一套种子、模式和轮数的 fingerprints.json')
    parser.add_argument('--conch', action='store_true', help='在冒险模式的起始馈赠实领轰鸣海螺，默认种子 9（雷诺）')
    fixture = parser.add_mutually_exclusive_group()
    fixture.add_argument('--commander', choices=('raynor', 'kerrigan', 'artanis', 'mengsk'), help='普通工况的指挥官，默认雷诺')
    fixture.add_argument('--stress', action='store_true', help='凯瑞甘英雄轨道：先在设施实付购入，再锁定商品并验证下次付费刷新保留')
    parser.add_argument('--profile', action='store_true', help='在独立测试中分开记录真实 refresh、snapshot 的 cProfile')
    args = parser.parse_args()
    commander = args.commander or ('kerrigan' if args.stress else 'raynor')
    args.mode = args.mode or (('expedition',) if args.conch else MODES)
    args.seeds = args.seeds or ([9] if args.conch else [41731, 62039])
    if args.conch and 'adventure' in args.mode:
        parser.error('轰鸣海螺的起始馈赠仅在冒险模式（expedition）可领取')
    check(os.name == 'nt', 'requires the Windows portable runtime')
    check(0 < args.turns <= 100 and min(args.seeds) >= 0, 'invalid turns/seeds')
    check(len(set(args.seeds)) == len(args.seeds) and len(set(args.mode)) == len(args.mode), 'duplicate case')
    if args.output:
        out = args.output.resolve()
        check(all(not out.is_relative_to(r.resolve()) for r in (SOURCE, args.runtime)), 'choose an output outside the runtime')
        out.mkdir(parents=True, exist_ok=False)
    else:
        out = Path(tempfile.mkdtemp(prefix='spire-paid-results-'))
    print(f'output: {out}', flush=True)
    prints = dict(format=1, turns=args.turns, cases={})
    if args.conch:
        prints['gift'] = 'initial_roaring_conch'
    if args.stress:
        prints['scenario'] = 'kerrigan-facility-lock'
    timings = {}
    with tempfile.TemporaryDirectory(prefix='spire-paid-session-') as tmp:
        root = Path(tmp)
        python = clone_runtime(args.runtime.resolve(strict=True), root)
        ap = root / 'Runtime' / 'Archipelago'
        measured = [root / 'session.py', root / 'shop.py']
        measured.extend(ap / name for name in (
            'worlds/sc2/slay_the_starcraft.py', 'slay_the_starcraft.py', 'slay_shop_stock.py',
            'slay_performance.py', 'slay_gear_rules.py', 'slay_hero_level_caps.py', 'slay_relic_expansion.py'))
        hashes = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in measured}
        (out / 'source-sha256.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
        for mode in args.mode:
            for seed in args.seeds:
                key = f'{mode}-{seed}'
                print(f'running {key}', flush=True)
                prints['cases'][key], times = execute(root, python, mode, seed, args.turns, out, args.profile, args.stress, args.conch, commander)
                timings[key] = times
                print(key, latency_summary(times), flush=True)
            totals = [t for seed in args.seeds for t in timings[f'{mode}-{seed}']]
            print(mode, latency_summary(totals), flush=True)
    for filename, obj in [('fingerprints.json', prints), ('timings.json', timings)]:
        (out / filename).write_text(json.dumps(obj, indent=2) + '\n', encoding='utf-8')
    if args.compare:
        expected = json.loads(args.compare.read_bytes())
        if prints != expected:
            for key, rows in prints['cases'].items():
                before = expected['cases'].get(key, [])
                for i, row in enumerate(rows):
                    if i >= len(before) or row != before[i]:
                        print(f'{key}/{row[0]}: expected={before[i] if i < len(before) else None} actual={row}', file=sys.stderr)
            raise SystemExit('fingerprints differ')
        print('all fingerprints match', flush=True)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        worker()
    else:
        main()
