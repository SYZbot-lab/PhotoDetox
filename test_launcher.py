"""Test a fresh checkout and browser handoff without opening a window or an account."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class Handoff(unittest.TestCase):
    def test_handoff(self):
        with tempfile.TemporaryDirectory(prefix="PhotoDetox 启动 ") as tmp:
            directory = Path(tmp).resolve()
            script = directory / 'Start.command'
            # Simulate macOS prerequisites and capture only the open command arguments.
            code = (ROOT/'Start.command').read_text()
            code = code.replace('$(uname -s)', 'Darwin').replace('$(/usr/bin/sw_vers -productVersion)', '15.0')
            code = code.replace('/usr/bin/xcrun ', '/usr/bin/true ').replace('/usr/bin/open ', './mock-open ')
            script.write_text(code)
            (directory/'requirements.txt').write_text('')
            (directory/'fast_vision.swift').write_text('')
            def mock(name, body):
                path = directory/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('#!/bin/sh\n'+body+'\n')
                path.chmod(0o700)
            mock('mock-open', """printf '%s\\n' "$@" > opened""")
            def run(*args):
                return subprocess.run(['/bin/zsh','-f',str(script),*args],cwd=directory,
                                      stdin=subprocess.DEVNULL,capture_output=True,text=True)
            self.assertIn('SETUP_NEEDED',run('--check').stdout)
            self.assertFalse((directory/'.photodetox').exists())
            mock('.photodetox/env/bin/python', """[ "$2" = "-c" ] || exit 31""")
            stamp = subprocess.check_output(['/usr/bin/shasum','-a','256','requirements.txt'],cwd=directory)
            (directory/'.photodetox/ready').write_bytes(stamp)
            mock('.photodetox/vision','exit 0')
            import platform
            version=stamp.decode().strip().replace('requirements.txt','fast_vision.swift')+' '+platform.machine()+' '
            (directory/'.photodetox/vision.version').write_text(version+'\n')
            self.assertIn('READY',run('--prepare').stdout)
            self.assertNotEqual(run('--bad').returncode,0)
            mock('.photodetox/env/bin/python', """[ "$2" = "-c" ] && exit 0
[ "$2" = web_start.py ] || exit 31
echo "HANDOFF browser" """)
            for args in ([],['--agent']):
                launch=run(*args)
                self.assertEqual(launch.returncode,0)
                self.assertIn('HANDOFF browser',launch.stdout)
                self.assertFalse((directory/'opened').exists())
            mock('.photodetox/env/bin/python', """[ "$2" = "-c" ] || exit 31""")
            failed=run('--agent')
            self.assertNotEqual(failed.returncode,0)
            self.assertNotIn('HANDOFF',failed.stdout)


if __name__ == '__main__':
    unittest.main()
