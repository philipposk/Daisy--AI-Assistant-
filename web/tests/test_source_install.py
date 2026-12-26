"""Execute the website's actual install block against a local synthetic git remote."""
import os
import re
import subprocess as sp
import tempfile
import unittest
from pathlib import Path
from html.parser import HTMLParser

WEB = Path(__file__).resolve().parents[1]
REMOTE = "https://github.com/philipposk/Daisy--AI-Assistant-"
RELEASE = "Daisy -AI Assistant- 1.6"

class FirstCode(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_code = False
        self.blocks = []
    def handle_starttag(self, tag, attrs):
        if tag == 'code':
            self.in_code = True
            self.blocks.append('')
    def handle_endtag(self, tag):
        if tag == 'code':
            self.in_code = False
    def handle_data(self, data):
        if self.in_code:
            self.blocks[-1] += data

def command():
    if html := os.environ.get("DAISY_HOME_HTML"):
        p = FirstCode()
        p.feed(Path(html).read_text())
        return next(v for v in p.blocks if 'git clone ' in v)
    raw = (WEB / "src/app/page.tsx").read_text()
    block = re.search(r'<code>\{`(git clone .*?)`\}</code>', raw, re.S).group(1)
    return block.replace('\\\\', '\\')

def executable(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + lines + "\n")
    path.chmod(0o755)

class Install(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.cwd = base/"test user's workspace"
        self.cwd.mkdir()
        self.remote = base/'mock upstream'
        self.remote.mkdir()
        self.log = base/'calls'
        self.log.touch()
        self.tools = base/'fake tools'
        self.env = {**os.environ, "CAPTURE":str(self.log),
                    "PATH":str(self.tools)+os.pathsep+os.environ['PATH'],
                    "GIT_CONFIG_NOSYSTEM":"1", "GIT_CONFIG_GLOBAL":"/dev/null",
                    "GIT_CONFIG_COUNT":"1","GIT_CONFIG_KEY_0":"url."+self.remote.as_uri()+".insteadOf",
                    "GIT_CONFIG_VALUE_0":REMOTE, "GIT_ALLOW_PROTOCOL":"file"}
        for n in ['python3','open']:
            executable(self.tools/n, 'echo "unexpected '+n+'" >> "$CAPTURE"; exit 91')
        executable(self.cwd/'setup.sh', 'echo "UNRELATED SCRIPT" >> "$CAPTURE"; exit 90')
        self.git("init","-q")
        (self.remote/"README.md").write_text("offline synthetic fixture")
    def git(self,*args):
        return sp.run(["git","-c","user.email=daisy@example.invalid","-c","user.name=Fixture",*args],
                      cwd=self.remote,env=self.env,check=True,capture_output=True)
    def run_page(self,setup_status=0,release=True,unavailable=False):
        if release:
            directory = self.remote/RELEASE
            executable(directory/'setup.sh', f'echo "setup:$(basename "$PWD")" >> "$CAPTURE"; exit {setup_status}')
            executable(directory/'venv/bin/python', 'echo "app:$(basename "$PWD"):$*" >> "$CAPTURE"')
            (directory/'daisy_app.py').write_text('# synthetic launcher')
        self.git('add','.')
        self.git('commit','-qm','fixture')
        if unavailable:
            self.env["GIT_CONFIG_KEY_0"] = "url."+self.remote.with_name('absent').as_uri()+".insteadOf"
        return sp.run(["/bin/sh","-c",command()],cwd=self.cwd,env=self.env,capture_output=True,text=True)
    def test_clean_checkout_and_venv_launcher(self):
        proc=self.run_page()
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(self.log.read_text().splitlines(),[f"setup:{RELEASE}",f"app:{RELEASE}:daisy_app.py --port 5188"])
    def test_failed_clone_stops_immediately(self):
        self.assertNotEqual(self.run_page(unavailable=True).returncode,0)
        self.assertEqual(self.log.read_text(),'')
    def test_missing_release_does_not_run_unrelated_setup(self):
        self.assertNotEqual(self.run_page(release=False).returncode,0)
        self.assertEqual(self.log.read_text(),'')
    def test_failed_setup_does_not_launch(self):
        self.assertNotEqual(self.run_page(setup_status=8).returncode,0)
        self.assertEqual(self.log.read_text().splitlines(),[f"setup:{RELEASE}"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
