import csv
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP.parent / 'src'))
from student_progress.loader import load_data
from student_progress.report import build_report


class DemoDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data(APP / 'data')
        cls.payload = json.loads((APP / 'src/generated/demo.json').read_text(encoding='utf-8'))
        cls.tables = {}
        for path in (APP / 'data').glob('*.csv'):
            with path.open(encoding='utf-8', newline='') as file:
                cls.tables[path.stem] = list(csv.DictReader(file))

    def test_all_nine_tables_are_populated_with_unique_ids(self):
        self.assertEqual(len(self.tables), 9)
        self.assertGreater(sum(map(len, self.tables.values())), 7000)
        for name, rows in self.tables.items():
            self.assertTrue(rows, name)
            if 'id' in rows[0]:
                self.assertEqual(len(rows), len({r['id'] for r in rows}), name)
            self.assertEqual(len(rows), self.payload['meta']['counts'][name])

    def test_references_and_roles_are_consistent(self):
        ids = {name: {r['id'] for r in rows} for name, rows in self.tables.items() if 'id' in rows[0]}
        for table, field, target in [
            ('class', 'teacher_id', 'user'), ('class_user_link', 'class_id', 'class'),
            ('class_user_link', 'user_id', 'user'), ('test_task_link', 'test_id', 'test'),
            ('test_task_link', 'task_id', 'task'), ('test_class_user_link', 'test_id', 'test'),
            ('test_class_user_link', 'class_id', 'class'), ('test_class_user_link', 'user_id', 'user'),
            ('test_attempt', 'assignment_id', 'test_class_user_link'),
            ('task_attempt', 'test_attempt_id', 'test_attempt'), ('task_attempt', 'task_id', 'task'),
        ]:
            for row in self.tables[table]:
                self.assertIn(row[field], ids[target], f'{table}.{field}')
        for row in self.tables['class']:
            self.assertEqual(self.data['users_by_id'][row['teacher_id']]['role'], 'teacher')
        memberships = {(r['user_id'], r['class_id']) for r in self.tables['class_user_link']}
        self.assertEqual(len(memberships), len(self.tables['class_user_link']))
        for row in self.tables['test_class_user_link']:
            self.assertIn((row['user_id'], row['class_id']), memberships)

    def test_every_browser_report_matches_the_original_python_calculation(self):
        for exported in self.payload['reports']:
            user = exported['user']
            expected = build_report(self.data, user['user_id'], user['class_id'])
            self.assertEqual(exported['user'], expected['user'])
            self.assertEqual(exported['progress'], expected['progress'])
            self.assertEqual(len(exported['tests']), len(expected['tests']))
            for actual, baseline in zip(exported['tests'], expected['tests']):
                self.assertEqual({key: actual[key] for key in baseline}, baseline)
                self.assertEqual(sum(t['correct'] is True for t in actual['tasks']), actual['tasks_correct'])
                self.assertEqual(len(actual['tasks']), actual['tasks_total'])

    def test_demo_covers_empty_progress_retries_and_all_work_states(self):
        reports = self.payload['reports']
        self.assertTrue(any(r['progress']['accuracy_average_percent'] is None for r in reports))
        works = [t for r in reports for t in r['tests']]
        self.assertEqual({w['status'] for w in works}, {'completed', 'in_progress', 'not_started'})
        self.assertTrue(any(len(w['attempts']) > 1 for w in works))
        self.assertTrue(all(len([c for c in self.payload['classes'] if c['teacher_id'] == u['id']]) == 2
                            for u in self.payload['users'] if u['role'] == 'teacher'))


if __name__ == '__main__':
    unittest.main()
