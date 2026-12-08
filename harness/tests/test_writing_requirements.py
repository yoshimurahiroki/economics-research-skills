"""Economic writing contract and manuscript lifecycle regression tests."""
import copy
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paragraph as p


def evidence_fixture():
    claims = [
        'The IV estimate is −0.12 for compliers in 2018–2020.',
        'The clustered standard error is 0.04.',
    ]
    question = 'What does the reform estimate establish?'
    answer = 'The reform lowered the outcome among compliers, with sampling uncertainty.'
    sources = p.normalize_sources({f's{i}': {'text': claim} for i, claim in enumerate(claims, 1)})
    nodes = []
    for i, claim in enumerate(claims, 1):
        sid = f's{i}'
        nodes.append(dict(node_id=f'n{i}', parent_id='root', child_ids=[], claim=claim,
                          question=f'What does result {i} show?', next_questions=[], logical_role='evidence',
                          inference_form='atomic', abstraction_level=1, scope={},
                          source_refs=[dict(source_id=sid, source_sha256=sources[sid]['sha256'],
                                            start=0, end=len(claim), quote=claim)],
                          section_id='results', paragraph_ids=[f'p{i}'], reasoning='Report the saved result.',
                          order=dict(basis='inference', position=i, rationale='Estimate then uncertainty')))
    children = ['n1', 'n2']
    root = dict(node_id='root', parent_id=None, child_ids=children, claim=answer,
                question=question, next_questions=[dict(question=question, answered_by=children)],
                logical_role='conclusion', inference_form='inductive', abstraction_level=0, scope={},
                source_refs=[], section_id='results', paragraph_ids=[], reasoning='Compare estimate and standard error.',
                order=dict(basis='inference', position=3, rationale='Interpret both results'),
                integration=dict(member_ids=children, common_property='IV results', meaning=answer, conclusion=answer))
    graph = dict(schema_version=1, version='a1', central_question=question, central_answer=answer,
                 root_ids=['root'], nodes=[root, *nodes], groups=[
                     dict(group_id='results', parent_id='root', member_ids=children, classification_basis='IV results',
                          logical_role='evidence', inference_form='inductive',
                          order=dict(basis='inference', rationale='Estimate then precision', ordered_ids=children))],
                 dependencies=[], source_ids=list(sources), source_manifest={k: v['sha256'] for k,v in sources.items()})
    brief = dict(original_request='Report the IV estimate and its precision.', authority='Write from saved results.',
                 purpose='Explain the economic estimate.', reader='Economists',
                 audience_context={
                     'venue': dict(value='Economics conference', provenance='explicit', source_ref='request'),
                     'channels': dict(value=['conference program', 'working paper'], provenance='explicit', source_ref='request'),
                     'audience_range': dict(value=['researchers', 'policy staff'], provenance='inferred', source_ref='venue'),
                     'knowledge_baseline': dict(value='econometrics', provenance='inferred', source_ref='reader'),
                     'relationship': dict(value=None, provenance='unknown', source_ref=None)},
                 credited_author='Researcher A', authorized_voice='Report only approved results.',
                 writer_id='editor', send_authority='No submission authorized', experience_source_ids=[],
                 scope_items=[dict(scope_id='late', estimand='LATE', population='compliers', period='2018–2020',
                                   non_scope=['all residents'], explanation_needed=True,
                                   explanation_reason='The policy reader might mistake LATE for ATE.')],
                 evidence_constraints=['The IV design identifies compliers only.'],
                 outlet_constraints=['Maximum 10 pages'], private_notes=['Unconfirmed robustness check'],
                 requirements=[
                     dict(item_id='estimate', text=claims[0], kind='content', provenance='source', source_ref='s1',
                          reader_gain='Understand the identified local treatment effect.', scope_ids=['late']),
                     dict(item_id='precision', text=claims[1], kind='content', provenance='source', source_ref='s2',
                          reader_gain='Understand the sampling uncertainty.'),
                     dict(item_id='page-limit', text='Ten pages', kind='noncontent', provenance='user',
                          source_ref='request', reader_gain='Meet the submission limit.')])
    policy = p._argument_io().policy
    blueprint = dict(schema_version=1, version='d1', purpose=brief['purpose'], reader=brief['reader'],
                     central_question=question, central_answer=answer, contribution='Identify the local effect.',
                     completion_conditions=['Preserve the estimate, population and precision.'], argument_structure=graph,
                     sections=[dict(section_id='results', role='estimate', claim=answer)], paragraphs=[],
                     definitions={}, quantities={}, conditions={}, writing_rules=[], prohibited_rules=[])
    specs = []
    for i, node in enumerate(nodes,1):
        pid, sid = f'p{i}',f's{i}'
        scope = dict(included=['compliers'], excluded=['all residents'] if i == 1 else [],
                     content_change_authority='Preserve estimates.')
        blueprint['paragraphs'].append(dict(paragraph_id=pid, section_id='results', central_proposition=node['claim'],
                                            role='evidence', depends_on=[], source_ids=[sid], scope=scope,
                                            requirement_ids=['estimate' if i == 1 else 'precision'],
                                            scope_ids=['late'] if i == 1 else [],
                                            predecessor_relation='State estimate' if i == 1 else 'Report standard error',
                                            audience_fields=['knowledge_baseline'] if i == 1 else [],
                                            **({'audience_explanation_reason':'Define compliers for policy readers.'} if i == 1 else {})))
        spec = dict(paragraph_id=pid, section_id='results', blueprint_version='d1',
                    role=dict(purpose='Report result', contribution_to_global_argument='Identify effect or precision'),
                    central_proposition=dict(claim=node['claim'], logical_status='saved result'),
                    required_content=[dict(proposition_id=node['node_id'], exact_content=node['claim'], source_id=sid,
                                           evidence_type='estimate', required_reasoning='Preserve estimate and scope',
                                           source_location=dict(start=0, end=len(node['claim']), quote=node['claim']))],
                    logical_structure=dict(opening='', development='', mechanism='', implication=''),
                    relationships=dict(preceding_paragraph=None, inherited_information='', following_paragraph=None,
                                       information_to_pass_forward=''),
                    terminology=dict(adopted_definitions={}, fixed_quantities={}, required_terms=[]),
                    scope=scope,
                    writing=dict(language='en', profile='academic', paragraph_rules=[], prohibited_functions=[],
                                 instruction_packet=policy.PRIMARY_EXPRESSION_RULE + ' ' + policy.PRIMARY_STYLE_RULE,
                                 source_references=[sid]),
                    completion=dict(mandatory_claims=[node['node_id']], evidence_correspondence='', logical_coherence='',
                                    prose_compliance=''))
        spec.update(p._argument_io().paragraph_argument(graph, node['node_id']))
        specs.append(spec)
    blueprint['scope_note_paragraph_ids'] = {'late': ['p1']}
    rules = dict(policy_id='test', texts={key:'Read the adopted policy.' for key in ('CORE','PROSE','econ-writing','prose-guide')},
                 dictionary={'rules':[{'id':'test-rule'}]}, profile='academic')
    return brief, blueprint, specs, sources, rules


class Host:
    """Deterministic sequential host adapter using the ordinary observed-return path."""
    def __init__(self, blueprint=None, specs=None):
        self.events = {}
        self.blueprint, self.specs = blueprint, specs

    def observe(self, event_id):
        return self.events[event_id]

    def __call__(self, task):
        payload = task['payload']
        op = task['operation']
        if op == 'writing:architect':
            result = {'blueprint': self.blueprint}
        elif op == 'writing:specify':
            result = {'specifications': self.specs}
        elif op == 'writing:paragraph':
            result = {'paragraph_id': payload['specification']['paragraph_id'],
                      'text': payload['specification']['central_proposition']['claim'], 'binding': payload['binding']}
        elif op == 'writing:manuscript-integrate':
            result = {'paragraphs': payload['paragraphs'], 'text':'\n\n'.join(payload['paragraphs'].values()),
                      'paragraph_hashes': payload['paragraph_hashes'], 'findings': []}
        else:
            raise AssertionError(op)
        original = json.dumps(result, ensure_ascii=False)
        eid = str(len(self.events)+1)
        returned = {'worker_id': 'writer', 'event_id': eid, 'input_sha256': task['input_sha256'],
                    'return_text': original, 'turn_ref': 'turn-'+eid}
        self.events[eid] = {**returned, 'return_sha256': p.sha(original), 'status':'completed',
                            'execution_kind':'single-agent-sequential'}
        return returned


def create_run(*, run_id='iv-reform', legacy=False, operation='econ-writing:compose'):
    brief, bp, specs, sources, rules = evidence_fixture()
    if legacy:
        bp.pop('scope_note_paragraph_ids')
        for para in bp['paragraphs']:
            for key in ('requirement_ids','scope_ids','predecessor_relation','audience_fields','audience_explanation_reason'):
                para.pop(key, None)
    else:
        bp['requirements'] = p.seal_requirements(brief, sources)
    args = {}
    if operation == 'econ-writing:revise':
        args.update(original_paragraphs={'p1':specs[0]['central_proposition']['claim'],
                                         'p2':specs[1]['central_proposition']['claim']}, editable_ids=['p1'])
    return p.ParagraphRun.create(run_id=run_id, request=brief['original_request'], authority=brief['authority'],
                                 author_id='editor', operation=operation, blueprint=bp, specifications=specs,
                                 sources=sources, rules=rules, **args)


class WritingRequirementsTests(unittest.TestCase):
    def test_legacy_and_architect_flow(self):
        legacy = create_run(legacy=True)
        self.assertNotIn('requirements', legacy.state['blueprint'])
        old_host = Host()
        legacy.write(old_host, old_host.observe)
        legacy.integrate_manuscript(old_host, old_host.observe)
        self.assertTrue(p.validate_packet(legacy.packet(), legacy.state['manuscript']['text'])['valid'])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'legacy.json'
            legacy.save(path)
            self.assertEqual(p.ParagraphRun.load(path).state['run_id'], legacy.state['run_id'])
        brief, bp, specs, sources, rules = evidence_fixture()
        host = Host(bp, specs)
        result = p.generate_blueprint(brief, sources, rules, host, host.observe, author_id='editor')
        sealed = result['blueprint']
        self.assertEqual(sealed['requirements']['value'], brief)
        self.assertEqual(p.generate_specifications(sealed, sources, rules, host, host.observe,
                         request=brief['original_request'], authority=brief['authority'], brief=brief)['specifications'], specs)

    def test_audience_author_and_inferred_operations(self):
        run = create_run()
        requirements = run.state['blueprint']['requirements']
        options = [{'label':'Researcher','operations':[]}, {'label':'Policy staff','operations':['explain LATE']}]
        result = p.audience_review(requirements, alternatives=options, explanation_reasons=['Define compliers'])
        self.assertEqual(result['question'], options)
        self.assertEqual(result['explanation_reasons'], ['Define compliers'])
        self.assertFalse(result['allow_source_explanation'])
        self.assertFalse(result['allow_explanation_split'])
        self.assertEqual(result['credited_author'], 'Researcher A')
        self.assertEqual(result['writer_id'], 'editor')
        self.assertEqual(result['send_authority'], 'No submission authorized')
        self.assertEqual(result['audience_id'], run.contract_binding('p1')['audience']['audience_id'])
        self.assertEqual(p.audience_review(requirements, alternatives=options, interactive=False)['question'], [])
        self.assertEqual(p.audience_review(requirements, alternatives=options, asked=True)['question'], [])
        self.assertEqual(p.audience_review(requirements, alternatives=options[:1])['question'], [])
        brief = copy.deepcopy(requirements['value'])
        brief['audience_context']['knowledge_baseline'] = dict(value='first-year graduate student', provenance='explicit', source_ref='request')
        explicit = p.audience_review(p.seal_requirements(brief))
        self.assertTrue(explicit['allow_source_explanation'])
        self.assertEqual(explicit['beginner_order'], ['definition','budget_constraint','choice','equilibrium'])
        brief['experience_source_ids'] = ['invented-experience']
        with self.assertRaisesRegex(p.ParagraphError, 'experience source'):
            p.seal_requirements(brief, run.state['sources'])

    def test_scope_and_noncontent_coverage(self):
        run = create_run()
        bp = copy.deepcopy(run.state['blueprint'])
        coverage = p.requirement_coverage(bp)
        self.assertEqual(coverage['requirement_paragraph_ids']['estimate'], ['p1'])
        self.assertEqual(coverage['noncontent_requirements'], ['page-limit'])
        self.assertEqual(p.check_outlet(bp['requirements'])['unmet'], ['Maximum 10 pages','page-limit'])
        self.assertEqual(p.check_outlet(bp['requirements'], satisfied=['Maximum 10 pages','page-limit'])['unmet'], [])
        self.assertNotIn('Unconfirmed robustness check', p.check_outlet(bp['requirements'])['constraints'])
        brief = copy.deepcopy(bp['requirements']['value'])
        brief['requirements'][0]['source_ref'] = 'Maximum 10 pages'
        with self.assertRaisesRegex(p.ParagraphError,'source not admitted'):
            p.seal_requirements(brief, run.state['sources'])
        missing = copy.deepcopy(bp)
        missing['paragraphs'][0]['requirement_ids'] = []
        self.assertEqual(p.requirement_coverage(missing)['missing_content_requirements'], ['estimate'])
        self.assertEqual(p.requirement_coverage(missing)['orphan_paragraphs'], ['p1'])
        with self.assertRaisesRegex(p.ParagraphError, 'missing_content_requirements'):
            p.seal_blueprint(missing, run.state['sources'])
        missing = copy.deepcopy(bp)
        missing['scope_note_paragraph_ids'] = {}
        with self.assertRaisesRegex(p.ParagraphError, 'scope_conflicts'):
            p.seal_blueprint(missing, run.state['sources'])
        conflicting = copy.deepcopy(run.state['paragraphs']['p1']['spec'])
        conflicting['scope']['included'] = ['all residents']
        with self.assertRaisesRegex(p.ParagraphError, 'excluded population'):
            p.validate_specification(conflicting, bp, run.state['sources'])
        missing = copy.deepcopy(run.state['paragraphs']['p1']['spec'])
        missing['scope']['excluded'] = []
        with self.assertRaisesRegex(p.ParagraphError, 'scope boundary'):
            p.validate_specification(missing, bp, run.state['sources'])

    def test_selective_revision_and_old_binding(self):
        run = create_run()
        host = Host()
        run.write(host, host.observe)
        old = {pid: run.contract_binding(pid) for pid in ('p1','p2')}
        bp = copy.deepcopy(run.state['blueprint'])
        brief = copy.deepcopy(bp['requirements']['value'])
        brief['audience_context']['knowledge_baseline'] = dict(value='policy analyst', provenance='explicit', source_ref='request')
        bp['version'] = 'd2'
        specs = [dict(row['spec'], blueprint_version='d2') for row in run.state['paragraphs'].values()]
        result = run.update_requirements(brief, bp, specs, summary='Explain LATE to policy staff',
                                         reason='Reader choice changed.', unit_bindings={'u1':old['p1'],'u2':old['p2']})
        self.assertEqual(result['affected_paragraph_ids'], ['p1'])
        self.assertEqual(result['affected_unit_ids'], ['u1'])
        self.assertFalse(result['research_reassessment'])
        self.assertFalse(run.binding_status('p1', old['p1'])['current'])
        self.assertTrue(run.binding_status('p1', old['p1'])['known_version'])
        self.assertTrue(run.binding_status('p2', old['p2'])['current'])
        self.assertTrue(run._current_draft('p2'))
        forged = copy.deepcopy(old['p2'])
        forged['audience']['sha256'] = 'f'*64
        self.assertFalse(run.binding_status('p2', forged)['current'])
        self.assertFalse(run.binding_status('p2', forged)['known_version'])
        self.assertEqual(run.state['design_history'][0]['blueprint']['requirements']['revision'], 1)
        self.assertEqual(run.state['blueprint']['requirements']['revision'], 2)
        run.write(host, host.observe)
        run.integrate_manuscript(host, host.observe)
        packet = run.packet(compact=True)
        self.assertTrue(p.validate_packet(packet, run.state['manuscript']['text'])['valid'])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'state.json'
            run.save(path)
            loaded = p.ParagraphRun.load(path, resume=False)
            self.assertTrue(loaded.binding_status('p2', old['p2'])['current'])

    def test_schema_and_immutable_history(self):
        import jsonschema
        from referencing import Registry, Resource
        schema = json.loads(Path(p.__file__).with_suffix('.schema.json').read_text())
        jsonschema.Draft202012Validator.check_schema(schema)
        run = create_run()
        spec = copy.deepcopy(run.state['paragraphs']['p1']['spec'])
        del spec['logical_structure']
        run.update_specification(spec)
        host = Host()
        run.write(host, host.observe)
        run.integrate_manuscript(host, host.observe)
        run.update_metadata({'title':'Local treatment effects'})
        run.record_manuscript(run.state['manuscript']['text'].encode(),task_id='reform')
        packet = run.packet(compact=False)
        argument_schema = json.loads(Path(p.__file__).with_name('argument.schema.json').read_text())
        registry = Registry().with_resource(argument_schema['$id'], Resource.from_contents(argument_schema))
        validator = jsonschema.Draft202012Validator({**schema, '$ref':'#/$defs/ParagraphPacket'}, registry=registry)
        errors = list(validator.iter_errors(packet))
        def leaf_errors(rows):
            return [(list(e.absolute_path), e.message[:200]) for e in rows if not e.context] + [
                item for e in rows if e.context for item in leaf_errors(e.context)]
        self.assertFalse(errors, leaf_errors(errors))
        self.assertTrue(p.validate_packet(packet, run.state['manuscript']['text'])['valid'])
        compact = run.packet(compact=True)
        self.assertFalse(list(validator.iter_errors(compact)))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'state.json'
            run.update_metadata({'title':'Treatment effects'},summary='Shorten title',reason='Submission format')
            run.save(path)
            original = path.read_bytes()
            run.state['metadata_versions'][1] = p._versioned({'title':'Rewritten history'},2,summary='Change',reason='Change')
            # A fresh checksum must not authorize overwrite of a previously saved version.
            with self.assertRaisesRegex(p.ParagraphError,'immutable history overwritten'):
                run.save(path)
            self.assertEqual(path.read_bytes(), original)

    def test_scientific_requirement_reopens_research(self):
        run = create_run()
        bp = copy.deepcopy(run.state['blueprint'])
        brief = copy.deepcopy(bp['requirements']['value'])
        brief['requirements'][0]['text'] += ' Include the adopted instrument assumptions.'
        bp['version']='d2'
        specs=[dict(row['spec'], blueprint_version='d2') for row in run.state['paragraphs'].values()]
        result=run.update_requirements(brief,bp,specs,summary='Identify the required assumptions',reason='Evidence needed for LATE')
        self.assertTrue(result['research_reassessment'])
        self.assertEqual(result['changed_requirement_ids'], ['estimate'])
        self.assertEqual(result['affected_paragraph_ids'], ['p1'])
        with self.assertRaisesRegex(p.ParagraphError, 'revision'):
            run.update_blueprint({**bp,'version':'d3','requirements':p.seal_requirements(brief, run.state['sources'])},
                                 [dict(spec, blueprint_version='d3') for spec in specs],
                                 summary='Change',reason='Change')

    def test_metadata_independent_blind_projection(self):
        run = create_run()
        raw='推定値は−0.12。'.encode()
        identity=run.record_manuscript(raw,task_id='reform')
        first=run.update_metadata({'title':'Local treatment effects','jel':['C26'],'authors':['Researcher A'],
                                   'acknowledgments':'Thanks to colleagues','disclosure':'Researcher A data',
                                   'preregistration':'Author profile','visibility':'blind-review'})
        self.assertEqual(run.document_identity(),identity)
        self.assertEqual(run.submission_metadata(),{'title':'Local treatment effects','jel':['C26'],'visibility':'blind-review'})
        self.assertIn('authors',run.submission_metadata(blind=False))
        with self.assertRaisesRegex(p.ParagraphError,'summary and reason'):
            run.update_metadata({'title':'New title'})
        second=run.update_metadata({'title':'IV evidence'},summary='Shorten title',reason='Submission requirements')
        self.assertNotEqual(first['sha256'],second['sha256'])
        self.assertEqual(run.submission_metadata(revision=1)['title'],'Local treatment effects')

    def test_hashes_semantics_and_retained_author(self):
        raw='推定値は−0.12。\r\n標準誤差は0.04。\r\n'.encode()
        lf=raw.replace(b'\r\n',b'\n')
        self.assertEqual(p.manuscript_hashes(raw)['body_sha256'],p.manuscript_hashes(lf)['body_sha256'])
        self.assertNotEqual(p.manuscript_hashes(raw)['bytes_sha256'],p.manuscript_hashes(lf)['bytes_sha256'])
        self.assertNotEqual(p.manuscript_hashes(raw)['eol_sha256'],p.manuscript_hashes(lf)['eol_sha256'])
        self.assertNotEqual(p.manuscript_hashes(raw)['body_sha256'],p.manuscript_hashes(lf.replace('−'.encode(),b'-'))['body_sha256'])
        run=create_run(operation='econ-writing:revise')
        self.assertEqual(run.state['paragraphs']['p2']['writer']['credited_author'],'Researcher A')
        first=run.record_manuscript(raw,task_id='reform')
        second=run.record_manuscript(lf,task_id='reform',parent_sha256=first['revision_sha256'],summary='Use LF',reason='Submission format')
        self.assertEqual(second['revision'],2)
        self.assertEqual(run.document_identity(1),first)
        with self.assertRaisesRegex(p.ParagraphError,'research series'):
            run.record_manuscript(raw,task_id='another')
        with self.assertRaisesRegex(p.ParagraphError,'parent'):
            run.record_manuscript(raw,task_id='reform',parent_sha256=first['revision_sha256'],summary='Change',reason='Change')


class DocumentRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        # Fixtures use an isolated Git repository only to reproduce the existing ignore rule.
        subprocess.run(['git','init','-q',str(self.root)],check=True)
        (self.root/'.gitignore').write_text('/work/\n')
        (self.root/'paper.md').write_text('推定値は−0.12。\n',encoding='utf-8')
        (self.root/'other.md').write_bytes((self.root/'paper.md').read_bytes())

    def test_registration_rename_unregister(self):
        run=create_run()
        first=p.register_document(self.root,'paper.md',run,task_id='reform',document_id='reform-paper')
        self.assertEqual(first,p.register_document(self.root,'paper.md',create_run(),task_id='reform'))
        ref=p.document_catalog_reference(self.root,'reform-paper')
        self.assertEqual(ref['kind'],'writing-record')
        self.assertTrue((self.root/ref['path']).is_file())
        with self.assertRaisesRegex(p.ParagraphError,'another research series'):
            p.register_document(self.root,'other.md',create_run(run_id='other'),task_id='other',document_id='reform-paper')
        moved=self.root/'renamed.md'
        (self.root/'paper.md').rename(moved)
        with self.assertRaisesRegex(p.ParagraphError,'current index entry'):
            p.register_document(self.root,'renamed.md',run,task_id='reform',document_id='reform-paper')
        second=p.register_document(self.root,'renamed.md',run,task_id='reform',document_id='reform-paper',expected=first)
        self.assertEqual(second['revision'],1)
        self.assertEqual(second['relative_path'],'renamed.md')
        with self.assertRaisesRegex(p.ParagraphError,'changed since read'):
            p.unregister_document(self.root,'reform-paper',expected=first)
        p.unregister_document(self.root,'reform-paper',expected=second)
        self.assertEqual(p.list_documents(self.root),[])
        self.assertTrue(moved.is_file())
        saved=p.ParagraphRun.load(self.root/ref['path'],resume=False)
        self.assertEqual(saved.document_identity()['revision'],1)

    def test_concurrent_registration_and_state_cas(self):
        def register(i):
            return p.register_document(self.root,['paper.md','other.md'][i],create_run(run_id=f'run-{i}'),
                                       task_id=f'task-{i}',document_id=f'doc-{i}')
        with ThreadPoolExecutor(max_workers=2) as executor:
            entries=list(executor.map(register,[0,1]))
        self.assertEqual(len(p.list_documents(self.root)),2)
        self.assertEqual(entries[0]['manuscript_sha256'],entries[1]['manuscript_sha256'])
        self.assertNotEqual(entries[0]['document_id'],entries[1]['document_id'])
        path=self.root/p.document_catalog_reference(self.root,'doc-0')['path']
        a,b=(p.ParagraphRun.load(path,resume=False) for _ in range(2))
        a.update_metadata({'title':'IV regressions'})
        a.save(path)
        b.update_metadata({'title':'Robustness checks'})
        with self.assertRaisesRegex(p.ParagraphError,'stale overwrite'):
            b.save(path)
        self.assertEqual(p.ParagraphRun.load(path,resume=False).submission_metadata()['title'],'IV regressions')

    def test_corruption_and_failed_index_replace_keep_old_version(self):
        run=create_run()
        entry=p.register_document(self.root,'paper.md',run,task_id='reform',document_id='doc')
        path=self.root/p.document_catalog_reference(self.root,'doc')['path']
        old=path.read_bytes()
        updated=p.ParagraphRun.load(path,resume=False)
        updated.update_metadata({'title':'IV estimate'})
        with patch.object(p.os,'replace',side_effect=OSError('interrupted replace')):
            with self.assertRaises(OSError):
                updated.save(path)
        self.assertEqual(path.read_bytes(),old)
        (self.root/'paper.md').write_text('推定値は−0.12。標準誤差は0.04。')
        with patch.object(p,'_write_document_index',side_effect=OSError('interrupted index')):
            with self.assertRaises(OSError):
                p.register_document(self.root,'paper.md',run,task_id='reform',document_id='doc',
                                    expected=entry,summary='Add precision',reason='Report standard error')
        self.assertEqual(p.list_documents(self.root),[entry])
        self.assertEqual(p.open_document(self.root,'doc').document_identity(1)['manuscript_sha256'],entry['manuscript_sha256'])
        repaired=p.register_document(self.root,'paper.md',run,task_id='reform',document_id='doc',
                                    expected=entry,summary='Add precision',reason='Report standard error')
        self.assertEqual(repaired['revision'],2)
        index=self.root/p.WRITING_INDEX
        before=index.read_bytes()
        index.write_text('{}')
        with self.assertRaisesRegex(p.ParagraphError,'index checksum'):
            p.register_document(self.root,'other.md',create_run(run_id='new'),task_id='other')
        self.assertEqual(index.read_text(),'{}')
        index.write_bytes(before)
        self.assertEqual(p.list_documents(self.root),[repaired])

    def test_private_path_and_draft(self):
        run=create_run()
        with self.assertRaisesRegex(ValueError,'repository-relative'):
            p.register_document(self.root,'../outside.md',run,task_id='reform')
        (self.root/'.gitignore').write_text('')
        with self.assertRaisesRegex(p.ParagraphError,'not git-ignored'):
            p.register_document(self.root,'paper.md',run,task_id='reform')
        self.assertFalse((self.root/p.WRITING_INDEX).exists())
        original=(self.root/'paper.md').read_bytes()
        draft=p.save_draft(self.root,'paper.md','政策効果の推定値は−0.12。'.encode(),2)
        self.assertEqual(draft['relative_path'],'paper-draft-r2.md')
        self.assertEqual((self.root/'paper.md').read_bytes(),original)
        with self.assertRaises(FileExistsError):
            p.save_draft(self.root,'paper.md',original,2)
        with self.assertRaisesRegex(p.ParagraphError,'original version'):
            p.save_draft(self.root,'paper.md',original,2,edit_target='paper.md',expected_bytes_sha256='bad')
        p.save_draft(self.root,'paper.md',b'IV estimate: -0.12',2,edit_target='paper.md',expected_bytes_sha256=p.sha(original))
        self.assertEqual((self.root/'paper.md').read_bytes(),b'IV estimate: -0.12')


if __name__=='__main__':
    unittest.main()
