"""Offline integration checks for the pinned pyicloud client. Synthetic data only."""
import tempfile
import unittest
from unittest.mock import patch

from requests import Response

from cloud import AutoRegionService, account_region


def apple_reply(code=None):
    reply = Response()
    reply.status_code = 200
    reply._content = b'{"hsaTrustedBrowser":true,"webservices":{}}'
    if code is not None:
        reply.headers['X-Apple-ID-Account-Country'] = code
    return reply


class RegionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('requests.sessions.Session.send',
                                side_effect=AssertionError('network disabled')))
        profile = self.enterContext(tempfile.TemporaryDirectory())
        self.api = AutoRegionService('sample@example.invalid', authenticate=False,
                                     cookie_directory=profile, refresh_interval=None,
                                     china_mainland=False, with_family=False)
        self.ask = self.enterContext(patch('cloud.ask', side_effect=AssertionError('unexpected question')))
        self.post = self.enterContext(patch.object(self.api.session, 'post', return_value=apple_reply()))

    def verified(self, code):
        reply = apple_reply(code)
        reply.headers['X-Apple-Session-Token'] = 'synthetic'
        self.api.session._update_session_data(reply)

    def assert_route(self, suffix):
        home = 'https://www.icloud.com' + suffix
        self.assertEqual(self.post.call_args.args[0],
                         'https://setup.icloud.com' + suffix + '/setup/ws/1/accountLogin')
        self.assertEqual(self.api.session.headers['Origin'], home)
        self.assertEqual(self.api.session.headers['Referer'], home + '/')
        self.assertEqual(self.api.is_china_mainland, bool(suffix))

    def test_codes(self):
        for code in ('CN', 'chn', ' cn '):
            self.assertEqual(account_region(code), 'cn')
        for code in ('US', 'USA', 'hk', 'HKG', 'MAC', 'TW', 'JP', 'CAN'):
            self.assertEqual(account_region(code), 'global')
        for code in (None, '', 'ZZ', 'ZZZ', '中文', 'cn.example', 'CN-US', 1):
            self.assertIsNone(account_region(code))

    def test_fresh_mainland_session(self):
        def sign_in(**kwargs):
            self.post.assert_not_called()
            self.verified('CHN')
            return False
        with patch.object(self.api, '_srp_authentication', side_effect=sign_in) as sign_in_mock:
            self.api.authenticate()
            sign_in_mock.assert_called_once()
        self.post.assert_called_once()
        self.assert_route('.cn')

    def test_global_session(self):
        self.verified('HKG')
        self.api._authenticate_with_token()
        self.post.assert_called_once()
        self.assert_route('')

    def test_deferred_two_factor_sign_in(self):
        def needs_code(**kwargs):
            self.api._requires_mfa = True
            return False
        with patch.object(self.api, '_srp_authentication', side_effect=needs_code):
            self.api.authenticate()
        self.post.assert_not_called()
        self.assertTrue(self.api.requires_2fa)
        self.verified('CN')
        with patch.object(self.api.session, 'get', return_value=apple_reply()):
            self.assertTrue(self.api.trust_session())
        self.post.assert_called_once()
        self.assert_route('.cn')

    def test_missing_region_prompts_once(self):
        self.verified(None)
        self.ask.side_effect = ['1']
        self.api._authenticate_with_token()
        self.api._authenticate_with_token()
        self.ask.assert_called_once()
        self.assert_route('.cn')

    def test_unknown_region_does_not_guess(self):
        self.verified('ZZ')
        self.ask.side_effect = ['invalid', '2']
        self.api._authenticate_with_token()
        self.assertEqual(self.ask.call_count, 2)
        self.assert_route('')

    def test_cancel_before_setup(self):
        self.verified(None)
        self.ask.side_effect = ['']
        with self.assertRaises(KeyboardInterrupt):
            self.api._authenticate_with_token()
        self.post.assert_not_called()

    def test_no_region_retry_on_failure(self):
        self.verified('CHN')
        self.post.side_effect = OSError('simulated failure')
        with self.assertRaises(OSError):
            self.api._authenticate_with_token()
        self.post.assert_called_once()
        self.assert_route('.cn')


class LoginMessages(unittest.TestCase):
    def setUp(self):
        from contextlib import redirect_stdout
        from io import StringIO
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch('requests.sessions.Session.send', side_effect=AssertionError))
        self.client = self.enterContext(patch('cloud.AutoRegionService'))
        self.ask = self.enterContext(patch('cloud.ask', side_effect=['example','secret','123456']))
        self.api = self.client.return_value
        self.api.requires_2fa = True
        self.api.requires_2sa = False

    def check_failure(self, message):
        from cloud import library
        with self.assertRaisesRegex(RuntimeError, message) as raised:
            list(library())
        self.assertNotIn('secret', str(raised.exception))
        self.client.assert_called_once()

    def test_cancel(self):
        from cloud import library
        def decline(prompt):
            for warning in ('非官方接口', '服务条款', '账户访问可能受限', '同步删除'):
                self.assertIn(warning, self.output.getvalue())
            return ''
        self.ask.side_effect = decline
        with self.assertRaises(KeyboardInterrupt):
            list(library())
        self.client.assert_not_called()

    def test_network(self):
        from requests.exceptions import Timeout
        self.client.side_effect = Timeout('secret')
        self.check_failure('网络')

    def test_login(self):
        self.client.side_effect = ValueError('secret')
        self.check_failure('未能登录')

    def test_delivery(self):
        self.api.request_2fa_code.return_value = False
        self.check_failure('未能发送')
        self.api.validate_2fa_code.assert_not_called()

    def test_security_key(self):
        self.api.request_2fa_code.return_value = False
        self.api.two_factor_delivery_method = 'security_key'
        self.check_failure('暂不支持')

    def test_code(self):
        self.api.validate_2fa_code.return_value = False
        self.check_failure('验证码未通过')
        self.api.logout.assert_called_once()

    def test_read(self):
        self.api.photos.all.__iter__.side_effect = ValueError('secret')
        self.check_failure('读取照片失败')
        self.api.logout.assert_called_once()


if __name__ == '__main__':
    unittest.main()
