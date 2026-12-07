"""Versioned sentence and non-prose units in economic writing."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paragraph as p
import sentence_annotation as s
from test_writing_requirements import Host, create_run, evidence_fixture


def unit(uid, text, *, kind='sentence', separator='', claims=(), sources=(), attrs=None):
    return dict(unit_id=uid, kind=kind, text=text, separator=separator,
                claim_ids=list(claims), source_refs=list(sources), attributes=attrs or {})


def change(state, op, **data):
    return s.apply_change(state, dict(op=op, **data), expected_sha256=s.state_hash(state))


def value(state):
    return s.current(state)


def run_with_mode(mode, **options):
    brief, bp, specs, sources, rules = evidence_fixture()
    bp['requirements'] = p.seal_requirements(brief, sources)
    return p.ParagraphRun.create(run_id='iv-unit-test', request=brief['original_request'],
        authority=brief['authority'], author_id='editor', operation='econ-writing:compose',
        blueprint=bp, specifications=specs, sources=sources, rules=rules,
        composition_mode=mode, **options)


def intent(run, uid, *, version=1, pid='p1', claims=('n1',), sources=('s1',), **extra):
    return dict(unit_id=uid, reader_gain='Identify the effect among compliers.',
        claim_ids=list(claims), source_refs=list(sources), depends_on=[],
        intent_version=version, origin='prospective', binding=run.contract_binding(pid),
        actor='compliers', outcome='employment', polarity='negative',
        scope='2018–2020 LATE', certainty='conditional on the instrument assumptions',
        function='estimated effect', **extra)


class UnitHistoryTests(unittest.TestCase):
    def setUp(self):
        self.state = s.new_state(['p1', 'p2'], units=[
            unit('intro', 'The instrument shifts eligibility.', separator=' '),
            unit('effect', 'The LATE is −0.12.', separator=' ', claims=['late'], sources=['iv']),
            unit('se', 'The clustered standard error is 0.04.', claims=['precision'], sources=['iv']),
            unit('policy', 'The reform affects compliers.')],
            order={'p1':['intro','effect','se'], 'p2':['policy']})

    def test_append_validates_existing_history_once(self):
        state = s.new_state(['p'])
        expected = {
            20: '4c97126c1d6f273ac4d2313c56b102efbe6e84a7e483a8894e911d10a4c56cee',
            80: '6feab6f991229c87b7393e86c2aa333017e702a7397db1e4839526588a0e9a80',
        }
        counts = []
        for i in range(80):
            op = dict(op='insert', parent_id='p',
                      unit=dict(unit_id=f'u{i}', kind='sentence', text='A sentence.'))
            if len(state['history']) in (20, 80):
                with patch.object(s, 'validate_state', wraps=s.validate_state) as validate:
                    state = s.apply_change(state, op, expected_sha256=s.state_hash(state))
                counts.append(validate.call_count)
                self.assertEqual(s.state_hash(state), expected[i + 1])
                self.assertEqual(s.validate_state(state), expected[i + 1])
            else:
                state = s.apply_change(state, op, expected_sha256=s.state_hash(state))
        self.assertEqual(counts, [1, 1])

    def test_import_origins_have_single_definition(self):
        self.assertEqual(set(s.IMPORT_ORIGINS), {'reported', 'inferred', 'author-stated', 'unknown'})
        self.assertFalse(hasattr(s, '_IMPORT_ORIGINS'))

    def test_append_rejects_corrupted_history_with_original_error(self):
        state = change(self.state, 'insert', unit=unit('extra', 'Extra.'), parent_id='p1')
        state['history'][0]['value']['units']['intro']['text'] = 'Changed.'
        with self.assertRaisesRegex(s.AnnotationError, '^annotation history checksum or generation differs$'):
            change(state, 'insert', unit=unit('next', 'Next.'), parent_id='p1')

    def test_insert_move_and_historical_content(self):
        old = self.state
        inserted = change(old, 'insert', unit=unit('scope','This estimate applies to compliers.',separator=' '),
                          parent_id='p1', after_id='effect')
        self.assertEqual(value(inserted)['order']['p1'], ['intro','effect','scope','se'])
        self.assertEqual(value(inserted)['units']['effect'], value(old)['units']['effect'])
        moved = change(inserted, 'move', unit_id='scope', parent_id='p2', after_id=None)
        self.assertEqual(value(moved)['order']['p2'], ['scope','policy'])
        self.assertEqual(value(moved)['units']['scope'], value(inserted)['units']['scope'])
        self.assertGreater(value(moved)['order_generation'], value(inserted)['order_generation'])
        invalidation = moved['history'][-1]['invalidation']
        self.assertEqual(set(invalidation['paragraph_ids']), {'p1','p2'})
        self.assertTrue({'effect','se','policy'} <= set(invalidation['unit_ids']))
        self.assertEqual(s.compose(moved,'p1',revision=1)['text'], s.compose(old,'p1')['text'])
        self.assertNotIn('scope', value(old)['units'])

    def test_split_merge_retirement_and_responsibilities(self):
        old = self.state
        parts = [unit('identified','The estimate identifies LATE.',separator=' ',claims=['late'],sources=['iv']),
                 unit('magnitude','The estimated effect is −0.12.',separator=' ')]
        state = change(old,'replace',unit_ids=['effect'],units=parts,parent_id='p1',
                       after_id='intro',reason='Separate estimand and magnitude')
        self.assertEqual(value(state)['units']['effect']['replaced_by'], ['identified','magnitude'])
        for uid in ['identified','magnitude']:
            self.assertIn('effect', value(state)['units'][uid]['replaces'])
        self.assertIsNotNone(value(state)['units']['effect']['tombstone'])
        self.assertEqual(value(state)['order']['p1'],['intro','identified','magnitude','se'])
        state = change(state,'replace',unit_ids=['identified','magnitude'],
            units=[unit('combined','LATE is −0.12.',separator=' ',claims=['late'],sources=['iv'])],
            parent_id='p1',after_id='intro',reason='Use one proposition')
        self.assertEqual(set(value(state)['units']['combined']['replaces']), {'identified','magnitude'})
        with self.assertRaises(ValueError):
            change(state,'retire',unit_ids=['combined'],reason='Shorten report')
        retired = change(state,'retire',unit_ids=['combined'],reason='The local estimate is no longer adopted',
                         authority='Principal investigator withdrew the claim')
        tombstone = value(retired)['units']['combined']['tombstone']
        self.assertIn('late',tombstone['dropped_claim_ids'])
        self.assertNotIn('combined',value(retired)['order']['p1'])
        self.assertEqual(s.compose(retired,'p1',revision=1), s.compose(old,'p1'))

    def test_stale_input_exact_retry_and_unknown_ids(self):
        old = self.state
        op = dict(op='move',unit_id='se',parent_id='p2',after_id='policy')
        digest = s.state_hash(old)
        moved = s.apply_change(old,op,expected_sha256=digest)
        self.assertEqual(s.apply_change(moved,op,expected_sha256=digest),moved)
        with self.assertRaises(ValueError):
            s.apply_change(moved,{**op,'after_id':None},expected_sha256=digest)
        for bad in [dict(op='move',unit_id='unknown',parent_id='p1'),
                    dict(op='insert',unit=unit('effect','ATE is positive.'),parent_id='p1'),
                    dict(op='move',unit_id='se',parent_id='p2',after_id='unknown'),
                    dict(op='replace',unit_ids=['effect','effect'],units=[unit('duplicate','Other estimate')],
                         parent_id='p1',reason='Duplicate')]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    s.apply_change(old,bad,expected_sha256=digest)
        self.assertEqual(s.state_hash(old),digest)

    def test_corrupt_revision_and_double_membership(self):
        broken = copy.deepcopy(self.state)
        broken['history'][0]['value']['units']['effect']['text'] = 'The ATE is +0.12.'
        with self.assertRaises(ValueError):
            s.validate_state(broken)
        with self.assertRaises(ValueError):
            s.new_state(['p1','p2'],units=[unit('same','The reform affects compliers.')],
                         order={'p1':['same'],'p2':['same']})
        with self.assertRaises(ValueError):
            s.new_state(['p1'],units=[unit('a','',kind='quote'),unit('b','',kind='quote')],
                        order={'p1':[],'a':['b'],'b':['a']})

    def test_integer_generations_not_lexicographic(self):
        state = s.new_state(['p1'],units=[unit('effect','The LATE is −0.12.',kind='raw')],
                            order={'p1':['effect']})
        # A version transition uses the numeric generation even past a digit boundary.
        for i in range(2,12):
            state = change(state,'update',unit_id='effect',
                           patch={'text':f'Result table revision {i}'},reason='Update table version')
        self.assertEqual(value(state)['units']['effect']['generation'],11)
        self.assertEqual(s.compose(state,'p1',revision=10)['text'],'Result table revision 10')


class IntentTests(unittest.TestCase):
    def setUp(self):
        self.run = create_run()
        self.state = s.new_state(['p1','p2'])
        self.memo = intent(self.run,'late')
        self.review = dict(valid=True,target_id='p1',reason='Specify the identified population')

    def freeze(self):
        return change(self.state,'freeze-intent',intent=self.memo,parent_id='p1',review=self.review)

    def test_intent_is_frozen_and_single_consumption(self):
        pending = self.freeze()
        receipt = value(pending)['pending_intent']
        self.assertEqual(receipt['intent'],self.memo)
        self.assertEqual(value(pending)['order']['p1'],[])
        digest = receipt['sha256']
        with self.assertRaises(ValueError):
            change(pending,'freeze-intent',intent=intent(self.run,'other'),parent_id='p1',review=self.review)
        with self.assertRaises(ValueError):
            change(pending,'accept-sentence',unit_id='late',intent_sha256='0'*64,text='The LATE is −0.12.')
        drafted = change(pending,'accept-sentence',unit_id='late',intent_sha256=digest,text='The LATE is −0.12.')
        self.assertIsNone(value(drafted)['pending_intent'])
        self.assertEqual(value(drafted)['units']['late']['intent'],receipt)
        self.assertEqual(value(drafted)['order']['p1'],['late'])
        with self.assertRaises(ValueError):
            change(drafted,'accept-sentence',unit_id='late',intent_sha256=digest,text='The LATE is −0.12.')
        self.assertEqual(value(pending)['pending_intent']['intent']['origin'],'prospective')

    def test_invalid_intent_and_unknown_dependency(self):
        for malformed in [{**self.memo,'reader_gain':''},{**self.memo,'origin':'reported'},
                          {**self.memo,'depends_on':['absent']},{**self.memo,'intent_version':0}]:
            with self.subTest(malformed=malformed):
                with self.assertRaises(ValueError):
                    change(self.state,'freeze-intent',intent=malformed,parent_id='p1',review=self.review)

    def test_intent_deviation_keeps_intended_claim(self):
        pending = self.freeze()
        receipt = value(pending)['pending_intent']
        text = 'The local effect is −0.12 for compliers.'
        deviation = dict(intended=self.memo,
                         observed='Report both population and magnitude.',
                         span={'start':0,'end':len(text),'quote':text},
                         reason='State the population with the saved estimate.',
                         authority='Write from saved results.',next_intent='Report standard error.')
        state = change(pending,'accept-sentence',unit_id='late',intent_sha256=receipt['sha256'],
                       text=text,deviation=deviation)
        row=value(state)['units']['late']
        self.assertEqual(row['intent']['intent'],self.memo)
        self.assertEqual(row['deviation'],deviation)
        with self.assertRaises(ValueError):
            change(pending,'accept-sentence',unit_id='late',intent_sha256=receipt['sha256'],text=text,
                   deviation={**deviation,'span':{**deviation['span'],'quote':'ATE is identified.'}})


    def test_candidates_cancel_and_upstream_claim_change(self):
        multiple={**self.memo,'claim_ids':['n1','n2']}
        self.assertIn('multiple-propositions',s.review_intent(multiple,'p1')['candidates'])
        with self.assertRaises(ValueError):
            change(self.state,'freeze-intent',intent=self.memo,parent_id='p1',
                   review=dict(valid=False,target_id='p1',reason='Already asserted in the previous paragraph'))
        pending=self.freeze()
        receipt=value(pending)['pending_intent']
        canceled=change(pending,'cancel-intent',intent_sha256=receipt['sha256'],
                        reason='Identification claim requires review',authority='Principal investigator')
        self.assertIsNone(value(canceled)['pending_intent'])
        self.assertEqual(value(canceled)['order']['p1'],[])
        with self.assertRaises(ValueError):
            change(canceled,'freeze-intent',intent=self.memo,parent_id='p1')
        next_pending=change(canceled,'freeze-intent',intent={**self.memo,'intent_version':2},parent_id='p1')
        receipt=value(next_pending)['pending_intent']
        text='ATE across all residents is −0.12.'
        deviation=dict(intended=receipt['intent'], observed={'scope':'ATE for all residents'},
                       span={'start':0,'end':len(text),'quote':text},reason='Extrapolate',
                       authority='author',next_intent=None)
        with self.assertRaises(ValueError):
            change(next_pending,'accept-sentence',unit_id='late',intent_sha256=receipt['sha256'],
                   text=text,deviation=deviation)


class ImportTests(unittest.TestCase):
    def test_markdown_exact_raw_round_trip_and_byte_offsets(self):
        raw = ('\ufeff# 推定結果\r\n\r\n'
               '推定値は−0.12である。「識別条件は固定する。」 標準誤差は0.04。\r\n\r\n'
               'Dr. Smith estimates LATE, e.g. for compliers. The coefficient is $\\beta=0.2$.\r\n'
               'See Table 2.[^sample]\r\n\r\n'
               '- Report the estimate. Report its standard error.\r\n\r\n'
               '[^sample]: The sample excludes minors.\r\n\r\n'
               '~~~r\r\n# [^ghost]\r\nprint(0.12)\r\n~~~\r\n').encode()
        state = s.import_manuscript(raw,path='results.qmd')
        self.assertEqual(s.compose(state,'p1')['text'].encode(),raw)
        snapshot = value(state)
        records = list(snapshot['units'].values())
        self.assertTrue({'heading','sentence','list','footnote','code'} <= {r['kind'] for r in records})
        sentences = [r for r in records if r['kind']=='sentence']
        self.assertTrue(any('−0.12' in r['text'] for r in sentences))
        self.assertTrue(any('Dr. Smith' in r['text'] and 'e.g.' in r['text'] for r in sentences))
        self.assertTrue(any('$\\beta=0.2$' in r['text'] for r in sentences))
        item = next(r for r in records if r['kind']=='list')
        self.assertGreaterEqual(len(snapshot['order'][item['unit_id']]),2)
        for r in sentences:
            span=r['source_span']
            self.assertEqual(raw[span['byte_start']:span['byte_end']].decode(),r['text'])
        self.assertEqual(snapshot['import_record']['paragraphs']['p1']['raw_sha256'],p.sha(raw))
        self.assertNotIn('ghost',str(snapshot['import_record']['diagnostics']))

    def test_tex_and_nonprose_block_attributes(self):
        text=('\\section{Estimation}\nCoefficient $\\beta=2.6$ is positive. The estimate is local.\n\n'
              '\\begin{equation}\n\\beta=2.6 \\label{eq:late}\n\\end{equation}\n'
              '\\begin{tabular}{lr}\nLATE & 2.6 \\\\\nSE & 0.04 \\\\\n\\end{tabular}\n')
        state=s.import_manuscript(text.encode(),path='estimation.tex')
        self.assertEqual(s.compose(state,'p1')['text'],text)
        records=value(state)['units'].values()
        self.assertIn('display-math',{r['kind'] for r in records})
        self.assertIn('table',{r['kind'] for r in records})
        math=next(r for r in records if r['kind']=='display-math')
        self.assertEqual(math['attributes']['label'],'eq:late')
        self.assertIn('2.6',math['attributes']['body'])
        image=r'\begin{figure}\includegraphics{estimates.pdf}\label{fig:effects}\end{figure}'
        figure_state=s.import_manuscript(image,path='estimation.tex')
        figure=next(r for r in value(figure_state)['units'].values() if r['kind']=='figure')
        self.assertEqual(figure['attributes']['exhibit_id'],'fig:effects')
        self.assertEqual(s.compose(figure_state,'p1')['text'],image)
        for bad in [unit('code','coef <- -0.12',kind='code',attrs={'artifact_sha256':'bad'}),
                    unit('note','Sample excludes minors.',kind='footnote',attrs={'label':1})]:
            with self.assertRaises(ValueError):
                s.new_state(['p1'],units=[bad],order={'p1':[bad['unit_id']]})

    def test_report_origins_exact_matching_and_separate_requirements(self):
        sentence='The local estimate is −0.12.'
        raw=sentence+' The clustered standard error is 0.04. The population is compliers.'
        reports=[
            dict(paragraph_id='p1',text=sentence,origin='reported',reporter='External AI',confidence='stated',
                 intent={'reader_gain':'Report the local effect'},observed='Report the local effect'),
            dict(paragraph_id='p1',text='The estimate is +0.12.',origin='author-stated',reporter='Researcher',
                 confidence=0.9,intent={'reader_gain':'Report magnitude'}),
            dict(paragraph_id='p1',text='The population is compliers.',origin='inferred',
                 reporter='Reviewer',confidence=0.6,intent={'reader_gain':'Limit interpretation'})]
        guessed=[dict(id='reader',text='Policy staff',origin='inferred',reporter='Reviewer',confidence=0.5)]
        state=s.import_manuscript(raw,path='estimation.md',reports=reports,requirements=guessed)
        snapshot=value(state)
        record=snapshot['import_record']
        self.assertEqual([r['exact_span_match'] for r in record['reports']],[True,False,True])
        self.assertEqual(record['requirements'],guessed)
        self.assertEqual(s.compose(state,'p1')['text'],raw)
        self.assertTrue({'reported','inferred','unknown'} <= {r['intent']['origin'] for r in snapshot['units'].values()
                                                             if r.get('intent')})
        self.assertIn('report-text-mismatch',{d['code'] for d in record['diagnostics']})
        with self.assertRaises(ValueError):
            s.import_manuscript(raw,reports=[{**reports[0],'origin':'prospective'}])

    def test_footnote_reference_diagnostics(self):
        raw=('The sample excludes minors.[^sample] The coefficient is local.[^missing]\n\n'
             '[^sample]: Sample restriction.\n\n[^sample]: Repeated label.\n\n'
             '[^unused]: Unused robustness result.\n\n`[^ghost]`\n')
        snapshot=value(s.import_manuscript(raw,path='draft.md'))
        diagnostics=s.structure_diagnostics(snapshot)
        codes={d['code'] for d in diagnostics}
        self.assertTrue({'missing-footnote','duplicate-footnote','unreferenced-footnote'} <= codes)
        self.assertNotIn('ghost',str(diagnostics))

    def test_partial_report_is_not_a_sentence_intent(self):
        text='The LATE is −0.12. The clustered standard error is 0.04.'
        partial=dict(paragraph_id='p1',text='−0.12',origin='reported',reporter='External AI',
                     confidence=0.8,intent={'reader_gain':'Report the estimate'})
        snapshot=value(s.import_manuscript(text,reports=[partial]))
        self.assertTrue(snapshot['import_record']['reports'][0]['exact_span_match'])
        self.assertIn('report-partial-span',{d['code'] for d in snapshot['import_record']['diagnostics']})
        self.assertTrue(all(r['intent']['origin']=='unknown' for r in snapshot['units'].values()
                            if r.get('intent')))


class ParagraphRunTests(unittest.TestCase):
    def test_legacy_short_compose(self):
        run=create_run(legacy=True)
        self.assertNotIn('sentence_annotations',run.state)
        host=Host()
        run.write(host,host.observe)
        run.integrate_manuscript(host,host.observe)
        self.assertTrue(p.validate_packet(run.packet(),run.state['manuscript']['text'])['valid'])

    def test_detailed_composition_checkpoint_and_integration(self):
        run=run_with_mode('detailed')
        for pid, uid, claim, source in [('p1','estimate','n1','s1'),('p2','precision','n2','s2')]:
            memo=intent(run,uid,pid=pid,claims=(claim,),sources=(source,))
            # The run, not the standalone unit processor, owns checkpointing.
            run.freeze_sentence_intent(pid,uid,memo,expected_sha256=s.state_hash(run.state['sentence_annotations']))
            receipt=value(run.state['sentence_annotations'])['pending_intent']
            text=run.state['paragraphs'][pid]['spec']['central_proposition']['claim']
            run.accept_sentence(uid,text,intent_sha256=receipt['sha256'],
                                expected_sha256=s.state_hash(run.state['sentence_annotations']))
            self.assertEqual(run.compose_units(pid)['text'],text)
        host=Host()
        run.write(host,host.observe)
        run.integrate_manuscript(host,host.observe)
        manuscript=run.state['manuscript']
        self.assertIn('unit_span_map',manuscript)
        self.assertEqual(len(manuscript['unit_span_map']),2)
        for span in manuscript['unit_span_map']:
            row=value(run.state['sentence_annotations'])['units'][span['unit_id']]
            self.assertEqual(manuscript['text'][span['start']:span['end']],row['text'])
            self.assertEqual(manuscript['text'].encode()[span['byte_start']:span['byte_end']].decode(),row['text'])
        self.assertTrue(p.validate_packet(run.packet(),manuscript['text'])['valid'])
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'state.json'
            run.save(path)
            loaded=p.ParagraphRun.load(path,resume=False)
            self.assertEqual(loaded.state['sentence_annotations'],run.state['sentence_annotations'])
            self.assertEqual(loaded.compose_units('p1',revision=3),run.compose_units('p1',revision=3))

    def test_failed_atomic_save_recovers_original_pending_intent(self):
        run=run_with_mode('detailed')
        memo=intent(run,'estimate')
        run.freeze_sentence_intent('p1','estimate',memo,
            expected_sha256=s.state_hash(run.state['sentence_annotations']))
        pending=value(run.state['sentence_annotations'])['pending_intent']
        digest=s.state_hash(run.state['sentence_annotations'])
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'state.json'
            run.save(path)
            old=path.read_bytes()
            with patch.object(p.os,'replace',side_effect=OSError('interrupted save')):
                with self.assertRaises(OSError):
                    run.accept_sentence('estimate','The IV estimate is −0.12 for compliers in 2018–2020.',
                                        intent_sha256=pending['sha256'],expected_sha256=digest)
            self.assertEqual(path.read_bytes(),old)
            recovered=p.ParagraphRun.load(path)
            recovered.accept_sentence('estimate','The IV estimate is −0.12 for compliers in 2018–2020.',
                intent_sha256=pending['sha256'],expected_sha256=digest)
            self.assertEqual(value(recovered.state['sentence_annotations'])['order']['p1'],['estimate'])
            self.assertIsNone(value(recovered.state['sentence_annotations'])['pending_intent'])

    def test_import_mode_uses_original_paragraphs(self):
        original={'p1':'The IV estimate is −0.12 for compliers in 2018–2020.',
                  'p2':'The clustered standard error is 0.04.'}
        run=run_with_mode('import',original_paragraphs=original,import_options={'path':'report.md'})
        for pid, text in original.items():
            self.assertEqual(run.compose_units(pid)['text'],text)
        self.assertTrue(all(row['intent']['origin']=='unknown'
                            for row in value(run.state['sentence_annotations'])['units'].values()
                            if row.get('intent')))

    def test_detailed_guard_scientific_deviation_and_renewed_intent(self):
        run=run_with_mode('detailed')
        expected=lambda: s.state_hash(run.state['sentence_annotations'])
        with self.assertRaisesRegex(ValueError,'sealed intent'):
            run.apply_unit_change(dict(op='insert',unit=unit('bypass','ATE is identified.'),parent_id='p1'),
                                  expected_sha256=expected())
        memo=intent(run,'estimate')
        run.freeze_sentence_intent('p1','estimate',memo,expected_sha256=expected())
        receipt=value(run.state['sentence_annotations'])['pending_intent']
        run.cancel_sentence_intent(intent_sha256=receipt['sha256'],expected_sha256=expected(),
                                   reason='Review adopted population',authority='Principal investigator')
        self.assertEqual(run.state['sentence_annotations']['history'][-1]['operation']['reason'],
                         'Review adopted population')
        run.freeze_sentence_intent('p1','estimate',{**memo,'intent_version':2},expected_sha256=expected())
        receipt=value(run.state['sentence_annotations'])['pending_intent']
        text='The average effect across all residents is −0.12.'
        dev=dict(intended=receipt['intent'],observed={'scope':'ATE for all residents'},
                 span=dict(start=0,end=len(text),quote=text),reason='Proposed change in the target population',
                 authority='Principal investigator',claim_update='Review instrumental-variable assumptions',
                 next_intent=None)
        run.accept_sentence('estimate',text,intent_sha256=receipt['sha256'],expected_sha256=expected(),deviation=dev)
        self.assertEqual(value(run.state['sentence_annotations'])['units']['estimate']['deviation'],dev)
        with self.assertRaisesRegex(ValueError,'renewed sealed intent'):
            run.apply_unit_change(dict(op='update',unit_id='estimate',patch={'deviation':None}),
                                  expected_sha256=expected())
        with self.assertRaisesRegex(ValueError,'scientific deviation'):
            run.tasks()
        # Restore the adopted W1 claim by renewing (not editing) the previous intent.
        run.freeze_sentence_intent('p1','estimate',{**memo,'intent_version':3},expected_sha256=expected())
        receipt=value(run.state['sentence_annotations'])['pending_intent']
        correct='The IV estimate is −0.12 for compliers in 2018–2020.'
        run.accept_sentence('estimate',correct,intent_sha256=receipt['sha256'],expected_sha256=expected())
        self.assertEqual(run.tasks()[0]['payload']['sentence_annotation']['text'],correct)
        with self.assertRaisesRegex(ValueError,'sealed intent'):
            run.apply_unit_change(dict(op='update',unit_id='estimate',patch={'text':text}),expected_sha256=expected())

    def test_moved_unit_retains_original_binding_and_diagnostics(self):
        run=run_with_mode('detailed')
        expected=lambda: s.state_hash(run.state['sentence_annotations'])
        run.freeze_sentence_intent('p1','estimate',intent(run,'estimate'),expected_sha256=expected())
        pending=value(run.state['sentence_annotations'])['pending_intent']
        run.accept_sentence('estimate','The IV estimate is −0.12 for compliers in 2018–2020.',
                             intent_sha256=pending['sha256'],expected_sha256=expected())
        run.apply_unit_change(dict(op='move',unit_id='estimate',parent_id='p2'),expected_sha256=expected())
        annotation=run.tasks()[0]['payload']['sentence_annotation']
        bound=annotation['intent_bindings'][0]
        self.assertEqual(bound['writing_binding']['paragraph_id'],'p1')
        self.assertEqual(bound['placement_binding']['paragraph_id'],'p2')
        self.assertEqual(run.sentence_unit_bindings()['estimate'],run.contract_binding('p2'))
        self.assertFalse(bound['writing_binding_current'])
        self.assertEqual(bound['intent_sha256'],pending['sha256'])
        original={'p1':'The reform applies to compliers.[^sample]','p2':'The clustered standard error is 0.04.'}
        imported=run_with_mode('import',original_paragraphs=original)
        self.assertEqual({x['code'] for x in imported.unit_diagnostics()}, {'missing-footnote'})
        self.assertEqual(imported.unit_diagnostics(revision=1),imported.unit_diagnostics())

    def test_unbound_block_reference_rejected_before_checkpoint(self):
        run=run_with_mode('detailed')
        prior=s.state_hash(run.state['sentence_annotations'])
        block=unit('table','| LATE | −0.12 |',kind='table',claims=['n1'],
                   sources=['unadopted-estimate'],attrs={'saved_result_id':'table-1'})
        with self.assertRaisesRegex(ValueError,'unbound source'):
            run.apply_unit_change(dict(op='insert',unit=block,parent_id='p1'),expected_sha256=prior)
        self.assertEqual(s.state_hash(run.state['sentence_annotations']),prior)

    def test_schema_keeps_legacy_and_validates_unit_kinds(self):
        import jsonschema
        schema=json.loads(Path(p.__file__).with_name('paragraph.schema.json').read_text())
        validator=jsonschema.Draft202012Validator({**schema,'$ref':'#/$defs/SentenceAnnotations'})
        state=s.import_manuscript('The LATE is −0.12.\n\n[^n]: Note.\n')
        self.assertFalse(list(validator.iter_errors(state)))
        run=run_with_mode('detailed')
        pending=change(s.new_state(['p1','p2']),'freeze-intent',intent=intent(run,'effect'),parent_id='p1')
        self.assertFalse(list(validator.iter_errors(pending)))
        invalid=copy.deepcopy(state)
        code=next(r for r in invalid['history'][0]['value']['units'].values() if r['kind']=='footnote')
        code['attributes']['label']=12
        self.assertTrue(list(validator.iter_errors(invalid)))


if __name__=='__main__':
    unittest.main()
