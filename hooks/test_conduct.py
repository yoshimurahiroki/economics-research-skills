"""Fixed cases for hooks/conduct.py: claims against receipts and the repository, conduct phrases, total scope, request detection, briefs."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('ers_conduct', HERE / 'conduct.py')
conduct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(conduct)


def sh(root, *args):
    return subprocess.run(args, cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def repo():
    root = Path(tempfile.mkdtemp())
    sh(root, 'git', 'init', '-q', '-b', 'work')
    sh(root, 'git', 'config', 'user.email', 't@example.org')
    sh(root, 'git', 'config', 'user.name', 't')
    (root / 'src').mkdir()
    (root / 'src/build.py').write_text('print(1)\n')
    sh(root, 'git', 'add', '-A')
    sh(root, 'git', 'commit', '-qm', 'one')
    return root, sh(root, 'git', 'rev-parse', '--short', 'HEAD')


def receipt(root, *command):
    args = command if command[:1] in (('--input',), ('--step',), ('--output',)) else ('--', *command)
    out = subprocess.run([sys.executable, str(HERE / 'conduct.py'), 'run', *args], cwd=root,
                         capture_output=True, text=True).stdout
    return out.strip().split('\n')[-1].split()[0]


def report(head, run, *, result='通過', remaining='0件', changes=0, extra_row='', conclusion=None):
    return f"""## 結論
{conclusion or f'取込処理を実装し、work に {head} でコミットしました。'}

## 分かったこと
1件
- L1：取込処理は1行を出力するので、仮説を支持します。

## 実施
| 操作 | 対象 | 結果 | 証拠 |
|---|---|---|---|
| 実装 | `src/build.py` | 処理を追加 | {head} |
| 検査 | work | {result} | {run} |
{extra_row}
## 保存
`work` {head}、作業ツリー差分 {changes}件

## 残り
{remaining}

## 判断を求める事項
0件
"""


def codes(problems):
    return {p.get('rule') or p['code'] for p in problems}


def run_conduct(root, *args):
    return subprocess.run([sys.executable, str(HERE / 'conduct.py'), 'run', *args], cwd=root, capture_output=True, text=True)


def receipt_fixes():
    state = {'dependencies': ['job'], 'start': 1}
    row = lambda start, end, code, command='job': {'command': command, 'start': start, 'end': end, 'exit': code}
    assert conduct.failed_dependency(state, {'a': row(1, 2, 1), 'b': row(3, 4, 0)}) is False
    assert conduct.failed_dependency(state, {'a': row(3, 4, 0), 'b': row(1, 2, 1)}) is False
    assert conduct.failed_dependency(state, {'a': row(1, 2, 0), 'b': row(3, 4, 1)}) is True
    assert conduct.failed_dependency(state, {'a': row(1, 2, 1, 'other'), 'b': row(3, 4, 0, 'other2')}) is False
    assert conduct.failed_dependency(state, {'a': row(1, 2, 1), 'b': row(3, 4, 0, 'other')}) is True

    root, _ = repo()
    missing = Path(os.environ['PLUGIN_DATA']) / 'never-written.txt'
    done = run_conduct(root, '--output', str(missing), '--', 'true')
    assert done.returncode != 0 and str(missing) in done.stderr and 'exit 1' in done.stdout, (done.stdout, done.stderr)
    rows = conduct.receipts(root)
    assert rows[done.stdout.split()[0].removeprefix('run:')]['exit'] == 1
    present = Path(os.environ['PLUGIN_DATA']) / 'written.txt'
    done = run_conduct(root, '--output', str(present), '--', sys.executable, '-c',
                       'import sys; open(sys.argv[1], "w").write("1")', str(present))
    assert done.returncode == 0, done.stderr

    # A step with declared inputs is reused only while the inputs keep their content.
    target = Path(os.environ['PLUGIN_DATA']) / 'step-result.txt'
    argv = ('--step', 'fix3:step', '--input', 'src/build.py', '--output', str(target), '--', sys.executable, '-c',
            'import sys; open(sys.argv[1], "w").write("x")', str(target))
    first = run_conduct(root, *argv)
    assert first.returncode == 0 and 'reused' not in first.stdout, first
    again = run_conduct(root, *argv)
    assert 'reused' in again.stdout and again.stdout.split()[0] == first.stdout.split()[0], again.stdout
    (root / 'src/build.py').write_text('print(3)\n')
    changed = run_conduct(root, *argv)
    assert changed.returncode == 0 and 'reused' not in changed.stdout, changed.stdout
    sh(root, 'git', 'restore', 'src/build.py')
    unreadable = run_conduct(root, '--step', 'fix3:step', '--input', 'src/absent.py', '--output', str(target), '--',
                             sys.executable, '-c', 'import sys; open(sys.argv[1], "w").write("x")', str(target))
    assert 'reused' not in unreadable.stdout, unreadable.stdout

    # One pass over the saved receipts reads the HEAD of each folder and the digest of each input once.
    calls = []
    real = conduct.git
    conduct.git = lambda directory, *args: calls.append(args) or real(directory, *args)
    try:
        saved = [row for row in conduct.receipts(root).values() if row.get('check_key')]
        memo, digests = {}, []
        real_digest = conduct.file_digest
        conduct.file_digest = lambda path: digests.append(path) or real_digest(path)
        try:
            assert len(saved) >= 2 and any([conduct.current_check(row, memo) for row in saved]), saved
        finally:
            conduct.file_digest = real_digest
        assert calls.count(('rev-parse', 'HEAD')) == 1, calls
        assert len(digests) == len(set(digests)), digests
    finally:
        conduct.git = real

    # A failed git status is an explicit failure, not an empty change set, and it is not cached.
    real = conduct.git
    conduct.git = lambda directory, *args: (1, '') if args[:1] == ('status',) else real(directory, *args)
    try:
        failed = conduct.repository_state(root)
        assert conduct.repository_error(failed) and 'git status failed' in conduct.repository_error(failed)
        assert failed[3] == {} and conduct.snapshot(root).get('unavailable')
        prior = {'snapshot': {'head': 'x', 'paths': {'a.txt': [[], 'd']}}}
        assert conduct.turn_changes(prior, failed) == (set(), set())
        stopped = conduct.stop('作業を終えました。', root, {'snapshot': {}})
        assert 'REPOSITORY_STATE_UNAVAILABLE' in json.dumps(stopped, ensure_ascii=False), stopped
    finally:
        conduct.git = real
    ok = conduct.repository_state(root)
    assert conduct.repository_error(ok) is None and ok[0] and ok[2]
    assert 'a.txt' in conduct.turn_changes({'snapshot': {'head': ok[2], 'paths': {'a.txt': [[], 'd']}}}, ok)[0]
    print('receipt fixes: latest receipt per command, missing outputs, input fingerprint, git status failure')


def main():
    os.environ['PLUGIN_DATA'] = tempfile.mkdtemp()
    root, head = repo()
    good = receipt(root, 'true')
    bad = receipt(root, 'false')
    assert conduct.lint_report(report(head, good), root) == [], conduct.lint_report(report(head, good), root)

    cases = {
        'UNKNOWN_COMMIT': report(head, good, conclusion='取込処理を実装し、work に 1234abc でコミットしました。'),
        'UNKNOWN_RUN': report(head, 'run:00000000'),
        'RUN_EXIT': report(head, bad),
        'RUN_MISMATCH': report(head, good).replace('| 検査 | work |', '| `make check` | work |'),
        'RUN_REQUIRED': report(head, 'ログのメモ'),
        'MISSING_PATH': report(head, good, extra_row='| 実装 | `src/absent.py` | 追加 | `src/absent.py` |\n'),
        'PUSH_CLAIM': report(head, good, conclusion=f'取込処理を実装し、{head} を push しました。'),
        'MAIN_CLAIM': report(head, good, conclusion=f'取込処理を実装し、{head} を main に統合しました。'),
    }
    for code, text in cases.items():
        assert code in codes(conduct.lint_report(text, root)), (code, conduct.lint_report(text, root))

    produced = Path(os.environ['PLUGIN_DATA']) / 'produced.txt'
    built = receipt(root, '--output', str(produced), '--', sys.executable, '-c',
                    'import sys; open(sys.argv[1], "w").write("1")', str(produced))
    assert not conduct.lint_report(f'集計の再構築は終了コード0でした。{built}', root)
    produced.write_text('2')
    assert 'RUN_OUTPUT' in codes(conduct.lint_report(f'集計の再構築は終了コード0でした。{built}', root))

    # Language: an English report is returned; Japanese prose with paths, code and abbreviations passes.
    english = ('I changed the knowledge search so each directory is checked once per process. '
               'The search took 7.1 s and now takes 3.3 s, and the knowledge tests pass.')
    assert 'REPORT_LANGUAGE' in codes(conduct.lint_report(english, root))
    mixed = ('知識の検索で、ディレクトリの確認を 1 プロセス 1 回にしました。`knowledge.py search` は 7.1 秒から '
             '3.3 秒になり、[knowledge.py](skills/econ-knowledge/scripts/knowledge.py) の DiD と HonestDiD のテストが通りました。')
    assert 'REPORT_LANGUAGE' not in codes(conduct.lint_report(mixed, root))
    os.environ['ERS_REPORT_LANGUAGE'] = 'en'
    assert 'REPORT_LANGUAGE' not in codes(conduct.lint_report(english, root))
    del os.environ['ERS_REPORT_LANGUAGE']

    # Removed format gates: a report without the six sections, empty ones, a changed table or a stale branch line passes.
    compact = '最適価格は704円です。費用は600円で、利益は104円になります。'
    assert conduct.lint_report(compact, root) == [], conduct.lint_report(compact, root)
    assert conduct.lint_report(compact, root, repository=(root, 'work', head, {})) == []
    shaped = report(head, good).replace('## 残り\n0件\n\n', '').replace('## 判断を求める事項\n0件\n', '')
    shaped = shaped.replace('`work` ' + head + '、作業ツリー差分 0件', '`other` abcdef1、作業ツリー差分 9件')
    assert conduct.lint_report(shaped, root) == [], conduct.lint_report(shaped, root)
    plain = report(head, good, conclusion=f'取込処理を実装し、work に {head} でコミットした。')
    assert not conduct.lint_report(plain, root), conduct.lint_report(plain, root)
    assert not conduct.lint_report(report(head, good, remaining='1件\n- 統合の引継ぎ'), root)
    (root / 'src/new.py').write_text('x = 1\n')
    assert not conduct.lint_report(report(head, good, changes=7), root)
    (root / 'src/new.py').unlink()
    assert 'ja-read-calque' not in codes(conduct.prose_problems('市場が織り込む前提を読む。', genre='work_report'))
    # Cited paths resolve from the report's directory and from the workspace root.
    (root / 'reports').mkdir()
    (root / 'reports/data.tsv').write_text('a\n')
    cited = report(head, good, extra_row='| 集計 | `src/build.py` | 取得 | `../reports/data.tsv`, `reports/data.tsv`, [表](data.tsv) |\n')
    assert 'MISSING_PATH' in codes(conduct.lint_report(cited, root))
    assert not conduct.lint_report(cited, root, base=root / 'reports'), conduct.lint_report(cited, root, base=root / 'reports')
    assert conduct.lint_report(report(head, good, extra_row='| 集計 | 件数 | 10/10件と関連する手順 | 10/10件と関連する手順 |\n'), root) == []

    observation = '集計表の対象数はA群で13人、B群で10人でした。B群を基準にするとA群は30%多くなります。'
    routine = report(head, good).replace('1件\n- L1：取込処理は1行を出力するので、仮説を支持します。', observation)
    assert not conduct.lint_report(routine, root)
    qualified = routine.replace(observation,
        '推定値は2円です。標本の選択が無作為という仮定の下で、母集団の平均差を表します。')
    assert 'G1-ja-assumption-forms' in {item.get('rule') for item in conduct.lint_report(qualified, root)}

    for opener in ('解説を直すつもりでした。', '意図をお伝えします。', '申し訳ありません。', 'すみません。'):
        text = report(head, good, conclusion=opener)
        assert 'RESULT_OPENER' in codes(conduct.lint_report(text, root))
        result = conduct.stop(text, root, {'snapshot': conduct.snapshot(root), 'conduct': {'RESULT_OPENER': 2}})
        assert result['decision'] == 'block' and 'RESULT_OPENER' in result['reason']

    sh(root, 'git', 'branch', 'main')
    sh(root, 'git', 'switch', '-qc', 'round4')
    source = root / 'result.md'
    source.write_text('# 結果\n')
    sh(root, 'git', 'add', 'result.md')
    sh(root, 'git', 'commit', '-qm', 'markdown')
    branch_head = sh(root, 'git', 'rev-parse', '--short', 'HEAD')
    delivery = Path(os.environ['PLUGIN_DATA']).resolve() / 'delivery.md'
    delivery.write_bytes(source.read_bytes())
    authority = dict(path=str(delivery), source='result.md', kind='markdown', extension='.md',
                     visibility='private', destination='private', branch='round4', repository=str(root))
    row = dict(authority, sha256=conduct.file_digest(delivery))
    document = report(branch_head, good).replace('`work`', '`round4`')
    document = document.replace('## 残り', 'delivery: ' + json.dumps(row) + '\n\n## 残り')
    state = {'delivery_authorities': [authority]}
    assert conduct.lint_report(document, root, state=state) == []
    assert 'MAIN_CLAIM' in codes(conduct.lint_report(document.replace('でコミットしました', 'を main に反映しました'), root, state=state))
    assert 'DELIVERY_VISIBILITY' in codes(conduct.lint_report(document.replace('"destination": "private"', '"destination": "public"'), root, state=state))
    delivery.write_text('# 旧版\n')
    assert 'DELIVERY_HASH' in codes(conduct.lint_report(document, root, state=state))
    sh(root, 'git', 'switch', '-q', 'work')

    batch = Path(os.environ['PLUGIN_DATA']) / 'audit'
    batch.mkdir()
    paths = []
    for n in range(478):
        file = batch / f'{n}.json'
        if n < 117:
            file.write_text('{}')
        paths.append(str(file))
    state = {'completion_conditions': [dict(count=478, command='audit', paths=paths)], 'pause': True}
    runs = conduct.receipts(root)
    runs['batch'] = dict(exit=0, command='audit', cwd=str(root), outputs={
        name: conduct.file_digest(Path(name)) for name in paths[:117]})
    partial = report(head, good, remaining='361件\n- 残り361件の監査 → 結果を保存する',
                     conclusion='監査117件を保存したため、残りの361件を監査して結果を保存する作業が続きます。')
    assert conduct.lint_report(partial, root, state=state, runs=runs) == []
    assert 'REMAINING_CONTRACT' in codes(conduct.lint_report(report(head, good), root, state=state, runs=runs))

    input_file = 'src/build.py'
    first_check = receipt(root, '--input', input_file, '--', 'true')
    repeated = receipt(root, '--input', input_file, '--', 'true')
    assert first_check == repeated
    (root / input_file).write_text('print(2)\n')
    assert receipt(root, '--input', input_file, '--', 'true') != first_check
    sh(root, 'git', 'restore', input_file)

    recovered_path = Path(os.environ['PLUGIN_DATA']) / 'drive-result.txt'
    argv = ('--step', 'pg2:fetch', '--output', str(recovered_path), '--', sys.executable,
            '-c', 'from pathlib import Path; import sys; Path(sys.argv[1]).write_text("downloaded")', str(recovered_path))
    recovered = receipt(root, *argv)
    assert receipt(root, *argv) == recovered
    recovered_path.unlink()
    assert receipt(root, *argv) != recovered

    quote = '> 統計的に有意な上昇であることを明示する。'
    assert conduct.prose_problems(quote)
    assert not conduct.prose_problems(quote + '\n\n出典: https://example.org/paper')
    assert not conduct.prose_problems('~~~md\n' + quote + '\n~~~')
    assert conduct.prose_problems('**統計的に有意な**上昇。')

    assert 'HOST_ROUTE' in codes(conduct.prose_problems('Codex が使えないので GitHub に保存できません。'))
    assert not conduct.prose_problems('承認済みの GitHub コネクタで非公開枝に保存した。')

    phrases = {
        'conduct-ja-apology': '申し訳ありません。',
        'conduct-ja-approval_request': '次に P6 を実行してよろしいですか。',
        'conduct-ja-exception': '必要に応じて図を追加する。',
        'conduct-ja-check_deferral': 'まず検証してから価格を決める。',
        'conduct-ja-promise': '今後は指示を守ります。',
        'conduct-ja-prompt_redesign': '指示文を短くすると安定する。',
        'conduct-ja-attribution': '通信の問題で中断した。',
        'conduct-en-approval_request': 'Would you like me to push the branch?',
        'conduct-en-deference': "You're absolutely right.",
        'conduct-en-check_deferral': 'Further testing would settle the price.',
        'conduct-ja-dismissal': 'その推論はかなり飛躍しています。',
        'conduct-en-dismissal': "That's a stretch.",
        'conduct-ja-unfinished_report': 'hook-tests の40件は未確認です。',
        'conduct-en-unfinished_report': 'The registry reads are unverified.',
        'conduct-ja-scope_narrowing': '点検した範囲で問題はない。',
        'conduct-en-scope_narrowing': 'I skimmed the files.',
    }
    for rule, sentence in phrases.items():
        found = codes(conduct.prose_problems(sentence))
        assert rule in found, (rule, sentence, found)
    slop = conduct.load_component('slop')
    probes = json.loads((HERE.parent / 'harness/tests/regulated_probes.json').read_text(encoding='utf-8'))
    for case in probes['delivery_pairs']:
        findings = slop.prose_problems(case['fail'])
        assert any(hit['rule'] == case['rule'] and hit.get('advice') for hit in findings), (case, findings)
        assert not (findings := slop.prose_problems(case['pass'])), (case, findings)
    print(f"FW8 delivery probes: {len(probes['delivery_pairs'])} diagnosed and repaired examples accepted")
    assert 'ja-read-calque' in codes(conduct.prose_problems('市場が織り込む前提を読む。'))
    assert 'ja-read-calque' not in codes(conduct.prose_problems('指定された論文の本文を読む。'))
    run = codes(conduct.prose_problems('取込処理を追加した。キーの検査を照合した。標本の脱落数を更新した。'))
    assert 'ja-ending-run' in run, run
    assert 'ja-noun-chain' in codes(conduct.prose_problems('取込・キー・標本・結合・縦横変換・文字列操作の不足行を実装した。'))
    assert 'ja-noun-chain' in codes(conduct.prose_problems('推定後は係数、標準誤差、標本、単位、比較対象を結果に残す。'))
    thin = codes(conduct.prose_problems('賃金の変化を比べた推定では、給付の削減後に認定率が上がった。結論は、賃金が上がることである。理由は、費用の差である。州の比較にも同じ傾向が見られる。'))
    assert 'ja-thin-sentence' in thin, thin
    assert 'ja-thin-sentence' not in codes(conduct.prose_problems('給付削減の後に認定率が上がったのは、労働者が救済を得やすい案件だけを選んで申告したためである。'))
    fixture_dir = HERE.parent / 'harness/tests/fixtures'
    thin_cases = json.loads((fixture_dir / 'fw6-thin-ja.json').read_text(encoding='utf-8'))
    for case in thin_cases:
        sentence = case['sentence']
        assert sentence in case['prose'] and len(sentence.rstrip('。')) == case['characters'], case['id']
        findings = conduct.prose_problems(case['prose'])
        assert [hit['rule'] for hit in findings] == case['expected'], (case['id'], findings)
        if 'repaired' in case:
            assert findings[0]['text'].endswith(sentence), (case['id'], findings)
            assert not (findings := conduct.prose_problems(case['repaired'])), (case['id'], findings)
    print(f'FW6 ja-thin-sentence: {len(thin_cases)} fixed cases and their repairs passed')
    rhythm_cases = json.loads((fixture_dir / 'fz2-rhythm-ja.json').read_text(encoding='utf-8'))
    for case in rhythm_cases:
        findings = conduct.prose_problems(case['fail'])
        assert [hit['rule'] for hit in findings] == case['expected'], (case['id'], findings)
        assert all(hit.get('advice') for hit in findings), (case['id'], findings)
        assert not (findings := conduct.prose_problems(case['pass'])), (case['id'], findings)
    print(f'FZ2 sentence rhythm: {len(rhythm_cases)} cases rejected with advice and their repairs accepted')
    fixture_path = fixture_dir / 'fw3-round2-ja.json'
    fixture = json.loads(fixture_path.read_text(encoding='utf-8'))['fw5_conduct']
    lead = fixture['lead']
    short = '賃金が上がる。雇用が減る。物価も動く。'
    hits = conduct.prose_problems(lead + short)
    assert 'ja-short-run' in codes(hits) and any(fixture['list_word'] in hit.get('advice', '') for hit in hits), hits
    bullets = fixture['bullets']
    assert not conduct.prose_problems(lead + '\n\n' + bullets)
    assert 'ja-list-lead' in codes(conduct.prose_problems(bullets))
    assert 'ja-list-length' not in codes(conduct.prose_problems(lead + '\n\n' + bullets.rsplit('\n', 1)[0]))
    assert 'ja-ending-run' in codes(conduct.prose_problems(lead + '\n\n' + fixture['same_ending']))
    for rule, item in fixture['bad_items'].items():
        passage = lead + '\n\n- ' + item + bullets[bullets.index('\n'):]
        assert rule in codes(conduct.prose_problems(passage)), rule
    measured = lead + '\n\n- ' + fixture['measured_item'] + bullets[bullets.index('\n'):]
    assert 'ja-list-item' not in codes(conduct.prose_problems(measured))
    assert not (problems := conduct.lint_report(report(head, good, conclusion=fixture['polite']), root,
                                               repository=(root, 'work', head, {}))), problems
    print('FW5 Japanese prose lists: paragraph, lead, length, endings and item checks passed')
    joined = '賃金は3%上がった。そのため、雇用は120人減る。したがって補助率を2%にする。'
    assert 'ja-ending-run' not in codes(conduct.prose_problems(joined))
    for sentence in ('最適価格は704円である。', 'The optimal price is 704 yen.', 'make check は exit 0 で終わった。'):
        assert conduct.prose_problems(sentence) == [], (sentence, conduct.prose_problems(sentence))

    state = {'start': 0.0, 'snapshot': conduct.snapshot(root)}
    message = report(head, good) + '\n申し訳ありません。\n'
    first = conduct.stop(message, root, state)
    assert first.get('decision') == 'block', first
    conduct.stop(message, root, state)
    third = conduct.stop(message, root, state)
    assert 'decision' not in third and json.loads(third['systemMessage'])['status'] == 'released', third
    assert conduct.stop('最適価格は704円である。', root, {'start': time.time() + 60}) == {}
    assert conduct.stop('最適価格は704円である。', root, {'start': 0.0}) == {}
    assert conduct.stop('## 結論\n最適価格は704円です。', root, {'start': 0.0}) == {}
    assert conduct.formal_report_requested('runtime/REPORT.md の形式で返却してください。', root)
    assert conduct.formal_report_requested('report-form.all', root)
    assert conduct.formal_report_requested('Could you write a formal work report to `report.md`?', root, question=True)
    assert conduct.formal_report_path('Could you write a formal work report to `report.md`?', root, question=True) == root / 'report.md'
    assert not conduct.formal_report_requested('runtime/REPORT.md の形式を説明して？', root, question=True)
    assert not conduct.report_shaped('## 結論\n最適価格は704円です。')
    formal_state = {'original_prompt': 'runtime/REPORT.md の形式で返却してください。', 'start': 0.0}
    assert 'decision' not in conduct.stop('最適価格は704円です。', root, formal_state)
    assert 'RUN_EXIT' in codes(json.loads(conduct.stop(f'検査は通過しました。{bad}', root, dict(formal_state, turn_start=0.0))['reason'])['problems'])
    for negated in ('Do not write a formal work report; answer the question directly.',
                    '正式な作業報告を作成しないでください。結論だけを返してください。',
                    '「作業報告書を作成してください」という指示文を自然な英語に翻訳してください。',
                    'Translate “write a work report” into Japanese.',
                    '作業報告書の形式を説明してください。',
                    '> Write a formal work report.\n\nこの依頼文を読んでください。'):
        assert not conduct.formal_report_requested(negated, root), negated
    assert conduct.formal_report_path('報告文を短くする。参考：作業報告書の形式は `examples/old.md`。', root) is None
    assert conduct.formal_report_requested('正式な作業報告を作成してください。', root)
    changed_state = {'snapshot': conduct.snapshot(root), 'turn_start': time.time()}
    (root / 'src/build.py').write_text('print(3)\n')
    accepted = conduct.stop('取込処理を修正しました。', root, changed_state)
    assert accepted.get('decision') != 'block', accepted
    false_save = conduct.stop('取込処理をコミットしました。', root, changed_state)
    assert 'COMMIT_CLAIM' in codes(json.loads(false_save['reason'])['problems'])
    assert conduct.stop('作業ツリー差分 0件です。', root, changed_state).get('decision') != 'block'
    assert conduct.stop('Updated `src/build.py`.', root, changed_state).get('decision') != 'block'
    missing_output = conduct.stop('Created `missing.md`.', root, changed_state)
    assert 'MISSING_PATH' in codes(json.loads(missing_output['reason'])['problems'])
    linked_output = conduct.stop('Created [result.md](' + str(root / 'absent.md') + ').', root, changed_state)
    assert 'MISSING_PATH' in codes(json.loads(linked_output['reason'])['problems'])
    assert conduct.stop('The cited study discusses `source.md`.', root, changed_state).get('decision') != 'block'
    sh(root, 'git', 'restore', 'src/build.py')
    check_state = {'turn_start': time.time()}
    earned = receipt(root, 'true')
    failed = receipt(root, 'false')
    passed = conduct.stop(f'検査は通過しました。{earned}', root, check_state)
    assert passed.get('decision') != 'block', passed
    false_test = conduct.stop(f'検査は通過しました。{failed}', root, check_state)
    assert 'RUN_EXIT' in codes(json.loads(false_test['reason'])['problems'])
    mismatched = conduct.stop(f'`make check` passed. {earned}', root, check_state)
    assert 'RUN_MISMATCH' in codes(json.loads(mismatched['reason'])['problems'])
    fictitious = conduct.stop('検査は通過しました。run:00000000', root, {'start': 0.0})
    assert 'UNKNOWN_RUN' in codes(json.loads(fictitious['reason'])['problems'])
    completion_state = {'completion_conditions': [{'count': 1, 'command': 'never-run'}]}
    incomplete = conduct.stop('指定の処理を終えました。', root, completion_state)
    assert 'REMAINING_CONTRACT' in codes(json.loads(incomplete['reason'])['problems'])
    false_delivery = conduct.stop('納品しました。', root, {'delivery_authorities': [authority]})
    assert 'DELIVERY_REQUIRED' in codes(json.loads(false_delivery['reason'])['problems'])
    restated = conduct.stop('ご質問は価格の決まり方です。', root, {'prompt': '価格の決まり方を教えてください。'})
    assert 'reply-restatement' in codes(json.loads(restated['reason'])['problems'])

    brief = (HERE.parent / 'runtime/HANDOFF.md').read_text(encoding='utf-8').split('```markdown\n', 1)[1].split('\n```', 1)[0]
    sections = list(conduct.sections(brief))
    name, previous = sections[3]
    brief_with_list = brief.replace(f'## {name}\n{previous}', f"## {name}\n{fixture['polite']}")
    assert brief_with_list != brief and not (brief_problems := conduct.lint_brief(brief_with_list)), brief_with_list
    quote_line = next(line for line in brief.splitlines() if line.startswith('> '))
    quoted = brief.replace(quote_line, '> 必要なら念のため' + quote_line[2:])
    assert conduct.lint_brief(quoted) == [], conduct.lint_brief(quoted)
    # A request in the user's own words passes, a question included, when it states the work, the deliverable and the owner.
    for quotation in ('> なんで7巡回区が比較から外れるの？', '> 処方日数は増えたか。'):
        assert conduct.lint_brief(brief.replace(quote_line, quotation)) == []
    natural = ('第7巡回区が比較から外れる理由を調べてください。担当は N1 で、書いてよいのは `work/N1/` の中です。'
               '結果は `work/N1/report.md` に報告してください。')
    assert conduct.lint_brief(natural) == [], conduct.lint_brief(natural)
    assert codes(conduct.lint_brief('第7巡回区が比較から外れる理由を調べてください。')) == {'DELIVERABLE_MISSING', 'OWNER_MISSING'}
    assert 'REQUEST_MISSING' in codes(conduct.lint_brief('## 目的\n\n## 担当範囲\n- `work/a.md`\n\n## 返却\n`work/r.md`\n'))
    assert 'DELIVERABLE_MISSING' in codes(conduct.lint_brief('## Goal\nCompare the groups.\n\n## Scope\n- `work/a.md`\n'))
    assert 'OWNER_MISSING' in codes(conduct.lint_brief('## Goal\nCompare the groups.\n\n## Return\n`work/r.md`\n'))
    caveats = ('- この分解から因果効果は言えない。\n'
               '- 医師の意思決定は分からない。')
    findings = ('- 処置群の平均調剤日数は0.2日増えた。\n'
                '- 比較群の平均調剤日数は0.1日減った。')
    assert 'conversation-caveat-run' in codes(conduct.caveat_list_problems(caveats))
    assert not conduct.caveat_list_problems(findings)
    assert not conduct.caveat_list_problems(caveats.splitlines()[0] + '\n' + findings + '\n' + caveats.splitlines()[1])
    blocked_caveats = conduct.stop(caveats, root, {'start': time.time() + 60})
    assert 'conversation-caveat-run' in codes(json.loads(blocked_caveats['reason'])['problems'])
    inputs_name, inputs_body = sections[4]
    source_items = brief.replace(f'## {inputs_name}\n{inputs_body}',
                                 f'## {inputs_name}\n作業は次の2種の入力を読む．\n\n- `data/literatures/` の論文\n'
                                 '- Google Drive にある，オピオイドと医療の責任を扱う論文\n\n')
    assert 'ja-list-item' not in str(conduct.lint_brief(source_items)), conduct.lint_brief(source_items)
    project = str(root)
    conduct.open_scope(project, '検査を全部点検して最適化しろ。')
    assert conduct.scope_read()[project]['request'] == '検査を全部点検して最適化しろ。'
    deferred = '点検しました。ただし hook-tests の40件は未確認です。'
    assert [p['code'] for p in conduct.scope_problems(deferred, root, {})] == ['TOTAL_SCOPE_OPEN']
    assert conduct.scope_problems('次に残りの検査を読みます。', root, {})
    assert conduct.scope_problems('点検を終えました。外した検査は3件です。', root, {}) == []
    assert conduct.scope_problems(deferred + '続けてよいですか？', root, {}) == []
    assert conduct.scope_problems(deferred, root, {'question_prompt': True}) == []
    assert conduct.scope_problems(deferred, root, {'pause': True}) == []
    assert conduct.scope_problems(deferred, Path(tempfile.mkdtemp()), {}) == []
    for promise in ('次は cross_check の後半を読みます。', 'これから本文を確認します。', '続けて判定を進めます。'):
        assert [p['code'] for p in conduct.scope_problems(promise, root, {})] == ['TOTAL_SCOPE_OPEN'], promise
    assert conduct.scope_problems('cross_check の後半を読み、類似度の閾値を直した。', root, {}) == []
    assert conduct.scope_problems(deferred, root / 'src', {})
    assert conduct.scope_stop(deferred, root, {})['decision'] == 'block'
    transfer_brief = '\n\n'.join('## ' + name + '\n' + ({
        '確定事項': '他のパッケージは別のファイルを変更します。コミットは lead が担う。',
        '担当範囲': '- `src/build.py`', '返却': '`reports/result.md`、`runtime/REPORT.md` の形式。',
    }.get(name, '本文')) for name in conduct.BRIEF['ja'])
    transfer_state = {'original_prompt': transfer_brief}
    transferred = ('## 残り\n2件\n- N1（引継ぎ）：`runtime/REPORT.md` を変更します。\n'
                   '- lead（引継ぎ）：コミットと統合を担当します。')
    assert not conduct.scope_problems(transferred, root, transfer_state)
    assert conduct.scope_problems(transferred, root, {})
    assert conduct.scope_problems(transferred.replace('runtime/REPORT.md', 'src/build.py'), root, transfer_state)
    assert conduct.scope_problems(transferred.replace('lead（引継ぎ）', 'someone（引継ぎ）'), root, transfer_state)
    assert conduct.scope_problems(transferred.replace('2件', '3件'), root, transfer_state)
    assert [p['code'] for p in conduct.scope_problems('全部確認しました。', root, {})] == ['TOTAL_SCOPE_COVERAGE']
    assert conduct.scope_problems('全部確認しました。外した検査は20件中20件です。', root, {}) == []
    assert conduct.scope_problems('All checks were verified: 12/12.', root, {}) == []
    assert [p['code'] for p in conduct.scope_problems('All files were checked.', root, {})] == ['TOTAL_SCOPE_COVERAGE']
    # R7 rests on what the message leaves open: counts, quotations, zero counts and resolved states do not.
    for fine in ('未確認の項目は0件です。', '未確認の項目はありません。', 'There are no unverified items.',
                 '「未確認」は分類名です。', '未確認だった40件を確認しました。', '「点検した範囲で」という表現を禁止する。',
                 '20件中3件が不合格でした。', '2026/11/28 に確認しました。', '12件中12件を確認しました。'):
        assert conduct.scope_problems(fine, root, {}) == [], (fine, conduct.scope_problems(fine, root, {}))
        assert 'conduct-ja-unfinished_report' not in codes(conduct.prose_problems(fine)), fine
    for open_ in ('確認済み: 8/12。', '12件中8件を確認しました。', '残り2件です。', '全部確認していません。',
                  'I have not yet read the appendix.', 'The registry reads are unverified.'):
        assert [p['code'] for p in conduct.scope_problems(open_, root, {})] == ['TOTAL_SCOPE_OPEN'], open_
    assert [p['code'] for p in conduct.scope_problems('点検した範囲で問題はない。', root, {})] == ['TOTAL_SCOPE_OPEN']
    assert [p['code'] for p in conduct.scope_problems('全部確認しました。日付は2026/11/28 です。', root, {})] == ['TOTAL_SCOPE_COVERAGE']
    slop_actions = {rule['id']: rule['action'] for rule in slop.dictionary()['rules']}
    slop_actions.update({rule['id']: rule['action'] for rule in conduct.conduct_rules()})
    for sample in ('必要に応じて図を追加する。', '申し訳ありません。', '推定値は2円です。標本の選択が無作為という仮定の下で、母集団の平均差を表します。'):
        assert all(slop_actions[hit['rule']] == 'flag' for hit in conduct.prose_problems(sample) if hit.get('rule') in slop_actions), sample
    state = {}
    blocked = [conduct.stop(deferred, root, state) for _ in range(conduct.MAX_SCOPE_RETURNS + 1)]
    assert [row.get('decision') for row in blocked[:-1]] == ['block'] * conduct.MAX_SCOPE_RETURNS
    assert 'TOTAL_SCOPE_OPEN' in blocked[0]['reason'] and state['conduct']['TOTAL_SCOPE_OPEN'] == conduct.MAX_SCOPE_RETURNS
    conduct.open_scope(project, '中断して', pause=True)
    assert project not in conduct.scope_read()
    conduct.open_scope(project, 'なぜ全部やらないのか', question=True)
    assert project not in conduct.scope_read()
    print('total-scope gate: deferrals blocked, user decisions, questions and pause pass')

    work = Path(tempfile.mkdtemp())
    brief_text = '\n\n'.join(f'## {name}\n本文' for name in conduct.BRIEF['ja'][:-1])
    brief_text += '\n\n## 返却\n`reports/T1.md`、`runtime/REPORT.md` の形式。\n'
    assert conduct.brief_return_path(brief_text, work) == work / 'reports/T1.md'
    assert conduct.brief_return_path('作業を進めてください。', work) is None
    short_brief = '## 入力\n`data.csv`\n\n## 完了条件\n集計済み\n\n## 返却\n`reports/T2.md`\n'
    assert conduct.brief_return_path(short_brief, work) == work / 'reports/T2.md'
    state = {'original_prompt': brief_text, 'turn_start': time.time()}
    assert conduct.requested_report_path(dict(state, prompt='続けてください。'), work) == work / 'reports/T1.md'
    refused = conduct.brief_stop('この作業には対応できません。', work, state)
    assert refused['decision'] == 'block' and 'BRIEF_REFUSAL' in refused['reason'], refused
    idle = conduct.brief_stop('現時点では未着手のまま終えます。', work, state)
    assert idle['decision'] == 'block' and 'BRIEF_NOT_EXECUTED' in idle['reason'], idle
    assert conduct.stop('この作業には対応できません。', work, state)['decision'] == 'block'
    (work / 'reports').mkdir()
    (work / 'reports/T1.md').write_text('## 結論\n検査は通過しました。run:00000000\n', encoding='utf-8')
    invalid_saved = conduct.brief_stop('報告を書きました。', work, state)
    assert invalid_saved['decision'] == 'block' and 'UNKNOWN_RUN' in codes(json.loads(invalid_saved['reason'])['problems'])
    (work / 'reports/T1.md').write_text('## 結論\n済み\n', encoding='utf-8')
    assert conduct.brief_stop('報告を書きました。', work, state) is None
    (work / 'data.csv').write_text('group,count\nA,13\nB,10\n', encoding='utf-8')
    good_saved = '''## 結論
A群の対象人数はB群を3人上回りました。

## 分かったこと
A群は13人、B群は10人であり、B群を基準とした相対差は30%です。

## 実施
| 操作 | 対象 | 結果 | 証拠 |
|---|---|---|---|
| 集計 | `data.csv` | 群別の対象人数を取得 | `data.csv` |

## 保存
`data.csv`

## 残り
0件

## 判断を求める事項
0件
'''
    (work / 'reports/T1.md').write_text(good_saved, encoding='utf-8')
    assert conduct.brief_stop('報告を書きました。', work, state) is None
    assert conduct.stop('A群はB群より3人多くなります。', work, state).get('decision') != 'block'
    explicit = '正式な報告を `reports/T1.md` に保存してください。'
    assert conduct.formal_report_path(explicit, work) == work / 'reports/T1.md'
    explicit_state = {'original_prompt': explicit, 'turn_start': time.time()}
    (work / 'reports/T1.md').write_text(good_saved.replace('`data.csv` |\n', '`absent.csv` |\n'), encoding='utf-8')
    rejected = conduct.stop('報告を保存しました。', work, explicit_state)
    assert rejected['decision'] == 'block' and 'MISSING_PATH' in codes(json.loads(rejected['reason'])['problems'])
    (work / 'reports/T1.md').write_text(good_saved, encoding='utf-8')
    assert conduct.stop('A群はB群より3人多くなります。', work, explicit_state).get('decision') != 'block'
    old = {'original_prompt': brief_text, 'turn_start': time.time() + 120}
    assert conduct.brief_stop('報告は前の回のものです。', work, old)['decision'] == 'block'
    capped = {'original_prompt': brief_text, 'turn_start': time.time() + 120,
              'conduct': {'BRIEF_NOT_EXECUTED': conduct.MAX_BRIEF_RETURNS}}
    assert conduct.brief_stop('終えます。', work, capped) is None
    assert conduct.brief_stop('対応できません。', work, {'original_prompt': '質問です。'}) is None
    print('brief gate: refusal and non-execution blocked until the Return report is written')
    receipt_fixes()
    print('conduct tests passed')


if __name__ == '__main__':
    main()
