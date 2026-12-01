import json, os, sys, tempfile, unittest, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import atron_ext as x


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.f = os.path.join(self.d, "panels.json")

    def test_atomic_roundtrip_and_bak(self):
        x.atomic_write(self.f, [1]); x.atomic_write(self.f, [2])
        self.assertEqual(x.safe_read(self.f, None), [2])
        self.assertEqual(json.load(open(self.f + ".bak")), [1])
        self.assertEqual(oct(os.stat(self.f).st_mode & 0o777), "0o600")

    def test_corrupt_recovers_from_bak(self):
        x.atomic_write(self.f, [1]); x.atomic_write(self.f, [2])
        open(self.f, "w").write("{broken")
        self.assertEqual(x.safe_read(self.f, []), [1])

    def test_corrupt_without_bak_is_quarantined_not_lost(self):
        open(self.f, "w").write("{broken")
        self.assertEqual(x.safe_read(self.f, []), [])
        self.assertTrue(any(n.startswith("panels.json.corrupt-") for n in os.listdir(self.d)))

    def test_password_encryption(self):
        ps = [{"id": "a", "url": "u", "username": "n", "password": "secret"}]
        enc = x.encrypt_panels(ps, self.d)
        self.assertNotIn("secret", json.dumps(enc))
        self.assertEqual(x.decrypt_panels(enc, self.d)[0]["password"], "secret")

    def test_backup_rotation_and_exclusions(self):
        open(os.path.join(self.d, "settings.json"), "w").write("{}")
        open(os.path.join(self.d, ".secret.key"), "w").write("k")
        x.BACKUP_KEEP = 2
        import time
        for _ in range(4):
            p = x.make_backup(self.d); time.sleep(1.1)
        names = zipfile.ZipFile(p).namelist()
        self.assertIn("settings.json", names)
        self.assertNotIn(".secret.key", names)
        self.assertEqual(len(os.listdir(os.path.join(self.d, "backups"))), 2)

    def test_version_compare(self):
        self.assertTrue(x.newer_version("v1.3.0", "1.2.0"))
        self.assertFalse(x.newer_version("v1.2.0", "1.2.0"))
        self.assertFalse(x.newer_version("garbage", "1.2.0"))


if __name__ == "__main__":
    unittest.main()
