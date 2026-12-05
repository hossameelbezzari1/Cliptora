from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from app.workers.TelegramWorkflowRunner import _menu
from app.workflows.nodes.core.ExternalTriggers import TelegramTriggerNode


def _node(**settings):
    return {
        'id': 'telegram',
        'type': 'core.telegram_trigger',
        'settings': {
            'enabled': True,
            'allowed_chat_ids': [123],
            'command': '/recap',
            **settings,
            '__cliptora_trigger_event': {
                'origin': 'telegram',
                'chat_id': 123,
                'message_id': 7,
                'update_id': 9,
                'text': settings.get('event_text', '/recap Film'),
            },
        },
    }


def test_dynamic_menu_groups_labels_by_row():
    markup = json.loads(_menu({'menu_items': [
        {'label': 'Recap', 'value': '/recap Film', 'row': 0},
        {'label': 'Help', 'value': '/help', 'row': 0},
        {'label': 'New', 'value': '/new', 'row': 1},
    ]}))
    assert markup['keyboard'] == [
        [{'text': 'Recap'}, {'text': 'Help'}],
        [{'text': 'New'}],
    ]
    assert markup['resize_keyboard'] is True


def test_telegram_trigger_accepts_any_allowed_message():
    node = _node(match_mode='any', event_text='hello bot')
    result = TelegramTriggerNode().execute_operation(
        'core.telegram_trigger', node, {}, None, Path('.'),
    )
    assert result['text'] == 'hello bot'
    assert result['chat_id'] == 123


def test_telegram_command_can_run_without_argument():
    node = _node(match_mode='command', event_text='/recap')
    result = TelegramTriggerNode().execute_operation(
        'core.telegram_trigger', node, {}, None, Path('.'),
    )
    assert result['film_name'] == '/recap'


def test_telegram_trigger_can_run_manually_with_test_input():
    node = _node(
        test_chat_id=123,
        manual_test_message='/recap Manual Film',
    )
    del node['settings']['__cliptora_trigger_event']
    result = TelegramTriggerNode().execute_operation(
        'core.telegram_trigger', node, {}, None, Path('.'),
    )
    assert result['trigger']['status'] == 'test'
    assert result['chat_id'] == 123
    assert result['film_name'] == 'Manual Film'


def test_existing_telegram_node_gets_a_safe_manual_default():
    node = _node(test_chat_id=123)
    del node['settings']['__cliptora_trigger_event']
    result = TelegramTriggerNode().execute_operation(
        'core.telegram_trigger', node, {}, None, Path('.'),
    )
    assert result['trigger']['status'] == 'test'
    assert result['film_name'] == 'Test'
