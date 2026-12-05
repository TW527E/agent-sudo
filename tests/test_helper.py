"""Unprivileged tests for agent-sudo-helper: python3 -m unittest discover tests"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELPER_PATH = os.path.join(ROOT, "agent-sudo-helper")


def load_helper():
    loader = importlib.machinery.SourceFileLoader("agent_sudo_helper", HELPER_PATH)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


h = load_helper()


class TTL(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(h.parse_ttl("90m"), 5400)
        self.assertEqual(h.parse_ttl("2h"), 7200)
        self.assertEqual(h.parse_ttl("1d"), 86400)
        self.assertEqual(h.parse_ttl("60s"), 60)

    def test_invalid(self):
        for bad in ("", "0m", "59s", "31d", "2x", "-1h", "1h30m", " 1h", "1h\n", "１h"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                h.parse_ttl(bad)

    def test_fmt(self):
        self.assertEqual(h.fmt_secs(5400), "1h30m")
        self.assertEqual(h.fmt_secs(30), "30s")
        self.assertEqual(h.fmt_secs(-5), "0s")


class Grants(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = h.GRANT_DIR
        h.GRANT_DIR = self.tmp.name
        h.log = lambda msg: None
        self.pid = os.getpid()
        self.start = h.stat_fields(self.pid)[1]
        self.exe = h.proc_exe(self.pid)

    def tearDown(self):
        h.GRANT_DIR = self.old
        self.tmp.cleanup()

    def put(self, **kw):
        data = {"uid": os.getuid(), "exe": self.exe, "exe_id": h.exe_id(self.pid),
                "granted": int(time.time()), "expires": None, "boot_deadline": None}
        data.update(kw)
        h.write_grant(h.grant_path(self.pid, self.start), data)

    def test_roundtrip_and_ancestor(self):
        self.put()
        pid, start, g = h.granted_ancestor(os.getuid())
        self.assertEqual((pid, start), (self.pid, self.start))
        self.assertEqual(g["exe"], self.exe)
        self.assertEqual(h.granted_ancestor(os.getuid() + 1), (None, None, None))

    def test_expired_grant_is_ignored_and_pruned(self):
        self.put(expires=int(time.time()) - 1)
        self.assertEqual(h.granted_ancestor(os.getuid()), (None, None, None))
        h.prune()
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_exe_change_invalidates(self):
        self.put(exe_id=[0, 1])
        self.assertEqual(h.granted_ancestor(os.getuid()), (None, None, None))

    def test_empty_exe_rejected(self):
        self.put(exe="", exe_id=None)
        self.assertEqual(h.granted_ancestor(os.getuid()), (None, None, None))

    def test_boot_deadline_beats_wall_clock(self):
        # Wall-clock expiry far in the future, but the monotonic deadline passed.
        self.put(expires=int(time.time()) + 3600, boot_deadline=h.boottime() - 1)
        self.assertEqual(h.granted_ancestor(os.getuid()), (None, None, None))
        self.put(expires=int(time.time()) - 3600, boot_deadline=h.boottime() + 3600)
        self.assertIsNotNone(h.granted_ancestor(os.getuid())[0])

    def test_lock_is_exclusive(self):
        fd = h.lock()
        try:
            import fcntl
            fd2 = os.open(os.path.join(self.tmp.name, h.LOCK_NAME), os.O_RDWR)
            with self.assertRaises(BlockingIOError):
                fcntl.flock(fd2, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.close(fd2)
        finally:
            os.close(fd)
        h.prune()  # lock file must survive pruning
        self.assertIn(h.LOCK_NAME, os.listdir(self.tmp.name))

    def test_dead_process_pruned(self):
        h.write_grant(os.path.join(self.tmp.name, "999999999-1"), {"uid": 0, "exe": "x", "granted": 0, "expires": None})
        h.prune()
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_legacy_format(self):
        with open(h.grant_path(self.pid, self.start), "w") as f:
            f.write(f"{os.getuid()}\n{self.exe}\n123\n")
        pid, _, g = h.granted_ancestor(os.getuid())
        self.assertEqual(pid, self.pid)
        self.assertIsNone(g["expires"])

    def test_garbage_file(self):
        with open(h.grant_path(self.pid, self.start), "w") as f:
            f.write("")
        self.assertEqual(h.granted_ancestor(os.getuid()), (None, None, None))
        h.prune()  # must not crash
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_prune_tolerates_concurrent_unlink(self):
        self.put(expires=1)
        real = h.read_grant

        def racing(path):
            g = real(path)
            os.unlink(path)  # another helper removed it meanwhile
            return g
        h.read_grant = racing
        try:
            h.prune()
        finally:
            h.read_grant = real

    def test_grants_of(self):
        self.put()
        gs = h.grants_of(os.getuid())
        self.assertEqual([g["pid"] for g in gs], [self.pid])


class Ancestors(unittest.TestCase):
    def test_reaches_self(self):
        chain = [p for p, _ in h.ancestors(os.getpid())]
        self.assertEqual(chain[0], os.getpid())
        self.assertNotIn(1, chain)

    def test_vanished(self):
        self.assertEqual(list(h.ancestors(999999999)), [])

    def test_recycled_parent_not_followed(self):
        # child 100 -> parent 50. While walking, 100 is reparented (50 died and
        # its pid was reused by an unrelated process): the walk must stop.
        calls = {"n": 0}
        table = {100: (50, "s100"), 50: (7, "s50"), 7: (1, "s7")}

        def fake(pid):
            if pid == 100:
                calls["n"] += 1
                if calls["n"] > 1:
                    return (1, "s100")  # reparented to init
            return table[pid]
        real = h.stat_fields
        h.stat_fields = fake
        try:
            self.assertEqual([p for p, _ in h.ancestors(100)], [100])
        finally:
            h.stat_fields = real

    def test_stable_chain(self):
        table = {100: (50, "a"), 50: (7, "b"), 7: (1, "c")}
        real = h.stat_fields
        h.stat_fields = lambda pid: table[pid]
        try:
            self.assertEqual(list(h.ancestors(100)), [(100, "a"), (50, "b"), (7, "c")])
        finally:
            h.stat_fields = real


class Config(unittest.TestCase):
    def test_parse(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("# c\n\n  /usr/bin/a  \n   # indented comment\n/opt/*/b\n")
        try:
            self.assertEqual(h.allowed_exes(f.name), ["/usr/bin/a", "/opt/*/b"])
        finally:
            os.unlink(f.name)


class Exec(unittest.TestCase):
    def test_sigpipe_default(self):
        # The helper exec()s the command; cp copies its own /proc/self/status.
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "status")
            prog = (f"import importlib.machinery,importlib.util;"
                    f"l=importlib.machinery.SourceFileLoader('m',{HELPER_PATH!r});"
                    f"s=importlib.util.spec_from_loader('m',l);m=importlib.util.module_from_spec(s);l.exec_module(m);"
                    f"m.exec_command('/usr/bin/cp',['cp','/proc/self/status',{out!r}],{{}})")
            subprocess.run([sys.executable, "-I", "-c", prog], check=True)
            with open(out) as f:
                fields = dict(l.split(":\t", 1) for l in f.read().splitlines() if ":\t" in l)
        self.assertFalse(int(fields["SigIgn"], 16) & (1 << 12), "SIGPIPE still ignored")

    def test_umask_not_changed(self):
        tmp = tempfile.TemporaryDirectory()
        old_dir, h.GRANT_DIR = h.GRANT_DIR, os.path.join(tmp.name, "g")
        old_mask = os.umask(0o022)
        try:
            h.setup_grant_dir()
            self.assertEqual(os.umask(0o022), 0o022)
        except SystemExit:
            pass  # not root: ownership check refuses, umask still restored
        finally:
            self.assertEqual(os.umask(old_mask), 0o022)
            h.GRANT_DIR = old_dir
            tmp.cleanup()


class CLI(unittest.TestCase):
    def helper(self, *args):
        return subprocess.run([sys.executable, "-I", HELPER_PATH, *args], capture_output=True, text=True)

    def test_unprivileged_refused(self):
        if os.geteuid() == 0:
            self.skipTest("root")
        for cmd in (["run", "--", "true"], ["status"], ["grant", "x", "1"], ["revoke", "--all"]):
            r = self.helper(*cmd)
            self.assertEqual(r.returncode, 126, cmd)

    def test_version(self):
        self.assertIn(h.VERSION, self.helper("version").stdout)

    def test_wrapper_rejects_bad_ttl(self):
        w = os.path.join(ROOT, "agent-sudo")
        for args in (["grant", "--ttl", "2x"], ["grant", "--ttl", "59s"], ["grant", "--ttl", "31d"], ["grant", "--ttl", "1m", "--ttl", "1d"], ["grant", "--bogus"]):
            r = subprocess.run(["bash", w, *args], capture_output=True, text=True)
            self.assertEqual(r.returncode, 64, args)

    def test_wrapper_syntax(self):
        subprocess.run(["bash", "-n", os.path.join(ROOT, "agent-sudo")], check=True)
        subprocess.run(["bash", "-n", os.path.join(ROOT, "install.sh")], check=True)


if __name__ == "__main__":
    unittest.main()
