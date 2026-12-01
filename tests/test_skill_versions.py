import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database import connect
from skill_runtime import begin_skill
from skills.versions import skill_version
from task_runtime import begin_task
from skills.skill_structure import BUSINESS_SKILLS


class SkillVersions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.temp.name) / 'versions.db')

    def tearDown(self):
        self.temp.cleanup()

    def test_each_business_skill_declares_semantic_version(self):
        for name in BUSINESS_SKILLS:
            self.assertEqual(skill_version(name), '1.0.0')

    def test_new_run_records_manifest_version(self):
        with connect(self.path) as db:
            task_id = begin_task(db, 'test')
            begin_skill(db, task_id, BUSINESS_SKILLS[0], {})
            self.assertEqual(db.execute('SELECT skill_version FROM skill_runs').fetchone()[0], '1.0.0')
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 32)

    def test_migration_marks_legacy_version_unknown(self):
        with sqlite3.connect(self.path) as db:
            db.execute('''CREATE TABLE task_runs(task_id TEXT PRIMARY KEY,
                task_type TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL)''')
            db.execute('''CREATE TABLE skill_runs(skill_run_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL REFERENCES task_runs(task_id),
                skill_name TEXT NOT NULL,input_json TEXT NOT NULL,output_json TEXT,
                status TEXT NOT NULL,created_at TEXT NOT NULL,finished_at TEXT)''')
            db.execute('''INSERT INTO task_runs(task_id,task_type,status,created_at)
                VALUES('old-task','test','completed','2026-01-01T00:00:00Z')''')
            db.execute('''INSERT INTO skill_runs(skill_run_id,task_id,skill_name,input_json,status,created_at)
                VALUES('old-run','old-task','01-market-icp','{}','completed','2026-01-01T00:00:00Z')''')
            db.execute('PRAGMA user_version=13')
        with connect(self.path) as db:
            self.assertEqual(db.execute('SELECT skill_version FROM skill_runs').fetchone()[0], '0.0.0')


if __name__ == '__main__':
    unittest.main()
