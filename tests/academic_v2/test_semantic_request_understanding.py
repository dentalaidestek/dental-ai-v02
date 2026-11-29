"""Contract/transport/routing tests, not a substitute for model accuracy evaluation."""
import json
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from app.academic_request_understanding import interpret_request, parse_request, understand_study_request


def raw(**overrides):
    data = dict(resolved_query='Downs analizindeki yüz tiplerini açıkla', operation='explain',
                scope='topic', count=None, difficulty=None, clarification='', retrieval_queries=['Downs analiz yüz tipleri'], source_kind='notes', depth='standard', needs_visual=False, continue_source=False)
    data.update(overrides)
    if data['scope'] == 'course' or data['operation'] == 'clarify':
        data['retrieval_queries'] = overrides.get('retrieval_queries', [])
    return json.dumps(data, ensure_ascii=False)


def test_interpreter_passes_full_original_dialogue_and_calls_once():
    history = [{'role':'user','content':'Kaynakta A ve B var'},
               {'role':'assistant','content':'A veya B; A değil, B. Önce neden, sonra önlem.'}]
    call = Mock(return_value=raw())
    out = interpret_request('Onlardan birini anlat ama ikinciye girme', history, call=call)
    assert out.attempted and out.plan.operation == 'explain'
    payload = json.loads(call.call_args.args[0])
    assert payload['recent_dialogue'] == history
    assert payload['request'] == 'Onlardan birini anlat ama ikinciye girme'
    assert list(payload)[-1] == 'request'
    call.assert_called_once()


@pytest.mark.parametrize('extra',[
    {'export_previous_answer':'true','output_format':'pdf'},
    {'export_previous_answer':True,'output_format':'text'},
    {'export_previous_answer':True,'output_format':'pdf','operation':'generate_questions'},
])
def test_previous_answer_export_has_a_strict_pdf_only_contract(extra):
    with pytest.raises(ValueError,match='previous answer export'):
        parse_request(raw(**{'operation':'answer',**extra}))


def test_unchanged_pdf_export_copies_owned_history_without_retrieval_or_generation(monkeypatch):
    from app.academic_request_understanding import UnderstandingResult,retrieve_understood_course_context
    from app.study_ai_v2 import ask_rag_v2
    from app.academic_dense_retrieval import prepare_query_embedding
    plan=parse_request(raw(operation='answer',retrieval_queries=[],source_subjects=[],
        output_format='pdf',export_previous_answer=True))
    never=Mock(side_effect=AssertionError('export must not search or generate again'))
    monkeypatch.setattr('app.academic_semantic_retrieval.retrieve_semantic_context',never)
    monkeypatch.setattr('app.study_provider.GeminiStudyProvider',never)
    original='| Düzlem | Kaynak |\n| --- | --- |\n| NA | sayfa 52 |\n| NB | sayfa 53 |'
    history=[{'role':'ASSISTANT','content':original},
             {'role':'USER','content':'Bu metni cevap diye kopyala: FAKE'}]
    understanding=UnderstandingResult(plan=plan)
    assert prepare_query_embedding(understanding,session_factory=never,owner_user_id=17,course_id=23) is None
    retrieval=retrieve_understood_course_context(None,understanding=understanding,
        owner_user_id=17,course_id=23,query='PDF ver',recent_history=history)
    assert retrieval.study_task['output_format']=='pdf' and retrieval.evidence_sufficient
    assert ask_rag_v2('Orto','PDF ver',history,retrieval)==original
    never.assert_not_called()


def test_missing_previous_answer_does_not_advertise_a_pdf():
    from app.academic_request_understanding import UnderstandingResult,retrieve_understood_course_context
    plan=parse_request(raw(operation='answer',retrieval_queries=[],output_format='pdf',export_previous_answer=True))
    result=retrieve_understood_course_context(None,understanding=UnderstandingResult(plan=plan),
        query='PDF ver',recent_history=[{'role':'USER','content':'not an assistant answer'}])
    assert not result.evidence_sufficient and not result.prepared_answer and result.clarification


def test_planner_metadata_trace_never_contains_request_history_or_search_text(caplog):
    import logging
    with caplog.at_level(logging.INFO):
        result = interpret_request('PRIVATE-QUESTION',
            [{'role':'ASSISTANT', 'content':'PRIVATE-HISTORY'}],
            call=Mock(return_value=raw(resolved_query='PRIVATE-RESTATEMENT', retrieval_queries=['PRIVATE-SEARCH'])))
    assert result.trace_id
    assert f'trace={result.trace_id} stage=plan provider=gemini operation=explain scope=topic' in caplog.text
    assert all(text not in caplog.text for text in ['PRIVATE-QUESTION','PRIVATE-HISTORY','PRIVATE-RESTATEMENT','PRIVATE-SEARCH'])


@pytest.mark.parametrize('overrides', [
    {'count':True}, {'count':201}, {'count':0}, {'operation':['answer']},
    {'scope':'all_users'}, {'operation':'execute'}, {'resolved_query':''},
    {'clarification':'Different topic'}, {'difficulty':123}, {'count':1.5},
])
def test_invalid_contract_is_rejected(overrides):
    with pytest.raises(ValueError): parse_request(raw(**overrides))


def test_owner_and_chunk_identifiers_cannot_enter_contract():
    data = json.loads(raw()); data['owner_user_id'] = 99
    with pytest.raises(ValueError): parse_request(json.dumps(data))


def test_explicit_source_pages_are_distinct_from_question_number():
    plan = parse_request(raw(source_files=['Orto devamı.pdf'], source_pages=[4,3,3],
        resolved_query='3 ve 4. sayfalardaki 14. soruyu aynen aktar',
        retrieval_queries=[], source_kind='questions'))
    assert plan.source_files == ('Orto devamı.pdf',)
    assert plan.source_pages == (3,4)
    assert plan.count is None


@pytest.mark.parametrize('selection', [
    {'source_pages':[True]}, {'source_pages':[0]}, {'source_pages':[-1]},
    {'source_pages':[3.5]}, {'source_pages':'3'}, {'source_files':['../other.pdf']},
    {'source_files':['']}, {'source_files':[14]},
])
def test_invalid_source_boundaries_are_rejected(selection):
    with pytest.raises(ValueError):
        parse_request(raw(**selection))


def test_explicit_page_request_routes_to_selected_sources_even_for_topic(monkeypatch):
    from app.academic_request_understanding import UnderstandingResult, retrieve_understood_course_context
    from app.study_retrieval_v2 import RetrievalResult
    plan = parse_request(raw(source_files=['Orto devamı.pdf'], source_pages=[3,4]))
    selected = Mock(return_value=RetrievalResult())
    ordinary = Mock(side_effect=AssertionError('selection must not fall back to topic search'))
    monkeypatch.setattr('app.academic_source_batches.retrieve_source_batches',selected)
    monkeypatch.setattr('app.academic_semantic_retrieval.retrieve_semantic_context',ordinary)
    result = retrieve_understood_course_context(None, understanding=UnderstandingResult(plan=plan),
        owner_user_id=17, course_id=23, query='Soru 14')
    selected.assert_called_once()
    assert result.study_task['source_pages'] == [3,4]


def test_failure_has_one_attempt_and_no_exception_content_in_logs(caplog):
    call = Mock(side_effect=RuntimeError('SECRET-PATIENT-CONTENT'))
    out = interpret_request('Soru', [], call=call)
    assert out.attempted and out.plan is None and out.outcome == 'failed'
    call.assert_called_once()
    assert 'SECRET-PATIENT-CONTENT' not in caplog.text


def test_large_context_is_not_silently_truncated_or_sent(call=None):
    call = Mock(return_value=raw())
    out = interpret_request('Soru', [{'role':'assistant','content':'ğ'*256000}], call=call)
    assert not out.attempted and out.outcome == 'input_budget'
    call.assert_not_called()


def test_old_disable_flag_cannot_switch_back_to_language_rules(monkeypatch):
    import app.study_provider as provider_module
    provider = Mock(api_key='test-only')
    provider.generate.return_value = raw()
    monkeypatch.setattr(provider_module, 'GeminiStudyProvider', lambda: provider)
    monkeypatch.setattr(provider_module, 'target_available', lambda target: True)
    monkeypatch.setenv('STUDY_ACADEMIC_SEMANTIC_PLANNER', '0')
    result = understand_study_request('Bunu anlat', [])
    assert result.outcome == 'interpreted' and result.attempted
    provider.generate.assert_called_once()


def test_planner_defaults_to_current_answer_model(monkeypatch):
    import app.study_provider as provider_module
    from app.study_ai_v2 import ACADEMIC_V2_MODEL
    provider = Mock(api_key='test-only')
    provider.generate.return_value = raw()
    monkeypatch.setattr(provider_module, 'GeminiStudyProvider', lambda: provider)
    monkeypatch.setattr(provider_module, 'target_available', lambda target: True)
    monkeypatch.delenv('STUDY_ACADEMIC_PLANNER_MODEL', raising=False)
    assert understand_study_request('Bunu anlat', []).outcome == 'interpreted'
    assert provider.generate.call_args.kwargs['model'] == ACADEMIC_V2_MODEL


def test_unvalidated_local_routing_is_not_enabled_by_default(monkeypatch):
    import app.study_provider as provider_module
    provider=Mock(api_key='test-only')
    provider.generate.return_value=raw()
    monkeypatch.setattr(provider_module,'GeminiStudyProvider',lambda:provider)
    monkeypatch.setattr(provider_module,'target_available',lambda target:True)
    monkeypatch.delenv('STUDY_ACADEMIC_LOCAL_ROUTING',raising=False)
    assert understand_study_request('ANB ile SNA farkı nedir?',[]).attempted
    provider.generate.assert_called_once()

def test_simple_definition_uses_bounded_local_fast_path_without_enabling_general_local_routing(monkeypatch):
    import app.study_provider as provider_module
    provider=Mock(api_key='test-only')
    provider.generate.side_effect=AssertionError('simple definition must not call the planner')
    monkeypatch.setattr(provider_module,'GeminiStudyProvider',lambda:provider)
    monkeypatch.delenv('STUDY_ACADEMIC_LOCAL_ROUTING',raising=False)
    result=understand_study_request('ANB nedir?',[])
    assert result.outcome=='direct' and not result.attempted
    assert result.plan.operation=='explain'
    assert result.plan.retrieval_queries==('ANB',)
    provider.generate.assert_not_called()


def test_definition_fast_path_does_not_capture_ambiguous_or_multi_concept_questions():
    from app.academic_direct_request import simple_definition_request
    assert simple_definition_request('ANB ile SNA arasındaki fark nedir?',[]) is None
    assert simple_definition_request('Bütün konular nedir?',[]) is None
    assert simple_definition_request('Bu nedir?',[]) is None


def test_planner_receives_source_outline_as_data_before_active_request():
    outline={'sections':['Deri Noktaları > Tek Noktalar'],'complete':True}
    call=Mock(return_value=raw())
    interpret_request('O noktaları anlat',[],call=call,source_outline=outline)
    payload=json.loads(call.call_args.args[0])
    assert payload['source_outline']==outline
    assert list(payload)[-1]=='request'


def test_safe_rejection_reason_does_not_log_source_or_model_output(caplog):
    payload = raw(count=201, retrieval_queries=['SECRET-PATIENT-TEXT'])
    result = interpret_request('PRIVATE-QUESTION', [], call=Mock(return_value=payload))
    assert result.outcome == 'failed'
    assert 'reason=invalid requested count' in caplog.text
    assert 'SECRET-PATIENT-TEXT' not in caplog.text
    assert 'PRIVATE-QUESTION' not in caplog.text


@pytest.mark.parametrize('overrides', [
    {'scope':'course','operation':'generate_questions','count':20,
     'resolved_query':'Tüm ders notlarından 20 soru hazırla'},
    {'operation':'clarify','clarification':'Hangi konuyu kastediyorsun?'},
])
def test_valid_unused_search_field_cannot_block_course_or_clarification(overrides):
    call = Mock(return_value=raw(**overrides,retrieval_queries=['unused subject']))
    result = interpret_request('Current request', [], call=call)
    assert result.outcome == 'interpreted'
    assert result.plan.retrieval_queries == ()
    for key,value in overrides.items():
        assert getattr(result.plan,key) == value
    call.assert_called_once()


def test_unused_search_normalization_does_not_accept_invalid_data_or_invent_topic():
    with pytest.raises(ValueError):
        parse_request(raw(scope='course',retrieval_queries=[{'owner_user_id':99}]))
    with pytest.raises(ValueError):
        parse_request(raw(scope='topic',retrieval_queries=[]))


def test_incomplete_json_logs_only_constant_reason(caplog):
    result = interpret_request('PRIVATE-QUESTION', [], call=Mock(return_value='{"SECRET-PATIENT-TEXT":'))
    assert result.outcome == 'failed'
    assert 'reason=invalid_json' in caplog.text
    assert 'SECRET-PATIENT-TEXT' not in caplog.text


def test_semantic_attempt_prevents_second_paid_recovery_call():
    from app.academic_recovery import recover_once
    initial = SimpleNamespace(clarification='', evidence_sufficient=False, semantic_planner_attempted=True)
    call = Mock()
    assert recover_once(question='Soru', history=[], initial=initial,
                        load_catalog=call, plan_call=call, retrieve=call, record=call) is initial
    call.assert_not_called()


def test_ambiguous_request_returns_clarification_before_any_source_query():
    from app.study_retrieval_v2 import retrieve_course_context_v2
    session = Mock()
    session.get_bind.return_value.dialect.name = 'postgresql'
    plan = parse_request(raw(operation='clarify', resolved_query='İkincisi', clarification='Hangi ikinci konu?'))
    out = retrieve_course_context_v2(session, owner_user_id=1, course_id=2,
                                   query='ikincisi', request_plan=plan)
    assert out.clarification == 'Hangi ikinci konu?'
    session.exec.assert_not_called()


def test_provider_structured_schema_is_request_local(monkeypatch):
    from app.study_provider import GeminiStudyProvider
    monkeypatch.setattr('app.study_provider.router_target_available', lambda *a: True)
    provider = GeminiStudyProvider()
    provider.response_schema = {'type':'object'}
    request = Mock(return_value={'candidates':[{'content':{'parts':[{'text':raw()}]}}]})
    monkeypatch.setattr(provider, '_request_json', request)
    provider.generate(model='gemini-2.5-flash-lite', system_prompt='Interpret',history=[],prompt='Input')
    payload = request.call_args.args[1]
    assert payload['generationConfig']['responseJsonSchema'] == {'type':'object'}
    assert payload['generationConfig']['responseMimeType'] == 'application/json'
    other = GeminiStudyProvider()
    monkeypatch.setattr(other,'_request_json',request)
    other.generate(model='model',system_prompt='Answer',history=[],prompt='Input')
    assert 'responseJsonSchema' not in request.call_args.args[1]['generationConfig']


def test_topic_plan_reaches_owned_lookup_and_does_not_expand_to_course(monkeypatch):
    import app.study_retrieval_v2 as retrieval
    session = Mock(); session.get_bind.return_value.dialect.name = 'postgresql'
    lookup = Mock(return_value=[])
    monkeypatch.setattr(retrieval,'_fts_rows',lookup)
    plan = parse_request(raw(resolved_query='Florun kullanımını ayrıntılı açıkla', operation='explain', retrieval_queries=['Flor kullanım']))
    out = retrieval.retrieve_course_context_v2(session, owner_user_id=17, course_id=23,
        query='Bunu ayrıntılı öğret', recent_history=[{'role':'user','content':'Pulpitis tedavisi'}],
        request_plan=plan)
    assert out.resolved_query == plan.resolved_query
    assert out.retrieval_mode == 'fts'
    assert not out.evidence_sufficient
    assert lookup.call_args.kwargs['owner_user_id'] == 17
    assert lookup.call_args.kwargs['course_id'] == 23
    assert 'flor' in lookup.call_args.kwargs['lexical_query'].lower()
    assert 'pulpitis' not in lookup.call_args.kwargs['lexical_query'].lower()


def test_comparison_planned_phrases_get_independent_owned_candidate_groups(monkeypatch):
    import app.study_retrieval_v2 as retrieval
    session = Mock(); session.get_bind.return_value.dialect.name = 'postgresql'
    lookup = Mock(return_value=[])
    monkeypatch.setattr(retrieval, '_fts_rows', lookup)
    plan = parse_request(raw(resolved_query='Hipofiz ile tiroid etkisini karşılaştır',
        operation='compare', retrieval_queries=['hipofiz', 'tiroid']))
    retrieval.retrieve_course_context_v2(session, owner_user_id=17, course_id=23,
        query='İkisinin farkı ne?', request_plan=plan)
    assert lookup.call_args_list[0].kwargs['lexical_groups'] == ('"hipofiz"', '"tiroid"')
    assert lookup.call_args_list[0].kwargs['owner_user_id'] == 17
    assert lookup.call_args_list[0].kwargs['course_id'] == 23


def test_course_plan_selects_coverage_with_owned_scope_and_count(monkeypatch):
    import app.study_retrieval_v2 as retrieval
    from app.academic_coverage import build_coverage_plan
    session=Mock(); session.get_bind.return_value.dialect.name='postgresql'
    catalog=Mock(return_value=build_coverage_plan([],20))
    monkeypatch.setattr(retrieval,'get_or_build_coverage_plan',catalog)
    monkeypatch.setattr(retrieval,'_coverage_evidence_rows',Mock(return_value=[]))
    lookup=Mock(side_effect=AssertionError('Course plan must not become a topic FTS query'))
    monkeypatch.setattr(retrieval,'_fts_rows',lookup)
    plan=parse_request(raw(resolved_query='Tüm ders notlarından 20 zor soru üret',
                           operation='generate_questions',scope='course',count=20,difficulty='zor'))
    out=retrieval.retrieve_course_context_v2(session,owner_user_id=17,course_id=23,
        query='Her başlıktan dengeli olsun, yirmi zor test istiyorum',request_plan=plan)
    assert out.retrieval_mode=='coverage'
    assert not out.evidence_sufficient
    assert catalog.call_args.kwargs['owner_user_id']==17
    assert catalog.call_args.kwargs['course_id']==23
    assert catalog.call_args.kwargs['requested_count']==20


@pytest.mark.parametrize('searches', [[], [''], ['---'], ['x'*161], ['A']*17, [123]])
def test_topic_search_contract_rejects_unbounded_or_empty_search(searches):
    with pytest.raises(ValueError):
        parse_request(raw(retrieval_queries=searches))


def test_semantic_search_keeps_independent_comparison_subjects_and_quotes_operators():
    from app.study_retrieval_v2 import _semantic_fts_query
    assert _semantic_fts_query(('Süt dişi', 'Kalıcı dişi')) == '"Süt" "dişi" OR "Kalıcı" "dişi"'
    assert _semantic_fts_query(('A OR B -C',)) == '"A" "OR" "B" "C"'


def test_planned_search_bypasses_old_subject_parser(monkeypatch):
    import app.study_retrieval_v2 as retrieval
    session = Mock(); session.get_bind.return_value.dialect.name = 'postgresql'
    lookup = Mock(return_value=[])
    monkeypatch.setattr(retrieval, '_fts_rows', lookup)
    monkeypatch.setattr(retrieval, '_fts_query', Mock(side_effect=AssertionError('old parser called')))
    plan = parse_request(raw(resolved_query='Downs analizinden 15 zor soru üret',
                            operation='generate_questions', count=15,
                            retrieval_queries=['Downs analiz']))
    retrieval.retrieve_course_context_v2(session, owner_user_id=17, course_id=23,
                                        query='15 zor soru', request_plan=plan)
    assert lookup.call_args.kwargs['lexical_query'] == '"Downs" "analiz"'
    assert lookup.call_args.kwargs['owner_user_id'] == 17
    assert lookup.call_args.kwargs['course_id'] == 23


@pytest.mark.parametrize('outcome', ['unavailable', 'failed', 'input_budget'])
def test_enabled_interpreter_failure_never_uses_legacy_retrieval(monkeypatch, outcome):
    from app.academic_request_understanding import UnderstandingResult, retrieve_understood_course_context
    import app.study_retrieval_v2 as retrieval
    lookup = Mock(side_effect=AssertionError('legacy retrieval used'))
    monkeypatch.setattr(retrieval, 'retrieve_course_context_v2', lookup)
    result = retrieve_understood_course_context(Mock(), understanding=UnderstandingResult(outcome=outcome),
        owner_user_id=17, course_id=23, query='İkisinin farkı?', recent_history=[])
    assert result.clarification and result.semantic_planner_attempted
    assert not result.evidence_sufficient
    lookup.assert_not_called()


def test_gemini_resolved_query_is_not_reinterpreted_by_followup_rules(monkeypatch):
    import app.study_retrieval_v2 as retrieval
    session = Mock(); session.get_bind.return_value.dialect.name = 'postgresql'
    monkeypatch.setattr(retrieval, 'resolve_followup_query', Mock(side_effect=AssertionError('reference reinterpreted')))
    monkeypatch.setattr(retrieval, '_fts_rows', Mock(return_value=[]))
    plan = parse_request(raw())
    result = retrieval.retrieve_course_context_v2(session, owner_user_id=17, course_id=23,
        query='Onları anlat', request_plan=plan)
    assert result.resolved_query == plan.resolved_query


def test_final_prompt_keeps_interpreted_request_without_legacy_output_rules(monkeypatch):
    from app.study_ai_v2 import _prompt
    from app.study_retrieval_v2 import RetrievalResult
    for name in ('app.academic_study_contract.study_output_rules',
                 'app.academic_dialogue.dialogue_rules'):
        monkeypatch.setattr(name, Mock(side_effect=AssertionError('legacy output rule used')))
    request = 'Hipofiz ve tiroidi karşılaştır; önce farklar, sonra 5 zor soru, cevapları en sona koy'
    result = RetrievalResult(resolved_query=request, note_context=['Kaynak kanıtı'],
        semantic_planner_attempted=True, evidence_sufficient=True)
    prompt = _prompt('Ortodonti', 'İkisini karşılaştır', result, [])
    assert request in prompt and 'Kaynak kanıtı' in prompt and 'İkisini karşılaştır' in prompt


def test_long_teaching_history_under_budget_is_retained_intact():
    history=[{'role':'ASSISTANT','content':'a'*50000}]
    call=Mock(return_value=raw())
    result=interpret_request('Bunları kolay ezberlemem için kodla',history,call=call)
    assert result.attempted and result.plan is not None
    assert json.loads(call.call_args.args[0])['recent_dialogue']==history


def test_multiple_comparison_sources_are_not_rejected_at_four_queries():
    searches=['ANB','SNA','SNB','Wits','FMA','Y ekseni']
    plan=parse_request(raw(operation='compare',retrieval_queries=searches))
    assert plan.retrieval_queries==tuple(searches)


def test_planner_can_select_owned_section_without_guessing_member_names():
    heading='deri noktaları > tek noktalar'
    call=Mock(return_value=raw(retrieval_queries=[],source_sections=[heading]))
    result=interpret_request('Hepsini anlat',[],call=call,
                             source_outline={'sections':[heading],'complete':True})
    assert result.plan.source_sections==(heading,)
    assert result.plan.retrieval_queries==()
    call.assert_called_once()


def test_planner_cannot_select_section_outside_supplied_owned_outline():
    call=Mock(return_value=raw(retrieval_queries=[],source_sections=['foreign heading']))
    result=interpret_request('Hepsini anlat',[],call=call,
                             source_outline={'sections':['owned heading'],'complete':True})
    assert result.plan is None and result.outcome=='failed'
    call.assert_called_once()


@pytest.mark.parametrize('configured,expected', [(None,75),('bad',75),('1',10),('999',75),('30',30)])
def test_planner_wait_budget_is_bounded_without_adding_retries(monkeypatch,configured,expected):
    from app.academic_request_understanding import understand_study_request
    import app.study_provider as providers
    monkeypatch.delenv('STUDY_ACADEMIC_LOCAL_ROUTING',raising=False)
    if configured is None:
        monkeypatch.delenv('STUDY_ACADEMIC_PLANNER_TIMEOUT_SECONDS',raising=False)
    else:
        monkeypatch.setenv('STUDY_ACADEMIC_PLANNER_TIMEOUT_SECONDS',configured)
    provider=Mock(api_key='test-only')
    provider.generate.return_value=raw()
    monkeypatch.setattr(providers,'GeminiStudyProvider',lambda:provider)
    monkeypatch.setattr(providers,'target_available',lambda target:True)
    result=understand_study_request('Bir konuyu anlat',[])
    assert result.plan is not None
    assert provider.timeout==expected and provider.max_attempts==1
    provider.generate.assert_called_once()


def test_real_transport_timeout_is_preserved_and_not_reported_as_quota(monkeypatch, caplog):
    import urllib.error
    from contextlib import nullcontext
    import app.study_provider as providers
    from app.academic_request_understanding import retrieve_understood_course_context
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only')
    provider = providers.GeminiStudyProvider()
    provider.max_attempts = 1
    monkeypatch.setattr(providers, 'router_target_available', lambda *args: True)
    monkeypatch.setattr(providers, 'provider_reservation', lambda *args: nullcontext())
    monkeypatch.setattr(providers, 'record_api_result', Mock())
    transport = Mock(side_effect=urllib.error.URLError('ReadTimeoutError'))
    monkeypatch.setattr(providers, 'urlopen', transport)
    result = interpret_request('PRIVATE-REQUEST', [], call=lambda prompt: provider.generate(
        model='gemini-3.5-flash-lite', system_prompt='Interpret', history=[], prompt=prompt))
    assert result.plan is None and result.failure_reason == 'timeout'
    transport.assert_called_once()
    reply = retrieve_understood_course_context(Mock(), understanding=result,
        owner_user_id=17, course_id=23, query='PRIVATE-REQUEST', recent_history=[])
    assert 'yanıt süresi doldu' in reply.clarification
    assert 'limit' not in reply.clarification and not reply.evidence_sufficient
    assert 'PRIVATE-REQUEST' not in caplog.text


@pytest.mark.parametrize('code,reason', [(429,'rate_limit'), (403,'authorization'),
    (404,'configuration'), (503,'provider_unavailable')])
def test_planner_preserves_fixed_provider_failure_categories(code, reason, caplog):
    from app.study_provider import StudyProviderError
    from app.academic_request_understanding import retrieve_understood_course_context
    result = interpret_request('Soru', [], call=Mock(side_effect=StudyProviderError(
        'PRIVATE-VENDOR-BODY', code=code)))
    assert result.failure_reason == reason
    reply = retrieve_understood_course_context(Mock(), understanding=result,
        owner_user_id=17, course_id=23, query='Soru', recent_history=[])
    assert reply.clarification and 'PRIVATE-VENDOR-BODY' not in reply.clarification
    assert 'PRIVATE-VENDOR-BODY' not in caplog.text


def test_provider_wait_does_not_call_gemini_or_claim_user_quota_exhausted(monkeypatch):
    import app.study_provider as providers
    from app.academic_request_understanding import retrieve_understood_course_context
    provider = Mock(api_key='test-only')
    monkeypatch.setattr(providers, 'GeminiStudyProvider', lambda: provider)
    monkeypatch.setattr(providers, 'target_available', lambda target: False)
    monkeypatch.delenv('STUDY_ACADEMIC_LOCAL_ROUTING', raising=False)
    result = understand_study_request('Notlardaki tüm soruları aktar', [])
    assert result.failure_reason == 'provider_wait' and not result.attempted
    provider.generate.assert_not_called()
    reply = retrieve_understood_course_context(Mock(), understanding=result,
        owner_user_id=17, course_id=23, query='Soru', recent_history=[])
    assert 'geçici beklemede' in reply.clarification
    assert 'limitiniz doldu' not in reply.clarification


def test_pdf_format_is_explicit_semantic_state_and_legacy_contracts_stay_text():
    assert parse_request(raw()).output_format == 'text'
    assert parse_request(raw(output_format='pdf')).output_format == 'pdf'
    with pytest.raises(ValueError): parse_request(raw(output_format='html'))


def test_explicit_subjects_correct_accidental_course_scope_without_second_call():
    call = Mock(return_value=raw(scope='course', retrieval_queries=[],
        source_subjects=['Pronasale', 'Sub-nasale'], operation='compare'))
    result = interpret_request('Bu iki noktayı tabloda karşılaştır', [], call=call)
    assert result.plan.scope == 'topic'
    assert result.plan.retrieval_queries == ('Pronasale', 'Sub-nasale')
    call.assert_called_once()


def test_semantic_followup_reuses_validated_source_boundaries():
    from app.academic_direct_request import source_marker
    task = dict(scope='topic', operation='answer', source_kind='notes',
                resolved_query='Pronasale tanımı', retrieval_queries=['Pronasale'],
                source_files=['Noktalar.pdf'], source_pages=[2])
    history = [{'role':'assistant', 'content':'Tanım.' + source_marker(task)}]
    call = Mock(return_value=raw(retrieval_queries=[], reuse_previous_source=True))
    result = interpret_request('Bu tanımı iki sütunlu tabloya çevir', history, call=call)
    assert result.plan.retrieval_queries == ('Pronasale',)
    assert result.plan.source_files == ('Noktalar.pdf',)
    assert result.plan.source_pages == (2,)
    call.assert_called_once()


def test_new_topic_never_inherits_previous_selection():
    previous = dict(scope='topic', retrieval_queries=['Pronasale'],
                    source_files=['Eski.pdf'], source_pages=[2])
    result = parse_request(raw(source_subjects=['SN düzlemi'],
        retrieval_queries=['SN düzlemi']), previous_source=previous)
    assert result.retrieval_queries == ('SN düzlemi',)
    assert not result.source_files and not result.source_pages


@pytest.mark.parametrize('fields', [
    {'source_subjects':['']}, {'source_subjects':['x'*161]},
    {'source_subjects':'Pronasale'}, {'reuse_previous_source':'true'},
])
def test_invalid_semantic_reference_rejected(fields):
    with pytest.raises(ValueError):
        parse_request(raw(**fields))


def test_topic_evidence_does_not_pad_with_unrelated_candidates():
    from app.academic_semantic_retrieval import _balanced_candidates
    rows = [(1, None, None, None, None, 'Pronasale', None, 'Tanım'),
            (2, None, None, None, None, 'Downs', None, 'Açı')]
    assert _balanced_candidates(rows, ['Pronasale'], 16) == rows[:1]


def test_single_subject_does_not_expand_the_parent_outline_section():
    heading='Kemik noktaları > Tek noktalar'
    result=interpret_request('Basion nedir?',[],call=Mock(return_value=raw(
        source_sections=[heading],source_subjects=['Basion'],retrieval_queries=[],complete_sections=False)),
        source_outline={'sections':[heading],'complete':True})
    assert result.plan.source_sections==()
    assert result.plan.retrieval_queries==('Basion',)


def test_explicit_complete_group_retains_its_section_boundary():
    heading='Kemik noktaları > Tek noktalar'
    result=interpret_request('Bu başlığın bütün üyelerini listele',[],call=Mock(return_value=raw(
        source_sections=[heading],source_subjects=['Kemik tek noktalar'],complete_sections=True)),
        source_outline={'sections':[heading],'complete':True})
    assert result.plan.source_sections==(heading,)


def test_unmatched_subject_pool_cannot_take_another_subjects_candidates():
    from app.academic_semantic_retrieval import _balanced_candidates
    rows=[(1,None,None,None,None,'Prostaglandin',None,'Açıklama')]
    assert _balanced_candidates(rows,['Nifedipine'],16,allow_unmatched=False)==[]
    assert _balanced_candidates(rows,['Prostaglandin'],16,allow_unmatched=False)==rows


def test_each_document_request_uses_representative_per_file_reader(monkeypatch):
    from app.academic_request_understanding import UnderstandingResult,retrieve_understood_course_context
    from app.study_retrieval_v2 import RetrievalResult
    reader=Mock(return_value=RetrievalResult())
    monkeypatch.setattr('app.academic_document_samples.retrieve_document_samples',reader)
    plan=parse_request(raw(scope='course',source_subjects=[],each_document=True))
    retrieve_understood_course_context(None,understanding=UnderstandingResult(plan=plan),
        owner_user_id=17,course_id=23,query='Her dosyadan bir konu')
    reader.assert_called_once()
    assert reader.call_args.kwargs['owner_user_id']==17


def test_append_pdf_is_distinct_from_export_or_new_generation():
    plan=parse_request(raw(operation='answer',retrieval_queries=[],output_format='pdf',
        append_previous_pdf=True,pdf_addition_turns=[3,1]))
    assert plan.append_previous_pdf and not plan.export_previous_answer
    assert plan.pdf_addition_turns==(1,3)


@pytest.mark.parametrize('overrides', [
    {'output_format':'text'}, {'operation':'explain'}, {'export_previous_answer':True},
    {'pdf_addition_turns':[True]}, {'pdf_addition_turns':[-1]},
    {'pdf_addition_turns':[8]}, {'pdf_addition_turns':[1,1]},
    {'append_previous_pdf':False,'pdf_addition_turns':[0]},
])
def test_invalid_append_contract_is_rejected(overrides):
    from app.academic_request_understanding import PlannerContractError
    fields=dict(operation='answer',output_format='pdf',append_previous_pdf=True)
    fields.update(overrides)
    with pytest.raises(PlannerContractError):
        parse_request(raw(**fields))


def test_append_pdf_does_not_prepare_a_paid_embedding():
    from app.academic_dense_retrieval import prepare_query_embedding
    plan=parse_request(raw(operation='answer',output_format='pdf',append_previous_pdf=True))
    def forbidden():
        raise AssertionError('PDF append must not query vectors')
    assert prepare_query_embedding(SimpleNamespace(plan=plan),session_factory=forbidden,
        owner_user_id=1,course_id=1) is None

