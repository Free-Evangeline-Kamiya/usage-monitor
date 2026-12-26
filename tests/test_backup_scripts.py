import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "deploy" / "backup"


class BackupScriptsTest(unittest.TestCase):
    def test_round_trip_and_wrong_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.db"
            key = root / "backup.key"
            key.write_text("dummy-key\n")
            db = sqlite3.connect(source)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE usage (value INTEGER)")
            db.execute("INSERT INTO usage VALUES (42)")
            db.commit()
            backup = subprocess.check_output(
                [SCRIPTS / "backup-sqlite.sh", source, key, root], text=True
            ).strip()
            db.close()

            restore = SCRIPTS / "restore-sqlite.sh"
            dest = root / "restored.db"
            subprocess.run([restore, backup, key, dest], check=True)
            restored = sqlite3.connect(dest)
            try:
                self.assertEqual(restored.execute("SELECT * FROM usage").fetchall(), [(42,)])
            finally:
                restored.close()

            key.write_text("wrong-key\n")
            failed = root / "failed.db"
            result = subprocess.run([restore, backup, key, failed], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(failed.exists())
