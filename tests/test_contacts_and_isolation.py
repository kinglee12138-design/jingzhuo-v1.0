# -*- coding: utf-8 -*-
"""
Unit tests for:
1. Local Contacts REST API (/api/contacts, /api/contacts/<id>)
   - CRUD, deduplication, sort order, field validation
   - Verbatim XSS storage
   - Corrupt contacts.json recovery (.bak backup + graceful fallback)
   - JINGZHUO_DATA_DIR isolation
2. Desktop mode isolation with & without bundled private_token_plan.env
"""

import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


class ContactsApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix='jingzhuo_contacts_test_')
        self._old_data_dir = os.environ.get('JINGZHUO_DATA_DIR')
        os.environ['JINGZHUO_DATA_DIR'] = self.tmp_dir
        import app as app_mod
        self.app_mod = app_mod
        self.app_mod.DATA_DIR = self.tmp_dir
        self.client = self.app_mod.app.test_client()

    def tearDown(self):
        if self._old_data_dir is None:
            os.environ.pop('JINGZHUO_DATA_DIR', None)
        else:
            os.environ['JINGZHUO_DATA_DIR'] = self._old_data_dir
        self.app_mod.DATA_DIR = self._old_data_dir or ''
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_empty_initial_list_and_data_dir_isolation(self):
        resp = self.client.get('/api/contacts')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['contacts'], [])
        self.assertEqual(data['count'], 0)
        self.assertEqual(self.app_mod._contacts_dir(), self.tmp_dir)
        self.assertFalse(os.path.exists(APP_DIR / 'contacts.json'))

    def test_create_deduplicate_patch_delete_and_sort(self):
        # 1. Create first contact (solar)
        r1 = self.client.post('/api/contacts', json={
            'name': '清禾',
            'gender': 'female',
            'mode': 'solar',
            'year': 2005,
            'month': 2,
            'day': 8,
            'hour': 11,
            'minute': 30,
            'bazi_summary': '乙酉 戊寅 戊辰 戊午',
            'group': '朋友',
            'note': '初次排盘',
        })
        self.assertEqual(r1.status_code, 200)
        d1 = r1.get_json()
        self.assertTrue(d1['ok'])
        self.assertFalse(d1['deduplicated'])
        self.assertEqual(d1['count'], 1)
        c1 = d1['contact']
        self.assertEqual(c1['name'], '清禾')
        self.assertEqual(c1['gender'], 'female')
        self.assertEqual(c1['mode'], 'solar')
        self.assertFalse(c1['is_leap'])
        self.assertTrue(os.path.exists(os.path.join(self.tmp_dir, 'contacts.json')))

        time.sleep(0.01)

        # 2. Deduplicate same key (without group/note -> preserves existing group/note)
        r2 = self.client.post('/api/contacts', json={
            'name': ' 清禾 ',
            'gender': '女',
            'mode': 'solar',
            'year': 2005,
            'month': 2,
            'day': 8,
            'hour': 11,
            'minute': 30,
            'bazi_summary': '乙酉 戊寅 戊辰 戊午',
        })
        self.assertEqual(r2.status_code, 200)
        d2 = r2.get_json()
        self.assertTrue(d2['ok'])
        self.assertTrue(d2['deduplicated'])
        self.assertEqual(d2['count'], 1)
        self.assertEqual(d2['contact']['id'], c1['id'])
        self.assertEqual(d2['contact']['group'], '朋友')
        self.assertEqual(d2['contact']['note'], '初次排盘')
        self.assertGreaterEqual(d2['contact']['updated_at'], c1['updated_at'])

        time.sleep(0.01)

        # 3. Create second contact (lunar + leap)
        r3 = self.client.post('/api/contacts', json={
            'name': '阿宁',
            'gender': 'male',
            'mode': 'lunar',
            'year': 2004,
            'month': 2,
            'day': 10,
            'hour': 0,
            'minute': 0,
            'is_leap': True,
        })
        self.assertEqual(r3.status_code, 200)
        d3 = r3.get_json()
        self.assertFalse(d3['deduplicated'])
        self.assertEqual(d3['count'], 2)
        self.assertTrue(d3['contact']['is_leap'])

        # 4. Create third contact (sizhu reverse mode)
        time.sleep(0.01)
        r4 = self.client.post('/api/contacts', json={
            'name': '反推命例',
            'gender': 'male',
            'mode': 'sizhu',
            'year': 1986,
            'month': 12,
            'day': 19,
            'hour': 20,
            'minute': 0,
            'sizhu_text': '丙寅 庚子 壬寅 庚戌',
            'bazi_summary': '丙寅 庚子 壬寅 庚戌',
        })
        self.assertEqual(r4.status_code, 200)
        d4 = r4.get_json()
        self.assertFalse(d4['deduplicated'])
        self.assertEqual(d4['count'], 3)

        # 5. GET returns newest updated_at first
        listing = self.client.get('/api/contacts').get_json()
        self.assertEqual(listing['count'], 3)
        self.assertEqual(
            [c['name'] for c in listing['contacts']],
            ['反推命例', '阿宁', '清禾'],
        )

        # 6. PATCH edits name, group, note and bumps updated_at to top
        time.sleep(0.01)
        rp = self.client.patch(f"/api/contacts/{c1['id']}", json={
            'name': '清禾·更新',
            'group': '家人',
            'note': '核对备注完成',
        })
        self.assertEqual(rp.status_code, 200)
        dp = rp.get_json()
        self.assertTrue(dp['ok'])
        self.assertEqual(dp['contact']['name'], '清禾·更新')
        self.assertEqual(dp['contact']['group'], '家人')
        self.assertEqual(dp['contact']['note'], '核对备注完成')

        listing2 = self.client.get('/api/contacts').get_json()
        self.assertEqual(listing2['contacts'][0]['id'], c1['id'])

        # 7. PATCH / DELETE non-existent ID returns 404
        self.assertEqual(
            self.client.patch('/api/contacts/non-existent-id', json={'note': 'x'}).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete('/api/contacts/non-existent-id').status_code,
            404,
        )

        # 8. DELETE removes record
        rd = self.client.delete(f"/api/contacts/{c1['id']}")
        self.assertEqual(rd.status_code, 200)
        self.assertEqual(rd.get_json()['count'], 2)
        self.assertEqual(self.client.get('/api/contacts').get_json()['count'], 2)

    def test_xss_fields_stored_verbatim(self):
        xss_name = '<script>alert("x")</script>'
        xss_group = '<img src=x onerror=alert(1)>'
        xss_note = '<b>hello</b> & "quotes" <svg onload=alert(2)>'
        resp = self.client.post('/api/contacts', json={
            'name': xss_name,
            'gender': 'male',
            'mode': 'solar',
            'year': 2000,
            'month': 1,
            'day': 1,
            'hour': 8,
            'minute': 0,
            'group': xss_group,
            'note': xss_note,
        })
        self.assertEqual(resp.status_code, 200)
        saved = resp.get_json()['contact']
        self.assertEqual(saved['name'], xss_name)
        self.assertEqual(saved['group'], xss_group)
        self.assertEqual(saved['note'], xss_note)

        fetched = self.client.get('/api/contacts').get_json()['contacts'][0]
        self.assertEqual(fetched['name'], xss_name)
        self.assertEqual(fetched['group'], xss_group)
        self.assertEqual(fetched['note'], xss_note)

    def test_validation_errors(self):
        # Missing required year
        self.assertEqual(
            self.client.post('/api/contacts', json={'name': 'A', 'month': 1, 'day': 1}).status_code,
            400,
        )
        # Note too long (> 500)
        self.assertEqual(
            self.client.post('/api/contacts', json={
                'name': 'A',
                'year': 2000,
                'month': 1,
                'day': 1,
                'note': 'x' * 501,
            }).status_code,
            400,
        )
        # Invalid gender
        self.assertEqual(
            self.client.post('/api/contacts', json={
                'name': 'A',
                'gender': 'unknown',
                'year': 2000,
                'month': 1,
                'day': 1,
            }).status_code,
            400,
        )
        # Bool as int
        self.assertEqual(
            self.client.post('/api/contacts', json={
                'name': 'A',
                'year': True,
                'month': 1,
                'day': 1,
            }).status_code,
            400,
        )
        # Invalid mode
        self.assertEqual(
            self.client.post('/api/contacts', json={
                'name': 'A',
                'mode': 'julian',
                'year': 2000,
                'month': 1,
                'day': 1,
            }).status_code,
            400,
        )

    def test_corrupt_json_recovery(self):
        contacts_file = os.path.join(self.tmp_dir, 'contacts.json')
        with open(contacts_file, 'w', encoding='utf-8') as f:
            f.write('{corrupt-json-content')

        resp = self.client.get('/api/contacts')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json(), {'contacts': [], 'count': 0})

        # Verify corrupt file was backed up as .bak
        baks = [fn for fn in os.listdir(self.tmp_dir) if fn.endswith('.bak')]
        self.assertGreaterEqual(len(baks), 1)

        # Subsequent write succeeds cleanly
        r_post = self.client.post('/api/contacts', json={
            'name': '恢复测试',
            'gender': 'female',
            'mode': 'solar',
            'year': 1998,
            'month': 6,
            'day': 15,
            'hour': 9,
            'minute': 15,
        })
        self.assertEqual(r_post.status_code, 200)
        self.assertEqual(r_post.get_json()['count'], 1)


class DesktopEnvIsolationTests(unittest.TestCase):
    def _run_config_probe(self, app_copy_dir: Path, extra_env: dict) -> dict:
        code = (
            "import json, sys; "
            f"sys.path.insert(0, {str(app_copy_dir)!r}); "
            "import app as m; "
            "c = m.app.test_client(); "
            "r = c.get('/api/config'); "
            "print(json.dumps({'status': r.status_code, 'body': r.get_json(), 'raw': r.get_data(as_text=True)}, ensure_ascii=False))"
        )
        site_paths = os.pathsep.join(sp for sp in sys.path if sp and 'site-packages' in sp)
        env = {
            'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
            'PYTHONUTF8': '1',
            'PYTHONDONTWRITEBYTECODE': '1',
        }
        if site_paths:
            env['PYTHONPATH'] = site_paths
        env.update(extra_env)
        proc = subprocess.run(
            [sys.executable, '-c', code],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_clean_desktop_mode_ignores_host_keys(self):
        with tempfile.TemporaryDirectory(prefix='jingzhuo_clean_iso_') as td:
            app_copy = Path(td) / 'app'
            shutil.copytree(APP_DIR, app_copy, ignore=shutil.ignore_patterns('.git', 'tests', 'benchmarks', 'docs', '.pytest_cache', '__pycache__', '*.pyc'))
            bundled = app_copy / 'private_token_plan.env'
            if bundled.exists():
                bundled.unlink()

            probe = self._run_config_probe(app_copy, {
                'HOME': td,
                'JINGZHUO_DESKTOP_MODE': '1',
                'JINGZHUO_SKIP_ENV_FILE': '1',
                'DASHSCOPE_API_KEY': 'sk-host-fake-key-should-be-ignored',
                'TOKEN_PLAN_API_KEY': 'sk-host-token-plan-should-be-ignored',
                'QWEN_API_KEY': 'sk-host-qwen-should-be-ignored',
                'OPENAI_API_KEY': 'sk-host-openai-should-be-ignored',
            })
            self.assertEqual(probe['status'], 200)
            body = probe['body']
            self.assertTrue(body['desktop_mode'])
            self.assertFalse(body['has_env_key'])
            self.assertEqual(body['default_model'], 'qwen-plus')
            self.assertFalse(body['presets'][0]['has_server_key'])
            self.assertNotIn('sk-host-', probe['raw'])

    def test_private_bundled_env_enables_token_plan_without_host_env(self):
        with tempfile.TemporaryDirectory(prefix='jingzhuo_priv_iso_') as td:
            app_copy = Path(td) / 'app'
            shutil.copytree(APP_DIR, app_copy, ignore=shutil.ignore_patterns('.git', 'tests', 'benchmarks', 'docs', '.pytest_cache', '__pycache__', '*.pyc'))
            fake_secret = 'sk-test-bundled-secret-9999'
            fake_url = 'https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1'
            bundled = app_copy / 'private_token_plan.env'
            bundled.write_text(
                f'TOKEN_PLAN_API_KEY={fake_secret}\nTOKEN_PLAN_BASE_URL={fake_url}\n',
                encoding='utf-8',
            )
            os.chmod(bundled, 0o600)

            probe = self._run_config_probe(app_copy, {
                'HOME': '',
                'AIXIANGFA_EVAL_ENV': '/nonexistent/eval.env',
                'JINGZHUO_DESKTOP_MODE': '1',
                'JINGZHUO_SKIP_ENV_FILE': '1',
            })
            self.assertEqual(probe['status'], 200)
            body = probe['body']
            self.assertTrue(body['desktop_mode'])
            self.assertTrue(body['has_env_key'])
            self.assertEqual(body['default_model'], 'qwen4-max')
            self.assertEqual(body['default_base_url'], fake_url)
            self.assertTrue(body['presets'][0]['has_server_key'])
            # Secret must NEVER appear in response body
            self.assertNotIn(fake_secret, probe['raw'])

    def test_summarize_respects_clean_and_private_desktop_isolation(self):
        # 1. Clean desktop mode ignores host keys and rejects summarize without user key
        with tempfile.TemporaryDirectory(prefix='jingzhuo_clean_sum_') as td:
            app_copy = Path(td) / 'app'
            data_dir = Path(td) / 'data'
            shutil.copytree(APP_DIR, app_copy, ignore=shutil.ignore_patterns('.git', 'tests', 'benchmarks', 'docs', '.pytest_cache', '__pycache__', '*.pyc'))
            bundled = app_copy / 'private_token_plan.env'
            if bundled.exists():
                bundled.unlink()
            code = (
                "import json, sys; "
                f"sys.path.insert(0, {str(app_copy)!r}); "
                "import app as m; c = m.app.test_client(); "
                "cid = c.post('/api/contacts', json={'name':'A','year':2000,'month':1,'day':1}).get_json()['contact']['id']; "
                "nid = c.post(f'/api/contacts/{cid}/notes', json={'answer':'测试原文'}).get_json()['note']['id']; "
                "r = c.post(f'/api/contacts/{cid}/notes/{nid}/summarize', json={}); "
                "print(json.dumps({'status': r.status_code, 'body': r.get_json(), 'raw': r.get_data(as_text=True)}, ensure_ascii=False))"
            )
            env = {
                'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
                'HOME': td,
                'JINGZHUO_DATA_DIR': str(data_dir),
                'JINGZHUO_DESKTOP_MODE': '1',
                'JINGZHUO_SKIP_ENV_FILE': '1',
                'DASHSCOPE_API_KEY': 'sk-host-should-not-be-used',
                'TOKEN_PLAN_API_KEY': 'sk-host-tp-should-not-be-used',
                'PYTHONDONTWRITEBYTECODE': '1',
                'PYTHONPATH': os.pathsep.join(sp for sp in sys.path if sp and 'site-packages' in sp),
            }
            proc = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True, check=True)
            res = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertEqual(res['status'], 400)
            self.assertIn('未检测到可用 API Key', res['body']['error'])
            self.assertNotIn('sk-host-', res['raw'])

        # 2. Private bundled env uses bundled key & URL without user-supplied key, and never leaks secret
        fake_secret = 'sk-bundled-sum-secret-4242'

        def mock_handler(req_info):
            if req_info['auth'] != f'Bearer {fake_secret}':
                return 401, {'error': f'bad auth {fake_secret}'}
            return 200, {'choices': [{'message': {'content': '- 要点甲\n- 要点乙\n- 要点丙'}}]}

        with _MockOpenAIServer(mock_handler) as srv, tempfile.TemporaryDirectory(prefix='jingzhuo_priv_sum_') as td:
            app_copy = Path(td) / 'app'
            data_dir = Path(td) / 'data'
            shutil.copytree(APP_DIR, app_copy, ignore=shutil.ignore_patterns('.git', 'tests', 'benchmarks', 'docs', '.pytest_cache', '__pycache__', '*.pyc'))
            bundled = app_copy / 'private_token_plan.env'
            bundled.write_text(
                f'TOKEN_PLAN_API_KEY={fake_secret}\nTOKEN_PLAN_BASE_URL={srv.base_url}\n',
                encoding='utf-8',
            )
            os.chmod(bundled, 0o600)
            code = (
                "import json, sys; "
                f"sys.path.insert(0, {str(app_copy)!r}); "
                "import app as m; c = m.app.test_client(); "
                "cid = c.post('/api/contacts', json={'name':'B','year':2000,'month':1,'day':1}).get_json()['contact']['id']; "
                "nid = c.post(f'/api/contacts/{cid}/notes', json={'question':'问事业','answer':'测试原文'}).get_json()['note']['id']; "
                "r = c.post(f'/api/contacts/{cid}/notes/{nid}/summarize', json={}); "
                "print(json.dumps({'status': r.status_code, 'body': r.get_json(), 'raw': r.get_data(as_text=True)}, ensure_ascii=False))"
            )
            env = {
                'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
                'HOME': '',
                'AIXIANGFA_EVAL_ENV': '/nonexistent/eval.env',
                'JINGZHUO_DATA_DIR': str(data_dir),
                'JINGZHUO_DESKTOP_MODE': '1',
                'JINGZHUO_SKIP_ENV_FILE': '1',
                'PYTHONDONTWRITEBYTECODE': '1',
                'PYTHONPATH': os.pathsep.join(sp for sp in sys.path if sp and 'site-packages' in sp),
            }
            proc = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True, check=True)
            res = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertEqual(res['status'], 200)
            self.assertEqual(res['body']['key_points'], ['要点甲', '要点乙', '要点丙'])
            self.assertNotIn(fake_secret, res['raw'])


class _MockOpenAIServer:
    """Local mock OpenAI-compatible HTTP server for zero-cost summarize testing."""

    def __init__(self, handler_fn):
        self.handler_fn = handler_fn
        self.received_requests = []

        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_POST(self):
                length = int(self.headers.get('Content-Length', '0'))
                raw = self.rfile.read(length).decode('utf-8', errors='replace')
                try:
                    parsed = json.loads(raw) if raw else {}
                except Exception:
                    parsed = {}
                req_info = {
                    'path': self.path,
                    'auth': self.headers.get('Authorization', ''),
                    'body': parsed,
                }
                outer.received_requests.append(req_info)
                status, resp_body = outer.handler_fn(req_info)
                data = (
                    json.dumps(resp_body, ensure_ascii=False).encode('utf-8')
                    if isinstance(resp_body, (dict, list))
                    else str(resp_body).encode('utf-8')
                )
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        class ReusableThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.httpd = ReusableThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f'http://127.0.0.1:{self.port}/v1'

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


class ContactNotesAndSummarizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix='jingzhuo_notes_test_')
        self._old_data_dir = os.environ.get('JINGZHUO_DATA_DIR')
        os.environ['JINGZHUO_DATA_DIR'] = self.tmp_dir
        import app as app_mod
        self.app_mod = app_mod
        self.app_mod.DATA_DIR = self.tmp_dir
        self._old_desktop_mode = self.app_mod.DESKTOP_MODE
        self._old_bundled_key = self.app_mod._BUNDLED_TOKEN_PLAN_KEY
        self.app_mod.DESKTOP_MODE = True
        self.app_mod._BUNDLED_TOKEN_PLAN_KEY = ''
        self.client = self.app_mod.app.test_client()

    def tearDown(self):
        self.app_mod.DESKTOP_MODE = self._old_desktop_mode
        self.app_mod._BUNDLED_TOKEN_PLAN_KEY = self._old_bundled_key
        if self._old_data_dir is None:
            os.environ.pop('JINGZHUO_DATA_DIR', None)
        else:
            os.environ['JINGZHUO_DATA_DIR'] = self._old_data_dir
        self.app_mod.DATA_DIR = self._old_data_dir or ''
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _create_contact(self, name='清禾', **extra):
        payload = {
            'name': name,
            'gender': 'female',
            'mode': 'solar',
            'year': 2005,
            'month': 2,
            'day': 8,
            'hour': 11,
            'minute': 30,
            'bazi_summary': '乙酉 戊寅 戊辰 戊午',
        }
        payload.update(extra)
        resp = self.client.post('/api/contacts', json=payload)
        self.assertEqual(resp.status_code, 200)
        return resp.get_json()['contact']

    def test_notes_crud_and_dedup_preserves_existing_notes(self):
        c = self._create_contact('清禾')
        cid = c['id']
        self.assertEqual(c['notes'], [])
        self.assertEqual(c['notes_count'], 0)

        # Create note 1 (auto title from question[:24])
        q1 = '结合八字和紫微看，我 2026 年适合换赛道还是深耕现有方向？'
        a1 = '今年偏印主事，建议先在主赛道打磨核心壁垒，下半年再评估跨界试水。'
        r1 = self.client.post(f'/api/contacts/{cid}/notes', json={
            'question': q1,
            'answer': a1,
            'model': 'qwen-plus',
        })
        self.assertEqual(r1.status_code, 200)
        d1 = r1.get_json()
        self.assertTrue(d1['ok'])
        self.assertEqual(d1['count'], 1)
        n1 = d1['note']
        self.assertEqual(n1['title'], q1[:24])
        self.assertEqual(n1['question'], q1)
        self.assertEqual(n1['answer'], a1)
        self.assertEqual(n1['key_points'], [])
        self.assertEqual(n1['model'], 'qwen-plus')

        time.sleep(0.01)

        # Create note 2 (no question -> default title from answer[:24])
        a2 = '情感层面今年重沟通质量，不宜凭一时情绪仓促做决定，保持边界感更稳妥。'
        r2 = self.client.post(f'/api/contacts/{cid}/notes', json={'answer': a2})
        self.assertEqual(r2.status_code, 200)
        d2 = r2.get_json()
        self.assertEqual(d2['count'], 2)
        n2 = d2['note']
        self.assertEqual(n2['title'], a2[:24])

        # GET /api/contacts/<id>/notes sorted newest created_at first
        gn = self.client.get(f'/api/contacts/{cid}/notes')
        self.assertEqual(gn.status_code, 200)
        gnd = gn.get_json()
        self.assertEqual(gnd['count'], 2)
        self.assertEqual([n['id'] for n in gnd['notes']], [n2['id'], n1['id']])

        # CRITICAL: Deduplicating POST /api/contacts MUST preserve existing notes!
        r_dup = self.client.post('/api/contacts', json={
            'name': '清禾',
            'gender': 'female',
            'mode': 'solar',
            'year': 2005,
            'month': 2,
            'day': 8,
            'hour': 11,
            'minute': 30,
            'bazi_summary': '乙酉 戊寅 戊辰 戊午',
        })
        self.assertEqual(r_dup.status_code, 200)
        dup_data = r_dup.get_json()
        self.assertTrue(dup_data['deduplicated'])
        self.assertEqual(dup_data['contact']['id'], cid)
        self.assertEqual(dup_data['contact']['notes_count'], 2)
        self.assertEqual([n['id'] for n in dup_data['contact']['notes']], [n2['id'], n1['id']])

        # GET /api/contacts returns notes_count and notes
        listing = self.client.get('/api/contacts').get_json()
        self.assertEqual(listing['contacts'][0]['notes_count'], 2)
        self.assertEqual(len(listing['contacts'][0]['notes']), 2)

        # Delete note 1
        rd = self.client.delete(f"/api/contacts/{cid}/notes/{n1['id']}")
        self.assertEqual(rd.status_code, 200)
        self.assertEqual(rd.get_json()['count'], 1)

        # Delete non-existent note / contact -> 404
        self.assertEqual(self.client.delete(f"/api/contacts/{cid}/notes/{n1['id']}").status_code, 404)
        self.assertEqual(self.client.get('/api/contacts/missing-cid/notes').status_code, 404)
        self.assertEqual(self.client.post('/api/contacts/missing-cid/notes', json={'answer': 'hi'}).status_code, 404)

    def test_legacy_contacts_json_without_notes_field(self):
        legacy_file = os.path.join(self.tmp_dir, 'contacts.json')
        legacy_data = {
            'version': 1,
            'contacts': [
                {
                    'id': 'legacy-001',
                    'name': '旧版命例',
                    'gender': 'male',
                    'mode': 'solar',
                    'year': 1996,
                    'month': 8,
                    'day': 15,
                    'hour': 10,
                    'minute': 0,
                    'is_leap': False,
                    'sect': 2,
                    'yun_sect': 1,
                    'created_at': '2026-12-19T10:00:00.000000Z',
                    'updated_at': '2026-12-19T10:00:00.000000Z',
                }
            ],
        }
        with open(legacy_file, 'w', encoding='utf-8') as f:
            json.dump(legacy_data, f, ensure_ascii=False)

        resp = self.client.get('/api/contacts')
        self.assertEqual(resp.status_code, 200)
        c = resp.get_json()['contacts'][0]
        self.assertEqual(c['notes'], [])
        self.assertEqual(c['notes_count'], 0)

        gn = self.client.get('/api/contacts/legacy-001/notes')
        self.assertEqual(gn.status_code, 200)
        self.assertEqual(gn.get_json(), {'notes': [], 'count': 0})

    def test_notes_validation_and_verbatim_xss(self):
        c = self._create_contact('校验测试')
        cid = c['id']

        # Empty / whitespace answer rejected
        self.assertEqual(self.client.post(f'/api/contacts/{cid}/notes', json={'answer': ''}).status_code, 400)
        self.assertEqual(self.client.post(f'/api/contacts/{cid}/notes', json={'answer': '   \n\t '}).status_code, 400)
        # Answer > 50000 rejected
        self.assertEqual(self.client.post(f'/api/contacts/{cid}/notes', json={'answer': 'a' * 50001}).status_code, 400)
        # Question > 2000 rejected
        self.assertEqual(
            self.client.post(f'/api/contacts/{cid}/notes', json={'question': 'q' * 2001, 'answer': 'ok'}).status_code,
            400,
        )
        # Key points invalid type or count > 8 rejected
        self.assertEqual(
            self.client.post(f'/api/contacts/{cid}/notes', json={'answer': 'ok', 'key_points': 'not-a-list'}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(f'/api/contacts/{cid}/notes', json={'answer': 'ok', 'key_points': ['p'] * 9}).status_code,
            400,
        )

        # Verbatim XSS storage
        xss_q = '<script>alert("q")</script>'
        xss_a = '<img src=x onerror=alert("a")> & <b>bold</b>'
        xss_kp = ['<svg onload=alert(1)>要点一']
        rx = self.client.post(f'/api/contacts/{cid}/notes', json={
            'question': xss_q,
            'answer': xss_a,
            'key_points': xss_kp,
        })
        self.assertEqual(rx.status_code, 200)
        note = rx.get_json()['note']
        self.assertEqual(note['question'], xss_q)
        self.assertEqual(note['answer'], xss_a)
        self.assertEqual(note['key_points'], xss_kp)

    def test_summarize_missing_key_returns_friendly_400(self):
        c = self._create_contact('无密钥测试')
        cid = c['id']
        note = self.client.post(f'/api/contacts/{cid}/notes', json={
            'question': '事业走势如何？',
            'answer': '未来两年宜稳扎稳打，忌盲目加杠杆。',
        }).get_json()['note']

        resp = self.client.post(f"/api/contacts/{cid}/notes/{note['id']}/summarize", json={})
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data['ok'])
        self.assertIn('未检测到可用 API Key', data['error'])
        self.assertIn('API 设置', data['error'])

    def test_summarize_success_with_mock_openai_and_persistence(self):
        c = self._create_contact('要点提取测试')
        cid = c['id']
        note = self.client.post(f'/api/contacts/{cid}/notes', json={
            'question': '2026年事业与财务节奏怎么安排？',
            'answer': '2026年整体先稳后进：上半年把主业交付做扎实，避免冲动辞职；下半年8-10月有跨部门合作或副业窗口；现金流方面保留至少6个月备用金，不参与高杠杆短线投机。',
        }).get_json()['note']

        def mock_handler(req_info):
            return 200, {
                'id': 'chatcmpl-mock-1',
                'choices': [
                    {
                        'message': {
                            'role': 'assistant',
                            'content': (
                                '核心要点：\n'
                                '- **上半年守稳主业**：夯实核心交付，忌冲动裸辞\n'
                                '2. 下半年 8–10 月出现跨部门协同或副业增量窗口\n'
                                '• 现金流保留至少 6 个月备用金，远离高杠杆投机\n'
                                '4. 决策节奏先小步试错再放大投入\n'
                            ),
                        }
                    }
                ],
            }

        fake_key = 'sk-mock-local-test-key-xyz'
        with _MockOpenAIServer(mock_handler) as srv:
            resp = self.client.post(
                f"/api/contacts/{cid}/notes/{note['id']}/summarize",
                json={
                    'base_url': srv.base_url,
                    'model': 'mock-qwen',
                    'api_key': fake_key,
                },
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data['ok'])
            self.assertEqual(len(data['key_points']), 4)
            self.assertEqual(data['key_points'][0], '上半年守稳主业：夯实核心交付，忌冲动裸辞')
            self.assertEqual(data['key_points'][1], '下半年 8–10 月出现跨部门协同或副业增量窗口')
            self.assertEqual(data['key_points'][2], '现金流保留至少 6 个月备用金，远离高杠杆投机')
            self.assertEqual(data['key_points'][3], '决策节奏先小步试错再放大投入')

            # Inspect mock request sent to upstream
            self.assertEqual(len(srv.received_requests), 1)
            sent = srv.received_requests[0]
            self.assertTrue(sent['path'].endswith('/chat/completions'))
            self.assertEqual(sent['auth'], f'Bearer {fake_key}')
            self.assertFalse(sent['body']['stream'])
            self.assertEqual(sent['body']['model'], 'mock-qwen')
            self.assertEqual(sent['body']['messages'][0]['role'], 'system')
            self.assertIn('3–5 条', sent['body']['messages'][0]['content'])
            self.assertIn('2026年事业与财务节奏', sent['body']['messages'][1]['content'])

        # Verify persisted on disk
        fetched = self.client.get(f'/api/contacts/{cid}/notes').get_json()['notes'][0]
        self.assertEqual(fetched['key_points'], data['key_points'])
        self.assertGreaterEqual(fetched['updated_at'], note['updated_at'])

        # Also test JSON array response compatibility
        def json_array_handler(req_info):
            return 200, {
                'choices': [{
                    'message': {
                        'content': '```json\n["第一条干货结论", "第二条关键节点", "第三条落地动作"]\n```'
                    }
                }]
            }

        with _MockOpenAIServer(json_array_handler) as srv2:
            r2 = self.client.post(
                f"/api/contacts/{cid}/notes/{note['id']}/summarize",
                json={'base_url': srv2.base_url, 'model': 'mock-qwen', 'api_key': fake_key},
            )
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.get_json()['key_points'], ['第一条干货结论', '第二条关键节点', '第三条落地动作'])

    def test_summarize_upstream_500_and_error_redacts_api_key(self):
        c = self._create_contact('错误脱敏测试')
        cid = c['id']
        note = self.client.post(f'/api/contacts/{cid}/notes', json={
            'question': '测试上游报错',
            'answer': '一段需要提炼的解盘内容。',
        }).get_json()['note']

        secret_key = 'sk-super-secret-must-never-leak-778899'

        def failing_handler(req_info):
            # Malicious upstream echoes Authorization token back in 500 body
            return 500, {'error': f'upstream failure with token {secret_key}'}

        with _MockOpenAIServer(failing_handler) as srv:
            resp = self.client.post(
                f"/api/contacts/{cid}/notes/{note['id']}/summarize",
                json={'base_url': srv.base_url, 'model': 'mock-qwen', 'api_key': secret_key},
            )
            self.assertEqual(resp.status_code, 502)
            raw_text = resp.get_data(as_text=True)
            data = resp.get_json()
            self.assertFalse(data['ok'])
            self.assertIn('HTTP 500', data['error'])
            # Zero API key echo!
            self.assertNotIn(secret_key, raw_text)
            self.assertIn('***', data['error'])

        # Connection refused / unreachable port -> friendly 502 & zero key echo
        resp_conn = self.client.post(
            f"/api/contacts/{cid}/notes/{note['id']}/summarize",
            json={'base_url': 'http://127.0.0.1:1/v1', 'model': 'mock-qwen', 'api_key': secret_key},
        )
        self.assertEqual(resp_conn.status_code, 502)
        self.assertNotIn(secret_key, resp_conn.get_data(as_text=True))
        self.assertIn('超时或网络异常', resp_conn.get_json()['error'])


if __name__ == '__main__':
    unittest.main()
