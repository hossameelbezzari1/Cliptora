import threading
import unittest
import sys
import socket
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from app.workflows.runtime.browser.BrowserDevSession import BrowserDevSession
from app.workflows.nodes.browser.Browser import _public_url
from app.workflows.nodes.browser.Pickle import load_data, save_data


def session_stub() -> BrowserDevSession:
    session = object.__new__(BrowserDevSession)
    session.session_id = 'test-session'
    session.timeout_ms = 5000
    session.allowed_hosts = ['example.com']
    session.download_dir = Path('.')
    session.upload_root = Path('.').resolve()
    session.storage_state_path = None
    session.history = {}
    session._lock = threading.RLock()
    session.status = 'ready'
    session.message = ''
    session.current_url = ''
    session.title = ''
    session.updated_at = 0
    return session


class BrowserDevSessionTests(unittest.TestCase):
    def test_public_url_retries_transient_dns_failure(self):
        resolved = [(socket.AF_INET, socket.SOCK_STREAM, 0, '', ('149.56.38.248', 443))]
        with patch('app.workflows.nodes.browser.Browser.socket.getaddrinfo', side_effect=[
            socket.gaierror('temporary failure'),
            socket.gaierror('temporary failure'),
            resolved,
        ]), patch('app.workflows.nodes.browser.Browser.time.sleep') as sleep:
            result = _public_url('https://wevolabs.com/', ['wevolabs.com'])

        self.assertEqual(result, 'https://wevolabs.com/')
        self.assertEqual(sleep.call_count, 2)

    def test_fill_command_uses_existing_page_and_records_success(self):
        session = session_stub()
        page = MagicMock()
        page.is_closed.return_value = False
        page.url = 'https://example.com/studio'
        page.title.return_value = 'Studio'
        locator = page.locator.return_value

        result = session._execute_action(
            MagicMock(), page,
            {'command': 'fill', 'target': '#studio-script', 'value': 'hello'},
            'commands:0',
        )

        locator.wait_for.assert_called_once_with(state='attached', timeout=5000)
        locator.fill.assert_called_once_with('hello', timeout=5000)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['element_status'], 'found')
        self.assertEqual(session.history['commands:0']['status'], 'completed')
        self.assertEqual(session.current_url, 'https://example.com/studio')

    def test_missing_element_records_failed_command(self):
        session = session_stub()
        page = MagicMock()
        page.url = 'https://example.com/studio'
        page.title.return_value = 'Studio'
        page.locator.return_value.wait_for.side_effect = TimeoutError('not found')

        with self.assertRaisesRegex(RuntimeError, 'not found'):
            session._execute_action(
                MagicMock(), page,
                {'command': 'click', 'target': '[data-generate]'},
                'commands:1',
            )

        result = session.history['commands:1']
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['element_status'], 'not_found')
        self.assertIn('TimeoutError', result['error'])

    def test_select_file_accepts_only_project_media(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            video = project / 'render.mp4'
            video.write_bytes(b'video')
            session = session_stub()
            session.upload_root = project
            page = MagicMock()
            page.url = 'https://example.com/upload'
            page.title.return_value = 'Upload'
            locator = page.locator.return_value

            result = session._execute_action(
                MagicMock(), page,
                {'command': 'select_file', 'target': 'input[type=file]', 'value': str(video)},
                'commands:2',
            )

            locator.set_input_files.assert_called_once_with(str(video), timeout=5000)
            self.assertEqual(result['value'], 'render.mp4')
            self.assertEqual(result['size_bytes'], 5)

    def test_playwright_storage_state_round_trips_through_pickle(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'youtube_karim.pkl'
            save_data(path, {'kind': 'browser_account_reference'}, overwrite=True)
            session = session_stub()
            session.storage_state_path = path
            context = MagicMock()
            context.storage_state.return_value = {
                'cookies': [{'name': 'session', 'value': 'opaque', 'domain': '.youtube.com', 'path': '/'}],
                'origins': [],
            }

            session._save_storage_state(context)
            stored = load_data(path)

            self.assertEqual(stored['kind'], 'browser_account_reference')
            self.assertEqual(stored['storage_state']['cookies'][0]['name'], 'session')
            self.assertEqual(session._load_storage_state(), stored['storage_state'])


if __name__ == '__main__':
    unittest.main()
