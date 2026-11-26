#!/usr/bin/env python3
"""Check Japanese text placement and provide read-only usage consultations."""

from fnmatch import fnmatchcase
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tokenize


ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / 'quality/japanese_paths.txt'
JAPANESE = re.compile(
    r'[\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff'
    r'\uf900-\ufaff\uff66-\uff9f\U0001aff0-\U0001b16f'
    r'\U00020000-\U0002fa1f\U00030000-\U000323af]'
)
QUOTED = re.compile(r'''"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`\n]*`''')
INLINE_CODE = re.compile(r'`[^`\n]+`')
PYTHON_LITERALS = {tokenize.STRING, getattr(tokenize, 'FSTRING_MIDDLE', None)}


# The manuscript scanner supplies visible text with protected spans masked.
# These are grammatical cues, not replacements applied to the source.
_AUXILIARY = re.compile(
    r'(?:[てで]|(?:ご|御|お)[一-龯ぁ-ん]{1,12}?(?<![をがはに]))'
    r'(?P<form>下さ(?:いますか|いました|います|い|る|った|れば)|'
    r'頂(?:きました|きます|ける|いた|いて|き|く|かない)|'
    r'見(?:ました|ます|ません|れば|ない|よう|たい|る|た|て))'
)
_ABILITY_FORM = re.compile(
    r'(?:ことが|(?:推定|識別|計算|集計|分析|検討|比較|確認|参加|提出)(?:が)?)'
    r'(?P<form>出来(?:ません|ました|ます|ない|れば|る|た|て))'
)
_LEXICAL_VERB = re.compile(
    r'[をが](?P<form>下さ(?:います|い|る)|頂(?:く|いた|きます|き|いて)|見(?:る|た|ます|て))'
)
_FORMAL_NOUN = re.compile(
    r'(?:する|した|される|された|している|していた|できる|である|ない|なる|'
    r'[一-龯ぁ-ん](?:った|んだ|いた|して|う|く|ぐ|す|つ|ぬ|ぶ|む|る|い))'
    r'(?P<form>事|為)(?=[をにがはでのともへや、，。．）\s]|$)'
)
_LEXICAL_NOUN = re.compile(r'事の経緯|事件|事実|事項|事業|為替|為政|作為|無作為')
_ORTHOGRAPHIC = re.compile(
    r'(?<=[ぁ-んァ-ヶ一-龯])[ \t\u3000]+(?=[A-Za-z0-9])|'
    r'(?<=[A-Za-z0-9])[ \t\u3000]+(?=[ぁ-んァ-ヶ一-龯])|'
    r'[Ａ-Ｚａ-ｚ０-９]+|(?m:^[ \t]*(?:[-*+・]|[0-9０-９]+[.)．）])[ \t]+)|'
    r'(?<=\d)[,，](?=\d{3}(?:\D|$))'
)
_SENTENCE_STOP = re.compile(r'[。！？!?]|(?<!\d)．|．(?!\d)|\.(?=\s|$)|\n[ \t]*\n')
_PAREN_PAIRS = {'（': '）', '(': ')'}
_PAREN_REQUIRED = re.compile(
    r'\d|信頼区間|標準誤差|識別|仮定|制約|条件|標本|比較群|処置群|対照群|'
    r'対象期間|対象地域|出典|引用|バージョン|改訂|以下|略称|定義|'
    r'式[（(]?|[=＝≤≥<>≠±]|\b(?:CI|SE|ATT|ITT|LATE|OLS|IV|RDD|DID)\b|'
    r'[A-Za-z][A-Za-z \t/-]{1,}(?:[A-Za-z]|\b)'
)
_PAREN_SAMPLE = re.compile(r'標本|処置群|対照群|条件')
_PREREQUISITE = re.compile(r'先に|まず|あらかじめ|予め|事前に|してから|した後|確認後|済ませ')
_PREREQUISITE_ACTION = re.compile(r'確認|取得|除外|集計|照合|推定|作成|検討|準備|実行|読み込')
_MODAL_CONTEXT = re.compile(
    r'実現可能|実行可能|予算制約|資金制約|需要制約|選択集合|機会集合|法令|法定|制度|'
    r'要件|資格|均衡|理論|命題|仮定|識別|反実仮想|利潤最大化|効用最大化|'
    r'予測|可能性|制約下|ときに限り|場合に限り|なら|であれば|'
    r'(?:家計|企業|労働者|消費者|自治体|対象者|申請者|事業者|世帯)[はが]'
)
_POTENTIAL = re.compile(
    r'(?:読み取れ|切り出せ|抜き出せ|見つけ出せ|見張れ|読め|書け|使え|言え|作れ|試せ|選べ|'
    r'探せ|戻せ|残せ|直せ|消せ|開け|追え|辿れ|たどれ|行え|増やせ|減らせ|拾え|'
    r'渡せ|またげ|送れ|動かせ|話せ|聞け|待て|持て|取れ|呼べ|払え|移せ|守れ|'
    r'許せ|頼め|買え|通せ|見れ|食べれ)'
    r'(?:ません|ました|ます|ない|なく|れば|ず|る|た|て)'
)
_COLLOQUIAL = re.compile(
    r'って(?:いう|こと|ことだ)|じゃ(?:ない|なく|ん)|(?:すごく|ざっくり|とりあえず)|'
    r'(?:もの|こと)とか(?=[をがは、，。．])'
)
_POLITE_STYLE = re.compile(r'(?:でした|でしょう|です|ませんでした|ません|ました|ます)\s*$')
_PLAIN_STYLE = re.compile(r'(?:である|であった|ではない|した|しなかった|する|となる)\s*$')


def _usage_sentences(text):
    start = 0
    for stop in _SENTENCE_STOP.finditer(text):
        if text[start:stop.start()].strip():
            yield start, stop.start(), text[start:stop.start()]
        start = stop.end()
    if text[start:].strip():
        yield start, len(text), text[start:]


def _parentheses(text):
    stack = []
    for index, char in enumerate(text):
        if char in _PAREN_PAIRS:
            stack.append((char, index))
        elif stack and char == _PAREN_PAIRS[stack[-1][0]]:
            _, start = stack.pop()
            if not stack:
                yield start, index + 1


def _compact_phrase(text):
    return re.sub(r'[\s、，。．・のがをは]', '', text)


def academic_usage(text, *, profile=None, genre=None):
    """Return local Unicode spans for Japanese usage review, never apply an edit.

    Rows marked excluded record an observed form whose grammatical function,
    scientific content or original formatting calls for preservation. The
    calling source-view scanner maps the spans to the manuscript and handles
    quotations, equations, code, project names and other protected ranges.
    """
    rows = []

    def emit(rid, start, end, reason, *, excluded=False, **details):
        rows.append(dict(rule_id=rid, start=start, end=end, reason=reason,
                         excluded=excluded, **details))

    for match in _AUXILIARY.finditer(text):
        form = match['form']
        start, end = match.span('form')
        emit('ja-auxiliary-form', start, end,
             '補助動詞の漢字表記をひらがなにする候補。実質動詞であれば維持する。',
             usage='auxiliary', suggested_form={'下': 'くだ', '頂': 'いただ', '見': 'み'}[form[0]] + form[1:])
    for match in _ABILITY_FORM.finditer(text):
        emit('ja-auxiliary-form', *match.span('form'),
             '可能の用法で表記をひらがなにする候補。可能性の主張は維持する。',
             usage='auxiliary', suggested_form='でき' + match['form'][2:])
    for match in _LEXICAL_VERB.finditer(text):
        emit('ja-auxiliary-form', *match.span('form'),
             '目的語を取る実質動詞の表記を維持する。', excluded=True, usage='lexical-verb')

    for match in _FORMAL_NOUN.finditer(text):
        form = match['form']
        emit('ja-formal-noun', *match.span('form'),
             '述語を受ける形式用法だけひらがなにする候補。理由・目的の作用域を保つ。',
             usage='formal-noun', suggested_form={'事': 'こと', '為': 'ため'}[form])
    for match in _LEXICAL_NOUN.finditer(text):
        emit('ja-formal-noun', *match.span(),
             '実質名詞・専門用語の漢字表記を維持する。', excluded=True, usage='lexical-noun')

    # Preserve local convention, rather than normalizing a manuscript to NFC,
    # ASCII or a global whitespace/width rule. Bold boundaries are handled by
    # the shared structural scanner.
    for match in _ORTHOGRAPHIC.finditer(text):
        emit('ja-orthography', *match.span(),
             '和欧間の空白・全半角・列挙記号・桁区切りは原文と指定書式を優先する。',
             excluded=True, usage='original-format', profile=profile)

    for start, end in _parentheses(text):
        content = text[start + 1:end - 1].strip()
        if not content:
            continue
        left = re.split(r'[。．！？\n]', text[max(0, start - 100):start])[-1]
        right = re.split(r'[。．！？\n]', text[end:end + 100])[0]
        # A parenthesized instruction can mention the sample without being a
        # statement of the sampled population. Preserve conditions and scope.
        prerequisite = (_PREREQUISITE.search(content) and _PREREQUISITE_ACTION.search(content)
                        and re.search(r'(?:する|します|せよ|ください|こと|した後|してから)$', content))
        required = _PAREN_REQUIRED.search(content)
        if required and (not prerequisite or not _PAREN_SAMPLE.fullmatch(required[0])
                         or re.search(r'信頼区間|標準誤差|識別|仮定|制約|\d|(?:場合|とき|だけ|限る)', content)):
            emit('ja-parenthesis', start, end,
                 '統計量・識別条件・定義・引用・仕様等の中身がある括弧を保持する。',
                 excluded=True, usage='substantive-parenthesis')
        elif prerequisite:
            emit('ja-parenthesis', start, end,
                 '前置き作業を本文で説明する候補。原文にある作業の順序、理由、条件の掛かり先を保つ。',
                 usage='ordered-prerequisite', preceding=left, following=right)
        else:
            key = _compact_phrase(content)
            if len(key) >= 2 and (_compact_phrase(left).endswith(key) or _compact_phrase(right).startswith(key)):
                emit('ja-parenthesis', start, end,
                     '直前・直後と同語の補足を整理する候補。新しい意味を持つ場合は保持する。',
                     usage='repeated-parenthesis', preceding=left, following=right)
            else:
                emit('ja-parenthesis', start, end,
                     '括弧の役割が確定しないため原文を保持する。',
                     excluded=True, usage='undetermined-parenthesis')

    normalized_profile = str(profile or '').casefold()
    normalized_genre = str(genre or '').replace('-', '_').casefold()
    conversational = (normalized_profile in ('general', 'colloquial', '口語', 'public')
                      or normalized_genre in ('public_column', 'general_policy_explanation'))
    formal = not conversational and (
        normalized_profile in ('academic-ja', 'specialist', 'formal', '文語')
        or normalized_genre in ('paper', 'abstract', 'referee_report', 'referee_response',
                                'referee_correspondence', 'memo', 'proposal', 'institution_note'))
    sentence_rows = list(_usage_sentences(text))
    styles = []
    for start, end, sentence in sentence_rows:
        if not JAPANESE.search(sentence):
            continue
        for name, pattern in (('polite', _POLITE_STYLE), ('plain', _PLAIN_STYLE)):
            if match := pattern.search(sentence):
                styles.append((name, start + match.start(), start + match.end()))
                break
        for match in _COLLOQUIAL.finditer(sentence):
            emit('ja-register-mix', start + match.start(), start + match.end(),
                 '日常語と投稿先・読者に適した文体を照合する。語の含意を変えない。',
                 excluded=not formal, usage='colloquial', profile=profile, genre=genre)
        for match in _POTENTIAL.finditer(sentence):
            # A short potential is a style consultation only when no explicit
            # scientific, feasibility or institutional condition is signaled.
            semantic = _MODAL_CONTEXT.search(sentence)
            emit('ja-potential-verb', start + match.start(), start + match.end(),
                 '理論・制度上の可能性を表すため語形を維持する。' if semantic else
                 '文語の要件を確認する。可能性・確度を変えず語形の変更を検討する。' if formal else
                 '読者と文体に適した短い可能形を維持する。',
                 excluded=bool(semantic) or not formal, usage='semantic-modal' if semantic else 'short-potential',
                 profile=profile, genre=genre)
    # Reporting and correspondence can prescribe polite endings. A paper's
    # plain prose has different defaults, but a policy document's explicit
    # profile remains the authority. Do not infer a required style from one
    # isolated sentence in an unspecified genre.
    expected = ('polite' if normalized_genre in ('referee_response', 'referee_correspondence', 'coauthor_request')
                else 'plain' if normalized_genre in ('paper', 'abstract', 'referee_report') else None)
    if normalized_profile in ('polite', 'ですます', 'です・ます調'):
        expected = 'polite'
    elif normalized_profile in ('plain', 'である調'):
        expected = 'plain'
    if expected is None and len({name for name, _, _ in styles}) > 1:
        expected = max(('plain', 'polite'), key=lambda name: sum(style == name for style, _, _ in styles))
    if expected:
        for name, start, end in styles:
            if name != expected:
                emit('ja-register-mix', start, end,
                     '指定文体または周辺文と終止形が異なる。主張・時制・敬意を変えず統一を検討する。',
                     usage='ending-register', observed_register=name, expected_register=expected,
                     profile=profile, genre=genre)
    return sorted(rows, key=lambda row: (row['start'], row['end'], row['rule_id']))


def literal_ranges(name, source):
    if not name.endswith('.py'):
        pattern = INLINE_CODE if name.endswith(('.md', '.txt')) else QUOTED
        return [match.span() for match in pattern.finditer(source)]

    offsets = [0, *(match.end() for match in re.finditer('\n', source))]
    spans = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type in PYTHON_LITERALS:
                start_line, start_column = token.start
                end_line, end_column = token.end
                spans.append((offsets[start_line - 1] + start_column,
                              offsets[end_line - 1] + end_column))
    except (tokenize.TokenError, IndentationError):
        return []
    return spans


def literal_review(name, source):
    spans = literal_ranges(name, source)
    matches = [match for start, end in spans
               for match in JAPANESE.finditer(source, start, end)]
    digest = sha256(''.join(match[0] for match in matches).encode()).hexdigest()
    return digest, spans


def first_unapproved(name, source, expected):
    if expected:
        digest, spans = literal_review(name, source)
        if digest == expected:
            offset = 0
            for start, end in spans:
                if match := JAPANESE.search(source, offset, start):
                    return match
                offset = end
            return JAPANESE.search(source, offset)
    return JAPANESE.search(source)


def main():
    patterns, reviewed = [], {}
    for raw in ALLOWLIST.read_text(encoding='utf-8').splitlines():
        if (line := raw.strip()) and not line.startswith('#'):
            name, separator, digest = line.partition('\t')
            if separator:
                reviewed[name] = digest
            else:
                patterns.append(name)
    tracked = subprocess.check_output(
        ['git', 'ls-files', '-z', '--deduplicate'], cwd=ROOT
    ).split(b'\0')
    flagged = 0
    for entry in filter(None, tracked):
        name = os.fsdecode(entry)
        path = ROOT / name
        if any(fnmatchcase(name, pattern) for pattern in patterns) or name in reviewed or not path.is_file():
            continue
        try:
            source = path.read_text(encoding='utf-8')
        except (FileNotFoundError, UnicodeDecodeError):
            continue
        if '\0' not in source and (match := first_unapproved(name, source, reviewed.get(name))):
            line = source.count('\n', 0, match.start()) + 1
            print(f'{name}:{line}')
            flagged += 1
    print(f'Japanese text: {flagged} files flagged')
    return int(flagged > 0)


if __name__ == '__main__':
    raise SystemExit(main())
