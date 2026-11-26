"""Economic sentence annotations and two-stage diagnostic review (W4)."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paragraph as p
import sentence_annotation as s
import slop
from test_writing_requirements import create_run, evidence_fixture, Host
from test_sentence_annotation import unit, change, value, run_with_mode


def span(text, quote=None):
    quote = text if quote is None else quote
    start = text.index(quote)
    return dict(start=start, end=start + len(quote), quote=quote)


def imported_run(paragraphs=None):
    _, _, specs, _, _ = evidence_fixture()
    return run_with_mode(
        'import',
        original_paragraphs=paragraphs or {
            row['paragraph_id']: row['central_proposition']['claim']
            for row in specs
        },
    )


def sentence_units(run, pid):
    state = run.state['sentence_annotations']
    return [value(state)['units'][row['unit_id']] for row in run.compose_units(pid)['spans']
            if row['kind'] == 'sentence']


class LegacyReviewTests(unittest.TestCase):
    def test_old_local_review_problem_and_repair_remain_valid(self):
        run = create_run(legacy=True)
        spec = run.state['paragraphs']['p1']['spec']
        text = spec['central_proposition']['claim']
        review = dict(paragraph_id='p1', text_sha256=p.sha(text), spec_sha256=p.content_hash(spec),
                      assessment='The local effect is reported for the identified group.',
                      findings=[])
        result = p.validate_local_review(review, spec, text, run.state['sources'], [], independent=False)
        self.assertTrue(result['passed'])
        review['findings'] = [dict(problem='The time window needs an explanation.',
                                   repair='State why 2018–2020 is used.', span=span(text, '2018–2020'))]
        result = p.validate_local_review(review, spec, text, run.state['sources'], [], independent=False)
        self.assertFalse(result['passed'])
        self.assertTrue(result['semantic_review_performed'])
        review['findings'][0]['span']['quote'] = '2017–2020'
        with self.assertRaises(p.ParagraphError):
            p.validate_local_review(review, spec, text, run.state['sources'], [], independent=False)

    def test_legacy_review_through_run_and_saved_packet(self):
        class LocalHost(Host):
            def __call__(self, task):
                if task['operation'] != 'writing:paragraph-review':
                    return super().__call__(task)
                payload = task['payload']
                output = dict(paragraph_id=payload['paragraph_id'], text_sha256=payload['text_sha256'],
                              spec_sha256=p.content_hash(payload['specification']), binding=payload['binding'],
                              assessment='The estimate and sampling error correspond to saved results.',
                              findings=[])
                eid = str(len(self.events) + 1)
                original = json.dumps(output, ensure_ascii=False)
                returned = dict(worker_id='reviewer', event_id=eid, input_sha256=task['input_sha256'],
                                return_text=original, turn_ref='turn-' + eid)
                self.events[eid] = dict(returned, return_sha256=p.sha(original), status='completed',
                                        execution_kind='single-agent-sequential')
                return returned
        run, host = create_run(legacy=True), LocalHost()
        run.write(host, host.observe)
        for pid in ('p1', 'p2'):
            self.assertTrue(run.review(pid, host, host.observe)['result']['passed'])
        run.integrate_manuscript(host, host.observe)
        self.assertTrue(p.validate_packet(run.packet(), run.state['manuscript']['text'])['valid'])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'legacy.json'
            run.save(path)
            restored = p.ParagraphRun.load(path, resume=False)
            self.assertEqual(restored.state['paragraphs']['p1']['review'],
                             run.state['paragraphs']['p1']['review'])
            self.assertNotIn('sentence_annotations', restored.state)


def annotation(state, uid, *, pid='p1', relation='paragraph_start', roles=('definition',),
               importance='core', predecessor=None, requirements=(), claims=(), sources=(),
               techniques=(), depends_on=(), binding=None, **extra):
    binding = binding or {}
    return dict(
        relation=relation, roles=list(roles), importance=importance,
        techniques=list(techniques), label_status='proposed',
        reason='The classification follows the intended increment and surrounding claims.',
        predecessor_id=predecessor,
        paragraph_ref=dict(paragraph_id=pid, blueprint_sha256=binding.get('blueprint_sha256', 'a' * 64)),
        requirements_refs=[
            dict(requirement_id=rid, requirements_sha256=binding.get('requirement_sha256', 'b'*64))
            for rid in requirements
        ],
        argument_node_ids=list(claims), source_refs=list(sources), depends_on=list(depends_on),
        reviewed_version=value(state)['units'][uid]['generation'] + 1,
    ) | extra


def annotate(state, uid, **attrs):
    memo = annotation(state, uid, **attrs)
    return change(state, 'annotate', unit_id=uid, annotation=memo)


def diagnostic_codes(rows):
    return {row['code'] for row in rows}


class AnnotationTests(unittest.TestCase):
    def setUp(self):
        self.state = s.new_state(['p1', 'p2'], units=[
            unit('definition', 'LATE is the effect among compliers.', separator=' '),
            unit('estimate', 'The IV estimate is −0.12 among compliers.',
                 separator=' ', claims=['n1'], sources=['s1']),
            unit('se', 'The clustered standard error is 0.04.', claims=['n2'], sources=['s2']),
            unit('policy', 'The estimate does not identify effects among always-takers.'),
        ], order={'p1':['definition', 'estimate', 'se'], 'p2':['policy']})

    def test_context_roles_and_provenance_are_versioned(self):
        previous = self.state
        state = annotate(previous, 'definition')
        state = annotate(state, 'estimate', relation='addition', predecessor='definition',
                         roles=('estimate','interpretation'), claims=('n1',), sources=('s1',),
                         estimate=dict(result_id='iv-result-1', target='compliers', unit='percentage points'),
                         techniques=('bound_interpretation',))
        record = value(state)['units']['estimate']
        self.assertEqual(record['generation'], 2)
        self.assertEqual(record['annotation']['roles'], ['estimate','interpretation'])
        self.assertEqual(record['annotation']['estimate']['target'], 'compliers')
        self.assertTrue(record['annotation']['context_sha256'])
        self.assertNotIn('annotation', value(previous)['units']['estimate'])
        self.assertEqual(s.compose(state, 'p1')['text'], s.compose(previous, 'p1')['text'])

        # The interpretation tag is a judgment rather than a scientific verdict.
        self.assertNotIn('unknown-technique', diagnostic_codes(s.function_diagnostics(state,'p1')))
        corrected = annotate(state, 'estimate', relation='explanation', predecessor='definition',
                            roles=('interpretation',), claims=('n1',), sources=('s1',))
        self.assertEqual(value(corrected)['units']['estimate']['annotation']['roles'], ['interpretation'])
        self.assertEqual(value(state)['units']['estimate']['annotation']['roles'], ['estimate','interpretation'])
        self.assertEqual(s.state_hash(corrected), s.validate_state(corrected))

    def test_project_terms_and_open_technique_warning(self):
        entry = dict(category='role', definition='Checks whether a welfare comparison uses identical weights.',
                     origin_kind='project', source_ref='research protocol §4', reviewed_version='protocol-v1')
        defaults = s.vocabulary_snapshot()
        self.assertIn('paragraph_start', defaults['relation'])
        for role in ('question', 'assumption', 'definition', 'identification', 'mechanism',
                     'evidence', 'estimate', 'interpretation', 'comparison', 'implication'):
            self.assertIn(role, defaults['role'])
        for entries in defaults.values():
            for descriptor in entries.values():
                self.assertTrue(all(descriptor.get(key) for key in
                                    ('definition','origin_kind','source_ref','reviewed_version')))
        state = change(self.state, 'register-vocabulary', entries={'project:welfare_weights':entry})
        self.assertEqual(s.vocabulary_snapshot(state)['role']['project:welfare_weights'], entry)
        self.assertNotIn('project:welfare_weights', s.vocabulary_snapshot(state, revision=1)['role'])
        state = annotate(state, 'definition', roles=('project:welfare_weights','definition','assumption'),
                         techniques=('novel-technique',))
        codes = diagnostic_codes(s.function_diagnostics(state,'p1'))
        self.assertIn('multiple-roles', codes)
        self.assertIn('unknown-technique', codes)
        self.assertEqual(s.validate_state(state), s.state_hash(state))
        missing_provenance = {k:v for k,v in entry.items() if k != 'reviewed_version'}
        for term, invalid in [('definition', entry), ('project:undocumented',missing_provenance),
                              ('project:badkind',{**entry,'origin_kind':'anonymous'})]:
            with self.subTest(term=term), self.assertRaises(ValueError):
                change(state, 'register-vocabulary', entries={term:invalid})

    def test_closed_vocabulary_types_context_and_estimate(self):
        state = annotate(self.state,'definition')
        base = annotation(state, 'estimate', predecessor='definition', relation='addition',
                          roles=('estimate',), claims=('n1',), sources=('s1',),
                          estimate=dict(result_id='iv-result-1', target='compliers', unit='percentage points'))
        for patch_data in (
            {'relation':'made-up'}, {'roles':'estimate'}, {'roles':['estimated-result']},
            {'importance':'optional'}, {'label_status':'probably'},
            {'techniques':'explicit_relation'}, {'reviewed_version':0}, {'reason':''},
            {'predecessor_id':'se'}, {'predecessor_id':'policy'},
            {'paragraph_ref':dict(paragraph_id='p2',blueprint_sha256='a'*64)},
            {'estimate':{'target':'compliers','unit':'percentage points'}}, {'estimate':None},
            {'additional_not_a_tag':True},
        ):
            with self.subTest(patch=patch_data), self.assertRaises(ValueError):
                change(state, 'annotate', unit_id='estimate', annotation={**base,**patch_data})
        # A genuinely unknown role can be recorded rather than forced into an inaccurate label.
        state = annotate(state, 'policy', pid='p2', roles=(), relation=None, label_status='unknown')
        self.assertEqual(value(state)['units']['policy']['annotation']['roles'], [])
        self.assertTrue(s.validate_state(state))

    def test_old_annotation_becomes_stale_when_predecessor_moves(self):
        state = annotate(self.state,'definition')
        state = annotate(state, 'estimate', relation='addition', predecessor='definition',
                         roles=('interpretation',), claims=('n1',), sources=('s1',))
        moved = change(state, 'move', unit_id='definition', parent_id='p2', after_id=None)
        self.assertIn('stale-annotation', diagnostic_codes(s.function_diagnostics(moved,'p1')))
        self.assertEqual(s.compose(moved,'p1',revision=3),s.compose(state,'p1'))
        tampered = copy.deepcopy(state)
        tampered['history'][-1]['value']['units']['estimate']['annotation']['reason'] = 'Change after adoption'
        with self.assertRaises(ValueError):
            s.validate_state(tampered)

    def test_annotation_through_run_rejects_contract_mismatch(self):
        run=imported_run()
        state=run.state['sentence_annotations']
        uid=sentence_units(run,'p1')[0]['unit_id']
        binding=run.contract_binding('p1')
        memo=annotation(state,uid,roles=('interpretation',),requirements=('estimate',),
                        claims=('n1',),sources=('s1',),binding=binding)
        for override in (
            {'requirements_refs':[{'requirement_id':'not-adopted','requirements_sha256':binding['requirement_sha256']}]},
            {'requirements_refs':[{'requirement_id':'estimate','requirements_sha256':'0'*64}]},
            {'paragraph_ref':{'paragraph_id':'p1','blueprint_sha256':'0'*64}},
            {'source_refs':['s-unknown']},
            {'argument_node_ids':['missing-node']},
        ):
            with self.subTest(override=override), self.assertRaises(ValueError):
                run.apply_unit_change(dict(op='annotate',unit_id=uid,annotation={**memo,**override}),
                                      expected_sha256=s.state_hash(state))
            self.assertEqual(run.state['sentence_annotations'],state)
        run.apply_unit_change(dict(op='annotate',unit_id=uid,annotation=memo),
                              expected_sha256=s.state_hash(state))
        self.assertEqual(value(run.state['sentence_annotations'])['units'][uid]['annotation']['requirements_refs'],
                         memo['requirements_refs'])

    def test_annotation_schema_accepts_versioned_state(self):
        import jsonschema
        schema=json.loads(Path(p.__file__).with_name('paragraph.schema.json').read_text())
        jsonschema.Draft202012Validator.check_schema(schema)
        validator=jsonschema.Draft202012Validator({**schema,'$ref':'#/$defs/SentenceAnnotations'})
        state=annotate(self.state,'definition')
        validator.validate(state)
        invalid=copy.deepcopy(state)
        invalid['history'][-1]['value']['units']['definition']['annotation']['importance']='ancillary'
        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_saved_result_identity_unit_and_target_match_composition_sources(self):
        run=create_run()
        bp=run.state['blueprint']
        sources=copy.deepcopy(run.state['sources'])
        sources['s1']['research_result']={
            'result_id':'iv',
            'definitions':{'population':'compliers'},
            'statistics':{'iv.coef':{'value':-0.12,'unit':'percentage points'},
                          'iv.cse':{'value':0.04,'unit':'percentage points'}}}
        sources['s1']['display_item']={'id':'tab-iv','result_ids':['iv']}
        base=s.new_state(['p1'],units=[
            unit('effect','The IV estimate is −0.12 percentage points.', claims=['n1'],sources=['s1']),
            unit('table','| LATE | −0.12 |',kind='table',attrs={'exhibit_id':'tab-iv','saved_result_id':'iv'})],
            order={'p1':['effect','table']})
        binding=run.contract_binding('p1')
        est=dict(result_id='iv',target='compliers',unit='percentage points',statistic_id='iv.coef',value=-0.12)
        for override in ({'result_id':'missing'},{'target':'all residents'},{'unit':'percent'},
                         {'statistic_id':'iv.other'},{'value':0.12}):
            with self.subTest(override=override):
                state=annotate(base,'effect',roles=('estimate',),requirements=('estimate',),
                               claims=('n1',),sources=('s1',),binding=binding,estimate={**est,**override})
                with self.assertRaises(ValueError):
                    s.validate_annotation_context(value(state),bp,sources,bindings={'p1':binding})
        state=annotate(base,'effect',roles=('estimate',),requirements=('estimate',),
                       claims=('n1',),sources=('s1',),binding=binding,estimate=est)
        self.assertIn('effect',s.validate_annotation_context(value(state),bp,sources,bindings={'p1':binding}))
        table=dict(kind='table',reader_gain='Report the adopted IV estimate.',claim_ids=['n1'],
                   source_refs=['s1'],importance='core',depends_on=[],label_status='adopted',
                   reason='Table carries the result from the coefficient registry.',reviewed_version=2,
                   result_ref='iv',exhibit_ref='tab-iv')
        with self.assertRaises(ValueError):
            change(state,'annotate',unit_id='table',annotation={**table,'exhibit_ref':'other-table'})
        good=change(state,'annotate',unit_id='table',annotation=table)
        self.assertIn('table',s.validate_annotation_context(value(good),bp,sources,bindings={'p1':binding}))


class CoreViewTests(unittest.TestCase):
    def setUp(self):
        state = s.new_state(['p1'], units=[
            unit('assumption','The instrument is independent of potential outcomes.',separator=' '),
            unit('scope','The estimate applies to compliers only.',separator=' '),
            unit('estimate','The IV estimate is −0.12.',separator=' ',claims=['n1'],sources=['s1']),
            unit('precision','Its clustered standard error is 0.04.',separator=' ',claims=['n2'],sources=['s2']),
            unit('institution','The eligibility cutoff is specified in Article 4.',separator=' '),
            unit('eq','Market clearing holds at the estimated prices.',separator=' '),
            unit('aside','We use the same font in both regressions.'),
        ],order={'p1':['assumption','scope','estimate','precision','institution','eq','aside']})
        state = annotate(state,'assumption',roles=('identification',),importance='supporting',
                         necessity=['identification'])
        state = annotate(state,'scope',relation='sequence',predecessor='assumption',roles=('definition',),
                         importance='supporting',necessity=['population'])
        state = annotate(state,'estimate',relation='inference',predecessor='scope',roles=('estimate',),
                          claims=('n1',),sources=('s1',),depends_on=('assumption','scope'),
                          estimate=dict(result_id='iv',target='compliers',unit='percentage points'))
        state = annotate(state,'precision',relation='addition',predecessor='estimate',roles=('evidence',),
                         importance='supporting',claims=('n2',),sources=('s2',),necessity=['uncertainty'])
        state = annotate(state,'institution',relation='addition',predecessor='precision',roles=('evidence',),
                         importance='supporting',necessity=['institution'])
        state = annotate(state,'eq',relation='addition',predecessor='institution',roles=('assumption',),
                         importance='supporting',necessity=['equilibrium'])
        self.state = annotate(state,'aside',relation='addition',predecessor='eq',roles=('comparison',),
                              importance='supporting',label_status='adopted')

    def test_identification_population_uncertainty_institutions_and_equilibrium_kept(self):
        run=create_run()
        graph=run.state['blueprint']['argument_structure']
        spec=run.state['paragraphs']['p1']['spec']
        view=s.core_view(self.state,'p1',graph=graph,spec=spec)
        self.assertEqual(view['retained_unit_ids'], ['assumption','scope','estimate','precision','institution','eq'])
        self.assertEqual(view['omitted_unit_ids'], ['aside'])
        self.assertNotIn('same font',view['text'])
        for quote in ('independent of potential outcomes','compliers only','−0.12','0.04','Article 4','Market clearing'):
            self.assertIn(quote,view['text'])
        self.assertEqual(view['core_count'],1)
        self.assertEqual(view['supporting_count'],6)
        # Projection is read-only; original text and support stay available.
        self.assertIn('same font',s.compose(self.state,'p1')['text'])
        self.assertEqual(s.validate_state(self.state),s.state_hash(self.state))

    def test_no_core_and_support_heavy_are_candidates_not_failures(self):
        state=s.new_state(['p1'],units=[
            unit('heading','## 推定結果',kind='heading',attrs={'level':2}),
            unit('description','We compare employment and wage outcomes.'),
        ],order={'p1':['heading','description']})
        state=annotate(state,'description',roles=('comparison',),importance='supporting')
        view=s.core_view(state,'p1')
        self.assertTrue(view['diagnostics'])
        self.assertEqual(view['core_count'],0)
        self.assertEqual(s.validate_state(state),s.state_hash(state))

    def test_element_intent_and_exhibit_links(self):
        state=s.new_state(['p1'],units=[
            unit('table','| LATE | −0.12 |',kind='table',attrs={'exhibit_id':'tab-late','saved_result_id':'iv-result'}),
            unit('eq',r'$Y(1)-Y(0)$',kind='display-math',attrs={'body':'Y(1)-Y(0)'}),
        ],order={'p1':['table','eq']})
        table=dict(kind='table',reader_gain='Read the saved estimate for compliers.',
                   claim_ids=[],source_refs=[],importance='core',depends_on=[],
                   label_status='adopted',reason='Approved table and result correspondence.',
                   reviewed_version=2,result_ref='iv-result',exhibit_ref='tab-late')
        with self.assertRaises(ValueError):
            change(state,'annotate',unit_id='table',annotation={**table,'kind':'figure'})
        state=change(state,'annotate',unit_id='table',annotation=table)
        equation=dict(kind='display-math',reader_gain='Define the treatment-effect contrast.',
                      claim_ids=[],source_refs=[],importance='supporting',depends_on=[],
                      label_status='proposed',reason='Reader needs the potential outcomes definition.',
                      reviewed_version=2,necessity=['identification'])
        state=change(state,'annotate',unit_id='eq',annotation=equation)
        self.assertIn('Y(1)-Y(0)',s.core_view(state,'p1')['text'])
        self.assertEqual(s.validate_state(state),s.state_hash(state))


def annotate_run(run, pid, uid, **labels):
    state=run.state['sentence_annotations']
    memo=annotation(state,uid,pid=pid,binding=run.contract_binding(pid),**labels)
    run.apply_unit_change(dict(op='annotate',unit_id=uid,annotation=memo),
                          expected_sha256=s.state_hash(state))


def option(replacement, *, claims=(), sources=(), changed=False):
    return dict(replacement=replacement, reason='Preserve the adopted estimand and qualifications.',
                preservation=dict(claim_ids=list(claims), source_refs=list(sources), meaning_changed=changed))


def proposal(candidate, options):
    return dict(diagnosis_id=candidate['diagnosis_id'], options=options, recommended_index=0,
                recommendation_reason='This formulation presents the same result before the interpretation.')


class WritingDiagnosisTests(unittest.TestCase):
    def setUp(self):
        self.original={
            'p1': '# Estimated effects\r\n\r\nThe IV estimate is −0.12 for compliers in 2018–2020. '
                  '📈 The treatment coefficient is $\\beta=-0.12$.',
            'p2': 'The clustered standard error is 0.04. The policy interpretation is local.'
        }
        self.run=imported_run(self.original)
        self.ids={}
        for pid in self.original:
            for sentence in sentence_units(self.run,pid):
                text=sentence['text']
                if text.startswith('The IV estimate'):
                    self.ids['estimate']=sentence['unit_id']
                elif text.startswith('The clustered standard error'):
                    self.ids['precision']=sentence['unit_id']
        self.run.apply_unit_change(dict(op='update',unit_id=self.ids['estimate'],
                                        patch=dict(claim_ids=['n1'],source_refs=['s1'])),
                                   expected_sha256=s.state_hash(self.run.state['sentence_annotations']))
        annotate_run(self.run,'p1',self.ids['estimate'],roles=('interpretation','comparison','evidence'),
                     requirements=('estimate',),claims=('n1',),sources=('s1',))
        # Leave the precision requirement unassigned; the diagnostic is not a scientific rejection.

    def test_freeze_uses_the_shared_source_candidates_and_exact_spans(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=slop.resolve(Path(tmp))
            with patch.object(p._prose_io(),'review_report', wraps=p._prose_io().review_report) as scanner:
                record=self.run.freeze_writing_diagnosis(project=project,genre='paper')
            self.assertEqual(scanner.call_count,1)
        text=record['input']['text']
        self.assertEqual(text,'\n\n'.join(self.original.values()))
        spans={r['unit_id']:r for r in record['input']['spans']}
        for d in record['candidates']:
            self.assertEqual(d['target']['quote'],text[d['target']['start']:d['target']['end']])
            self.assertTrue(d['diagnosis_sha256'])
            for ref in d['unit_refs']:
                self.assertEqual(ref['generation'],spans[ref['unit_id']]['generation'])
        self.assertTrue(record['prose_report']['candidates'])
        emoji=[hit for hit in record['prose_report']['candidates'] if hit['rule_id']=='emoji_prohibited']
        self.assertEqual(len(emoji),1)
        hit=emoji[0]
        self.assertEqual(text[hit['raw_start']:hit['raw_end']], '📈')
        self.assertTrue(any(d['target']['start']<=hit['raw_start']<d['target']['end'] for d in record['candidates']))
        protected=record['prose_report']['excluded']['protected_ranges']
        self.assertTrue(any('$\\beta=-0.12$' in text[row['raw_start']:row['raw_end']] for row in protected))
        self.assertTrue(self.run.writing_diagnosis_current(record))

    def test_bad_quote_and_corrupt_diagnosis_are_rejected(self):
        text='\n\n'.join(self.original.values())
        finding=dict(kind='intent-realization',
                     target=span(text,'compliers in 2018–2020'),
                     reason='The population must remain in the same sentence.',
                     evidence={'unit_id':self.ids['estimate']})
        broken=copy.deepcopy(finding)
        broken['target']['quote']='all workers'
        with self.assertRaises(ValueError):
            self.run.freeze_writing_diagnosis(assessments=[broken])
        record=self.run.freeze_writing_diagnosis()
        tampered=copy.deepcopy(record)
        tampered['input']['text']=text.replace('compliers','all workers')
        self.assertFalse(self.run.writing_diagnosis_current(tampered))

    def test_diagnosis_frozen_before_proposal_and_staleness(self):
        record=self.run.freeze_writing_diagnosis()
        before=copy.deepcopy(record)
        candidate=next(d for d in record['candidates'] if d['unit_refs'] and
                       any(ref['unit_id']==self.ids['estimate'] for ref in d['unit_refs']))
        p1=self.run.compose_units('p1')['text']
        opts=[option(None, claims=('n1',),sources=('s1',)),
              option(None, claims=('n1',),sources=('s1',))]
        opts[1]['reason']='Retain the estimate and move its interpretation to the next sentence.'
        good=proposal(candidate,opts)
        out=self.run.record_writing_proposals(record['sha256'],[good])
        self.assertEqual(out['diagnosis_sha256'],record['sha256'])
        self.assertEqual(before,record)
        self.assertEqual(p1,self.run.compose_units('p1')['text'])
        with self.assertRaises(ValueError):
            self.run.record_writing_proposals('f'*64,[good])
        for malformed in (
            {**good,'diagnosis_id':'not-a-diagnosis'},
            {**good,'options':[]},
            {**good,'options':opts*2},
            {**good,'recommended_index':2},
            {**good,'recommendation_reason':''},
            {**good,'options':[option(None,claims=('n1',),sources=('s1',),changed=True)]},
        ):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                self.run.record_writing_proposals(record['sha256'],[malformed])
        with tempfile.TemporaryDirectory() as tmp:
            state_path=Path(tmp)/'review.json'
            self.run.save(state_path)
            restored=p.ParagraphRun.load(state_path,resume=False)
            self.assertTrue(restored.writing_diagnosis_current(record))
            uid=self.ids['estimate']
            annotate_run(restored,'p1',uid,roles=('interpretation',),requirements=('estimate',),
                         claims=('n1',),sources=('s1',))
            self.assertFalse(restored.writing_diagnosis_current(record))
            with self.assertRaises(ValueError):
                restored.record_writing_proposals(record['sha256'],[good])
            self.assertEqual(restored.compose_units('p1')['text'],p1)

    def test_proposals_cannot_change_evidence_scope_conditions_or_protected_math(self):
        p1='Under the independence assumption, the association is described by $\\beta=-0.12$.'
        run=imported_run({'p1':p1,'p2':'The clustered standard error is 0.04.'})
        target=span(p1)
        assessment=dict(kind='primary-role', target=target, reason='Explain the association before its notation.',
                        evidence={'interpretation':'Association, not identified causal effect.'})
        diagnosis=run.freeze_writing_diagnosis(['p1'],assessments=[assessment])
        candidate=next(d for d in diagnosis['candidates'] if d['kind']=='primary-role')
        bad_replacements=[
            p1.replace('association','causal effect'),
            p1.replace('Under the independence assumption, the association','The association'),
            p1.replace('$\\beta=-0.12$', '−0.12'),
            p1.replace('-0.12','-0.14'),
        ]
        for replacement in bad_replacements:
            with self.subTest(replacement=replacement),self.assertRaises(ValueError):
                run.record_writing_proposals(diagnosis['sha256'],[proposal(candidate,[option(replacement)])])
        revised='Under the independence assumption, $\\beta=-0.12$ describes the association.'
        result=run.record_writing_proposals(diagnosis['sha256'],[proposal(candidate,[option(revised)])])
        self.assertEqual(result['proposals'][0]['options'][0]['replacement'],revised)
        self.assertEqual(run.compose_units('p1')['text'],p1)


    def test_w1_scope_and_related_unit_generations_are_preserved(self):
        run=imported_run()
        p1=run.compose_units('p1')['text']
        p2=run.compose_units('p2')['text']
        full=p1+'\n\n'+p2
        assessment=dict(kind='intent-realization',target=span(full,p1),
                        reason='Retain the identified local population and corresponding uncertainty.',
                        evidence={'related_targets':[span(full,p2)]})
        diagnosis=run.freeze_writing_diagnosis(assessments=[assessment])
        candidate=next(d for d in diagnosis['candidates'] if d['kind']=='intent-realization')
        self.assertEqual(candidate['evidence']['related_targets'][0]['quote'],p2)
        self.assertEqual(candidate['evidence']['related_unit_refs'],[
            {'unit_id':row['unit_id'],'generation':row['generation']}
            for row in diagnosis['input']['spans'] if row['paragraph_id']=='p2' and row['kind']=='sentence'])
        for replacement in (p1.replace('compliers','all residents'),
                            p1.replace(' for compliers','')):
            with self.subTest(replacement=replacement),self.assertRaises(ValueError):
                run.record_writing_proposals(diagnosis['sha256'],[proposal(candidate,[option(replacement)])])
        safe=p1.replace('The IV estimate is','Our IV estimate is')
        result=run.record_writing_proposals(diagnosis['sha256'],[proposal(candidate,[option(safe)])])
        self.assertEqual(result['proposals'][0]['options'][0]['replacement'],safe)
        invalid=copy.deepcopy(assessment)
        invalid['evidence']['related_targets'][0]['quote']='The standard error is 0.02.'
        with self.assertRaises(ValueError):
            run.freeze_writing_diagnosis(assessments=[invalid])

    def test_heading_alternatives_and_indivisible_condition_exception(self):
        text='\n\n'.join(self.original.values())
        heading=span(text,'# Estimated effects')
        formula=span(text,'$\\beta=-0.12$')
        diagnoses=self.run.freeze_writing_diagnosis(assessments=[
            dict(kind='heading',target=heading,reason='State the estimand in the title.',
                 evidence={'core_claim':'The result identifies compliers only.'}),
            dict(kind='role-overload',target=formula,reason='The result and its notation must stay together.',
                 evidence={'exception_reason':'The equation represents an indivisible result.'})])
        h=next(d for d in diagnoses['candidates'] if d['kind']=='heading' and d['target']==heading)
        f=next(d for d in diagnoses['candidates'] if d['kind']=='role-overload' and d['target']==formula)
        opts=[option('# Local treatment effect'),option('# IV estimate for compliers')]
        with self.assertRaises(ValueError):
            self.run.record_writing_proposals(diagnoses['sha256'],[proposal(h,opts[:1])])
        with self.assertRaises(ValueError):
            self.run.record_writing_proposals(diagnoses['sha256'],[proposal(f,[option(formula['quote'])])])
        result=self.run.record_writing_proposals(diagnoses['sha256'],[
            proposal(h,opts), proposal(f,[option(None)])])
        self.assertEqual(len(result['proposals']),2)

    def test_semantic_coverage_and_reverse_outline(self):
        record=self.run.freeze_writing_diagnosis(genre='paper')
        kinds={d['kind'] for d in record['candidates']}
        self.assertIn('requirement-coverage', kinds)
        self.assertIn('argument-coverage', kinds)
        self.assertIn('connection', kinds)
        self.assertIn('heading', kinds)
        self.assertTrue({'multiple-roles','role-overload'} & kinds)

    def test_core_cli_projects_a_saved_state_without_editing_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path=Path(tmp)/'review.json'
            self.run.save(state_path)
            before=state_path.read_bytes()
            result=subprocess.run([sys.executable,str(Path(p.__file__)),'core-view',
                                   '--state',str(state_path),'--paragraph-id','p1'],
                                  capture_output=True,text=True,check=True)
            projection=json.loads(result.stdout)
            self.assertEqual(projection,self.run.core_reading_view(['p1']))
            self.assertEqual(state_path.read_bytes(),before)

    def test_reverse_outline_reuses_argument_owner_and_validates_quotes(self):
        class OutlineHost(Host):
            def __call__(self, task):
                self.last=task['operation']
                self.assertion=task['payload']['manuscript']
                paragraphs=task['payload']['manuscript']
                output=dict(paragraphs=[
                    dict(paragraph_id=row['paragraph_id'],section_id=row['section_id'],
                         central_claim='Identify the local effect or report its uncertainty.',
                         role='evidence',text_spans=[span(row['text'])]) for row in paragraphs
                ],sections=[dict(section_id='results',claim='Report estimates and standard errors.',
                                 paragraph_ids=[row['paragraph_id'] for row in paragraphs])],
                    central_question='What does the reform estimate establish?',
                    central_answer='A local effect with sampling uncertainty.')
                return observed(self,task,output)
        host=OutlineHost()
        record=self.run.freeze_writing_diagnosis(host=host,observe=host.observe)
        self.assertEqual(host.last,'argument.reverse')
        self.assertEqual(record['reverse_outline']['manuscript'],host.assertion)
        self.assertEqual(record['paragraph_reviews']['p1']['reverse_outline']['text_spans'][0]['quote'],
                         self.original['p1'])
        forged=copy.deepcopy(record['reverse_outline'])
        forged['paragraphs'][0]['text_spans'][0]['quote']='The upper confidence bound is below zero.'
        with self.assertRaises(ValueError):
            self.run.freeze_writing_diagnosis(outline=forged)

    def test_repeated_paragraph_reports_candidate_not_automatic_deletion(self):
        paragraph='The reform increased employment among eligible firms.'
        run=imported_run({'p1':paragraph,'p2':paragraph})
        record=run.freeze_writing_diagnosis()
        candidates=[d for d in record['candidates'] if d['kind']=='repetition']
        self.assertEqual(len(candidates),1)
        self.assertEqual(candidates[0]['target']['quote'],paragraph)
        self.assertEqual(candidates[0]['evidence']['earlier']['quote'],paragraph)
        self.assertEqual(run.compose_units('p2')['text'],paragraph)


def observed(host, task, output):
    eid=str(len(host.events)+1)
    original=json.dumps(output,ensure_ascii=False)
    returned=dict(worker_id='reviewer',event_id=eid,input_sha256=task['input_sha256'],
                  return_text=original,turn_ref='turn-'+eid)
    host.events[eid]=dict(returned,return_sha256=p.sha(original),status='completed',
                          execution_kind='single-agent-sequential')
    return returned


class LocalDetailedReviewTests(unittest.TestCase):
    def _reviewed_run(self):
        run=imported_run()
        calls=[]
        class ReviewHost(Host):
            def __call__(self,task):
                op=task['operation']
                if op=='writing:paragraph-review':
                    calls.append(op)
                    payload=task['payload']
                    self.diagnosis_only=payload.get('diagnosis_only')
                    result=dict(paragraph_id='p1',text_sha256=payload['text_sha256'],
                                spec_sha256=p.content_hash(payload['specification']),binding=payload['binding'],
                                assessment='Clarify the sample while preserving the estimate.',
                                findings=[dict(problem='Define the compliers.',
                                               span=span(payload['text'],'compliers'))])
                    return observed(self,task,result)
                if op=='writing:paragraph-repair-options':
                    calls.append(op)
                    diagnosis=task['payload']['diagnosis']
                    # The diagnosis must already be in the run's immutable record,
                    # not generated concurrently with the repair options.
                    self.persisted=diagnosis in run.state['writing_review']['diagnoses']
                    candidate=next(row for row in diagnosis['candidates'] if row['kind']=='local-finding')
                    return observed(self,task,dict(diagnosis_sha256=diagnosis['sha256'],
                                                   proposals=[proposal(candidate,[option(None)])]))
                return super().__call__(task)
        host=ReviewHost()
        run.write(host,host.observe)
        result=run.review('p1',host,host.observe)
        return run,host,calls,result

    def test_review_fixes_diagnoses_before_collecting_repair_options(self):
        run,host,calls,result=self._reviewed_run()
        self.assertEqual(calls,['writing:paragraph-review','writing:paragraph-repair-options'])
        self.assertTrue(host.diagnosis_only)
        self.assertTrue(host.persisted)
        self.assertFalse(result['result']['passed'])
        self.assertEqual(len(run.state['writing_review']['diagnoses']),1)
        self.assertEqual(len(run.state['writing_review']['proposals']),1)
        self.assertEqual(run.state['paragraphs']['p1']['text'],run.compose_units('p1')['text'])


    def test_detailed_review_reloads_and_rejects_tampered_proposal_receipt_or_ledger(self):
        run,_,_,result=self._reviewed_run()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json'
            run.save(path)
            loaded=p.ParagraphRun.load(path,resume=False)
            self.assertEqual(loaded.state['writing_review'],run.state['writing_review'])
            self.assertEqual(loaded.state['paragraphs']['p1']['review'],result)
            original=json.loads(path.read_text(encoding='utf-8'))
            for variant in ('receipt-return','proposal-reference','rehashed-ledger','missing-ledger'):
                corrupted=copy.deepcopy(original)
                state=corrupted['state']
                review=state['paragraphs']['p1']['review']['result']
                ledger=state['writing_review']['proposals'][0]
                if variant=='receipt-return':
                    receipt=review['proposal_execution']
                    receipt['return_text']=json.dumps({'proposals':[]})
                elif variant=='proposal-reference':
                    review['proposals_sha256']='0'*64
                elif variant=='rehashed-ledger':
                    ledger['proposals'][0]['recommendation_reason']='Different conclusion after review.'
                    ledger['sha256']=p.content_hash({k:v for k,v in ledger.items() if k!='sha256'})
                    review['proposals_sha256']=ledger['sha256']
                else:
                    state.pop('writing_review')
                # Even when the outer checkpoint hash is recomputed, the frozen
                # record must match the separately observed proposal execution.
                corrupted['sha256']=p.content_hash(state)
                forged=Path(tmp)/(variant+'.json')
                forged.write_bytes(p.canonical(corrupted))
                with self.subTest(variant=variant),self.assertRaises(ValueError):
                    p.ParagraphRun.load(forged,resume=False)


if __name__ == '__main__':
    unittest.main()
