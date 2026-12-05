"""Standalone verification of CLIPTORA Execute Step reuse behavior."""
from __future__ import annotations
import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

BACKEND = Path(__file__).resolve().parents[1] / 'backend'
sys.path.insert(0, str(BACKEND))
# Reuse only needs the run media location. Patch the real storage module during
# import so the test does not leave a partial fake module in sys.modules.
media = importlib.import_module('app.workflows.storage.MediaStorage')
original_run_media_dir = media.run_media_dir
media.run_media_dir = lambda folder: Path(folder) / 'media'
reuse = importlib.import_module('app.workflows.storage.Reuse')
media.run_media_dir = original_run_media_dir

def node(ident, deps=(), *, cache=True, kind='test.node', settings=None):
    return {'id': ident, 'type': kind, 'depends_on': list(deps),
            'settings': settings or {}, 'when': 'always', 'retry_limit': 1,
            'cache': cache, 'position': {'x': 0, 'y': 0}}

class ExecuteStepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name) / 'runs'
        self.old = self.runs / '12'
        self.new = self.runs / '13'
        self.old.mkdir(parents=True)
        self.new.mkdir()
        self.records = {}
        original = reuse.load_record
        reuse.load_record = lambda *, run_id, node_id: self.records.get(
            (run_id, node_id)
        )
        self.addCleanup(setattr, reuse, 'load_record', original)

    def make_old_run(self, nodes, artifacts, source_id=None):
        self.prev = SimpleNamespace(id=12, source_id=source_id,
                                    workflow_json=json.dumps(nodes),
                                    results_json=json.dumps({
                                        n['id']: {'state': 'completed'}
                                        for n in nodes
                                    }))
        outputs = {}
        for n in nodes:
            ident = n['id']
            if ident not in artifacts:
                continue
            result = artifacts[ident]
            deps = {dep: outputs[dep] for dep in n['depends_on'] if dep in outputs}
            self.records[(12, ident)] = (
                result,
                reuse._engine_fingerprint(n, deps, None),
            )
            outputs[ident] = result

    def test_strict_resume_reuses_older_outputs_and_does_not_reuse_target(self):
        nodes = [node('video'), node('merge', ['video'], cache=False),
                 node('agent', ['merge'], kind='ai.agent', settings={reuse.STEP_TARGET_KEY: True})]
        self.make_old_run(nodes, {'video': {'duration': 2}, 'merge': {'groups': [1,2]}})
        result = reuse.collect_reusable_outputs(nodes, [self.prev], self.new, None)
        self.assertEqual(set(result), {'video', 'merge'})
        self.assertEqual(result['merge']['result']['groups'], [1, 2])

    def test_recovery_removes_historical_execute_step_marker(self):
        nodes = [
            node('source'),
            node(
                'target',
                ['source'],
                settings={
                    reuse.STEP_TARGET_KEY: True,
                    'title': 'kept',
                },
            ),
        ]

        cleaned = reuse.without_step_markers(nodes)

        self.assertNotIn(
            reuse.STEP_TARGET_KEY,
            cleaned[1]['settings'],
        )
        self.assertEqual(cleaned[1]['settings']['title'], 'kept')
        self.assertIn(reuse.STEP_TARGET_KEY, nodes[1]['settings'])

    def test_full_run_reuses_schedule_trigger_chain(self):
        nodes = [
            node('schedule', kind='core.schedule_trigger'),
            node('probe', ['schedule'], kind='media.probe'),
            node('audio', ['probe'], kind='audio.extract'),
            node('transcript', ['audio'], kind='audio.transcribe'),
        ]
        artifacts = {
            'schedule': {'trigger': {'status': 'received'}},
            'probe': {'probe': {'duration': 10}},
            'audio': {'audio_path': 'audio.wav'},
            'transcript': {'words': [{'text': 'done'}]},
        }
        self.make_old_run(nodes, artifacts)

        result = reuse.collect_reusable_outputs(nodes, [self.prev], self.new, None)

        self.assertEqual(set(result), {'schedule', 'probe', 'audio', 'transcript'})

    def test_missing_database_upstream_is_left_for_execution(self):
        nodes = [node('video'), node('merge', ['video']),
                 node('agent', ['merge'], kind='ai.agent', settings={reuse.STEP_TARGET_KEY: True})]
        self.make_old_run(nodes, {'video': {'duration': 2}})
        result = reuse.collect_reusable_outputs(
            nodes, [self.prev], self.new, None
        )
        self.assertEqual(set(result), {'video'})

    def test_legacy_json_files_are_not_used_as_execution_state(self):
        nodes = [node('video'), node('agent', ['video'], settings={
            reuse.STEP_TARGET_KEY: True,
        })]
        self.prev = SimpleNamespace(
            id=12,
            source_id=None,
            workflow_json=json.dumps(nodes),
            results_json=json.dumps({
                'video': {'state': 'completed'},
            }),
        )
        self.old.joinpath('video.json').write_text(
            json.dumps({'duration': 2})
        )
        self.old.joinpath('.video.sha256').write_text('0' * 64)

        result = reuse.collect_reusable_outputs(
            nodes,
            [self.prev],
            self.new,
            None,
        )
        self.assertEqual(result, {})

    def test_changed_input_is_not_reused(self):
        old_nodes = [node('video'), node('merge', ['video'], settings={'cut': 1}),
                     node('agent', ['merge'], kind='ai.agent')]
        self.make_old_run(old_nodes, {'video': {'duration': 2}, 'merge': {'groups': [1]}})
        nodes = [node('video'), node('merge', ['video'], settings={'cut': 2}),
                 node('agent', ['merge'], kind='ai.agent', settings={reuse.STEP_TARGET_KEY: True})]
        result = reuse.collect_reusable_outputs(
            nodes, [self.prev], self.new, None
        )
        self.assertEqual(set(result), {'video'})

    def test_changed_agent_chat_model_is_reconstructed_from_current_settings(self):
        old = [node('video'), node('merge',['video']),
               node('model',kind='ai.chat_model',settings={'provider':'openai','model':'gpt-5.5','credential_id':1}),
               node('agent',['merge','model'],kind='ai.agent',settings={
                   '__cliptora_ui_target_handles': {'model':'chat_model'}})]
        self.make_old_run(old, {'video':{'duration':2},'merge':{'groups':[1]},
                                'model':{'chat_model': {'provider':'openai','model':'gpt-5.5','credential_id':1}}})
        new = [node('video'), node('merge',['video']),
               node('model',kind='ai.chat_model',settings={'provider':'gemini','model':'gemini-2.5-flash','credential_id':2}),
               node('agent',['merge','model'],kind='ai.agent',settings={
                   reuse.STEP_TARGET_KEY:True,
                   '__cliptora_ui_target_handles': {'model':'chat_model'}})]
        result = reuse.collect_reusable_outputs(new,[self.prev],self.new,None)
        self.assertEqual(result['model']['result']['chat_model']['provider'],'gemini')
        self.assertEqual(result['model']['result']['chat_model']['credential_id'],2)
        self.assertEqual(result['merge']['result']['groups'],[1])

    def test_main_flow_chat_model_change_is_not_silently_reused(self):
        old = [node('video'), node('model',kind='ai.chat_model',settings={'model':'old'}),
               node('processor',['model']), node('agent',['processor'],kind='ai.agent')]
        self.make_old_run(old,{'video':{'a':1},'model':{'chat_model':{'model':'old'}},'processor':{'v':1}})
        new = [node('video'), node('model',kind='ai.chat_model',settings={'model':'new'}),
               node('processor',['model']),node('agent',['processor'],kind='ai.agent',settings={reuse.STEP_TARGET_KEY:True})]
        result = reuse.collect_reusable_outputs(
            new, [self.prev], self.new, None
        )
        self.assertEqual(set(result), {'video'})

    def test_browser_tool_requires_no_previous_browser_artifact(self):
        nodes = [node('video'), node('browser', kind='browser.playwright'),
                 node('agent', ['video','browser'], kind='ai.agent', settings={
                   reuse.STEP_TARGET_KEY: True,
                   '__cliptora_ui_target_handles': {'browser':'tool'},
                 })]
        self.make_old_run(nodes, {'video': {'duration': 2}})
        result = reuse.collect_reusable_outputs(nodes, [self.prev], self.new, None)
        self.assertEqual(result['browser']['result']['agent_tool'], 'browser.playwright')

    def test_changed_browser_helper_is_rebuilt_from_current_settings(self):
        old = [
            node('commands', kind='browser.commands', settings={
                'actions': [{'command': 'click', 'target': '#old'}],
            }),
            node('browser', ['commands'], kind='browser.playwright'),
        ]
        self.make_old_run(old, {
            'commands': {
                'attachment_type': 'commands',
                'config': old[0]['settings'],
                'status': 'configured',
            },
        })
        current_actions = [{'command': 'fill', 'target': '#studio-script', 'value': 'hello'}]
        current = [
            node('commands', kind='browser.commands', settings={'actions': current_actions}),
            node('browser', ['commands'], kind='browser.playwright', settings={
                reuse.STEP_TARGET_KEY: True,
            }),
        ]

        result = reuse.collect_reusable_outputs(current, [self.prev], self.new, None)

        self.assertEqual(set(result), {'commands'})
        self.assertIsNone(result['commands']['run_id'])
        self.assertEqual(result['commands']['result']['config']['actions'], current_actions)

    def test_browser_helper_with_dependencies_remains_strict(self):
        old = [
            node('input'),
            node('commands', ['input'], kind='browser.commands', settings={'actions': []}),
            node('browser', ['commands'], kind='browser.playwright'),
        ]
        self.make_old_run(old, {
            'input': {'value': 1},
            'commands': {'attachment_type': 'commands', 'config': {'actions': []}},
        })
        current = [
            node('input'),
            node('commands', ['input'], kind='browser.commands', settings={'actions': [{'command': 'click', 'target': '#new'}]}),
            node('browser', ['commands'], kind='browser.playwright', settings={reuse.STEP_TARGET_KEY: True}),
        ]

        result = reuse.collect_reusable_outputs(
            current, [self.prev], self.new, None
        )
        self.assertEqual(set(result), {'input'})

    def test_edge_tts_step_seeds_partial_group_audio_cache(self):
        old_node = node(
            'edge',
            kind='audio.edge_tts_groups',
            settings={'voice': 'ar-BH-AliNeural'},
        )
        current = node(
            'edge',
            kind='audio.edge_tts_groups',
            settings={
                'voice': 'ar-BH-AliNeural',
                reuse.STEP_TARGET_KEY: True,
            },
        )
        self.make_old_run([old_node], {})
        old_cache = self.old / 'media' / 'audio' / 'voiceovers'
        old_cache.mkdir(parents=True)
        old_cache.joinpath('group_0056.mp3').write_bytes(b'mp3')
        old_cache.joinpath('group_0056.group.json').write_text(
            '{"signature":"saved"}',
            encoding='utf-8',
        )

        copied = reuse.seed_partial_media_caches(
            [current],
            [self.prev],
            self.new,
            target_node_id='edge',
        )

        new_cache = self.new / 'media' / 'audio' / 'voiceovers'
        self.assertEqual(copied, {'edge': 1})
        self.assertEqual(
            new_cache.joinpath('group_0056.mp3').read_bytes(),
            b'mp3',
        )
        self.assertTrue(
            new_cache.joinpath('group_0056.group.json').is_file()
        )

    def test_edge_tts_partial_cache_requires_same_settings(self):
        old_node = node(
            'edge',
            kind='audio.edge_tts_groups',
            settings={'voice': 'old'},
        )
        current = node(
            'edge',
            kind='audio.edge_tts_groups',
            settings={
                'voice': 'new',
                reuse.STEP_TARGET_KEY: True,
            },
        )
        self.make_old_run([old_node], {})
        old_cache = self.old / 'media' / 'audio' / 'voiceovers'
        old_cache.mkdir(parents=True)
        old_cache.joinpath('group_0001.mp3').write_bytes(b'mp3')
        old_cache.joinpath('group_0001.group.json').write_text(
            '{"signature":"saved"}',
            encoding='utf-8',
        )

        copied = reuse.seed_partial_media_caches(
            [current],
            [self.prev],
            self.new,
            target_node_id='edge',
        )

        self.assertEqual(copied, {'edge': 0})
        self.assertFalse(
            self.new.joinpath(
                'media', 'audio', 'voiceovers', 'group_0001.mp3'
            ).exists()
        )

    def test_rebase_refreshes_audio_url_id_for_copied_voiceover(self):
        import hashlib

        old_audio = self.old / 'media' / 'audio' / 'voiceovers' / 'group_0001.mp3'
        old_audio.parent.mkdir(parents=True)
        old_audio.write_bytes(b'mp3')
        old_id = hashlib.sha256(
            str(old_audio.resolve()).encode('utf-8')
        ).hexdigest()[:24]

        result = reuse.rebase({
            'path': str(old_audio.resolve()),
            'url': f'/api/v1/workflows/5/runs/12/audios/{old_id}',
        }, self.old, self.new)

        new_audio = self.new / 'media' / 'audio' / 'voiceovers' / 'group_0001.mp3'
        new_id = hashlib.sha256(
            str(new_audio.resolve()).encode('utf-8')
        ).hexdigest()[:24]
        self.assertEqual(result['path'], str(new_audio.resolve()))
        self.assertEqual(
            result['url'],
            f'/api/v1/workflows/5/runs/13/audios/{new_id}',
        )

if __name__ == '__main__': unittest.main()

class EngineStrictTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workdir = Path(self.tmp.name) / 'runs' / '22'
        self.calls = []
        import contextlib
        app_log = types.ModuleType('app.core.AppLogging')
        app_log.configure_logging = lambda: None
        val = types.ModuleType('app.workflows.engine.Validation')
        val.validate_workflow = lambda ns: ns
        transcript = types.ModuleType('app.helpers.Transcript')
        transcript.get_input = lambda ds, field: None
        registry = types.ModuleType('app.workflows.engine.Registry')
        def executor(kind):
            def call(item, deps, src, ws):
                self.calls.append(item['id'])
                return {'executed': item['id']}
            return call
        registry.executor = executor
        cred = types.ModuleType('app.workflows.utils.Credentials')
        @contextlib.contextmanager
        def bound(n):
            yield
        cred.bind_for_node = bound
        self.previous = {}
        for name, mod in {
            'app.core.AppLogging':app_log, 'app.workflows.engine.Validation':val,
            'app.helpers.Transcript':transcript, 'app.workflows.engine.Registry':registry,
            'app.workflows.utils.Credentials':cred,
        }.items():
            self.previous[name] = sys.modules.get(name)
            sys.modules[name] = mod
        self.addCleanup(self.cleanup_modules)
        sys.modules.pop('app.workflows.engine.Engine', None)
        self.engine = importlib.import_module('app.workflows.engine.Engine')
        # Engine behavior is under test here, not the MySQL artifact store.
        # Keep every case hermetic so persisted artifacts from another run or
        # previous test process cannot change which executors are called.
        self.engine.load_record = lambda **kwargs: None
        self.engine.save_artifact = lambda **kwargs: None

    def cleanup_modules(self):
        sys.modules.pop('app.workflows.engine.Engine', None)
        for name, mod in self.previous.items():
            if mod is None: sys.modules.pop(name, None)
            else: sys.modules[name] = mod

    def test_target_runs_without_upstream_executor(self):
        nodes = [node('video'),node('merge',['video']),
                 node('agent',['merge'],kind='ai.agent',settings={reuse.STEP_TARGET_KEY: True})]
        reused = {'video': {'result': {'a': 1},'run_id': 12},
                  'merge': {'result': {'b': 2},'run_id': 12}}
        outcome = self.engine.run_graph(nodes,None,self.workdir,lambda *args:None,reused=reused)
        self.assertEqual(self.calls,['agent'])
        self.assertEqual(outcome['status'],'completed')

    def test_missing_upstream_executes_before_target(self):
        nodes = [node('video'),node('merge',['video']),
                 node('agent',['merge'],kind='ai.agent',settings={reuse.STEP_TARGET_KEY: True})]
        outcome = self.engine.run_graph(
            nodes, None, self.workdir, lambda *args: None, reused={}
        )
        self.assertEqual(self.calls, ['video', 'merge', 'agent'])
        self.assertEqual(outcome['status'], 'completed')
