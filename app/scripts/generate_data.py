"""Воспроизводимые вымышленные CSV и JSON для визуального демо.

Запуск из app/: python3 scripts/generate_data.py
Расчёты выполняются исходным student_progress.report, а не дублируются в JS.
"""
import csv
import json
import random
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP.parent / 'src'))
from student_progress.loader import load_data
from student_progress.report import build_report

HEADERS = {
    'user': ['id', 'role', 'first_name', 'last_name'],
    'class': ['id', 'name', 'teacher_id'],
    'class_user_link': ['class_id', 'user_id'],
    'test': ['id', 'title'],
    'task': ['id', 'title'],
    'test_task_link': ['test_id', 'task_id', 'order_number'],
    'test_class_user_link': ['id', 'test_id', 'class_id', 'user_id', 'assigned_at'],
    'test_attempt': ['id', 'assignment_id', 'status', 'started_at', 'finished_at'],
    'task_attempt': ['id', 'test_attempt_id', 'task_id', 'is_correct'],
}
TOPICS = ['Обыкновенные дроби', 'Линейные уравнения', 'Проценты и пропорции',
          'Степени и корни', 'Геометрия на плоскости', 'Функции и графики',
          'Системы уравнений', 'Итоговая работа']
QUESTIONS = [
    ['Вычислите 1/2 + 1/4', 'Сократите дробь 12/18', 'Вычислите 3/4 − 1/6',
     'Найдите 2/5 от 35', 'Вычислите 7/8 ÷ 7/16', 'Сравните 5/7 и 3/4'],
    ['Решите x + 7 = 19', 'Решите 3x = 24', 'Решите 2x − 5 = 13',
     'Решите 4(x − 2) = 20', 'Решите 5x + 3 = 2x + 18', 'Решите x/3 + 2 = 7'],
    ['Найдите 15% от 200', 'Найдите число, 20% которого равны 30',
     'Товар стоит 800 рублей. Найдите цену со скидкой 10%', 'Решите пропорцию x/6 = 5/3',
     'На сколько процентов 60 больше 50?', 'Найдите 125% от 80'],
    ['Вычислите 2⁵', 'Вычислите √144', 'Упростите a³ · a⁴',
     'Вычислите 5² − 3²', 'Вычислите √(9 · 16)', 'Решите x² = 49'],
    ['Найдите периметр квадрата со стороной 7', 'Найдите площадь прямоугольника 4 × 9',
     'Два угла треугольника равны 35° и 65°. Найдите третий',
     'Найдите гипотенузу прямоугольного треугольника с катетами 6 и 8',
     'Найдите площадь треугольника с основанием 12 и высотой 5',
     'Найдите длину окружности радиуса 3. Ответ выразите через π'],
    ['Найдите y при x = 3, если y = 2x + 1', 'При каком x функция y = 3x − 9 равна нулю?',
     'Принадлежит ли точка (2; 5) графику y = 2x + 1?', 'Найдите угловой коэффициент y = −4x + 7',
     'Найдите точку пересечения y = x + 2 с осью Oy', 'Найдите y при x = −2, если y = x²'],
    ['Решите систему: x + y = 7, x − y = 1', 'Решите систему: 2x + y = 8, y = 2',
     'Решите систему: x + 2y = 10, x = 4', 'Решите систему: x + y = 9, 2x − y = 3',
     'Решите систему: 3x + y = 11, x − y = 1', 'Решите систему: 2x + 3y = 16, x + y = 6'],
    ['Вычислите 3/5 + 7/10', 'Решите 5x − 8 = 17', 'Найдите 35% от 160',
     'Вычислите √81 + 2³', 'Найдите площадь квадрата с периметром 28',
     'Найдите x, если y = 4x − 3 и y = 13'],
]


def generate():
    rng = random.Random(20261231)
    tables = {name: [] for name in HEADERS}

    def add(name, *values):
        tables[name].append(dict(zip(HEADERS[name], map(str, values))))

    teachers = [('Дмитрий', 'Королёв'), ('Елена', 'Петрова'), ('Михаил', 'Орлов'),
                ('Ольга', 'Белова'), ('Андрей', 'Волков')]
    for i, (first, last) in enumerate(teachers):
        add('user', f'u-{900+i}', 'teacher', first, last)
    for i in range(10):
        add('class', f'c-{10+i}', f'{7+i//4}{"АБВГ"[i%4]} · Математика', f'u-{900+i//2}')

    female = ['Анна', 'Вера', 'Мария', 'Алиса', 'Софья', 'Полина', 'Дарья', 'Ева', 'Ксения', 'Виктория']
    male = ['Борис', 'Иван', 'Артём', 'Лев', 'Максим', 'Даниил', 'Никита', 'Марк', 'Матвей', 'Тимофей']
    lastnames = ['Смирнов', 'Соколов', 'Иванов', 'Кузнецов', 'Попов', 'Морозов',
                 'Новиков', 'Фёдоров', 'Лебедев', 'Егоров', 'Медведев', 'Зайцев']
    for i in range(120):
        first = female[(i//2)%10] if i%2 == 0 else male[(i//2)%10]
        last = lastnames[(i//10)%12] + ('а' if i%2 == 0 else '')
        if i < 3:
            first, last = [('Анна', 'Смирнова'), ('Борис', 'Иванов'), ('Вера', 'Соколова')][i]
        add('user', f'u-{101+i}', 'student', first, last)
        add('class_user_link', f'c-{10+i//12}', f'u-{101+i}')
        if i%12 == 0:
            # Один ученик в паре классов: интерфейс должен учитывать несколько классов.
            add('class_user_link', f'c-{10+(i//12 ^ 1)}', f'u-{101+i}')

    topic_by_test = {}
    for topic, title in enumerate(TOPICS):
        for variant in range(3):
            test_id = f't-{topic*3+variant+1:02}'
            add('test', test_id, f'{title} · вариант {variant+1}')
            topic_by_test[test_id] = title
            for position in range(6):
                task_id = f'q-{topic*18+variant*6+position+1:03}'
                # Варианты меняют порядок вопросов; это не разные уровни сложности.
                add('task', task_id, QUESTIONS[topic][(position+variant*2)%6])
                add('test_task_link', test_id, task_id, position+1)

    base = datetime(2026, 11, 9, 9, tzinfo=timezone(timedelta(hours=3)))
    for member in tables['class_user_link']:
        student = int(member['user_id'][2:]) - 101
        classroom = int(member['class_id'][2:]) - 10
        completed_count = 0 if student%12 == 11 else 3 + student%6
        for topic in range(8):
            assignment_id = f'a-{len(tables["test_class_user_link"])+1:04}'
            test_id = f't-{topic*3+classroom%3+1:02}'
            assigned = base + timedelta(days=topic*5)
            add('test_class_user_link', assignment_id, test_id, member['class_id'],
                member['user_id'], assigned.isoformat())
            if topic > completed_count or student%12 == 11:
                continue
            completed = topic < completed_count
            retries = 2 if completed and (student+topic)%4 == 0 else 1
            for retry in range(retries):
                attempt_id = f'at-{len(tables["test_attempt"])+1:04}'
                started = assigned + timedelta(days=1+retry, hours=student%5, minutes=student%17)
                finished = started + timedelta(minutes=12+rng.randrange(20))
                add('test_attempt', attempt_id, assignment_id,
                    'completed' if completed else 'in_progress', started.isoformat(),
                    finished.isoformat() if completed else '')
                count = 6 if completed else 1 + student%4
                skill = 0.30 if student%12 == 2 else 0.64 + (student%4)*0.07
                for position in range(count):
                    task_id = f'q-{topic*18+(classroom%3)*6+position+1:03}'
                    add('task_attempt', f'ta-{len(tables["task_attempt"])+1:05}',
                        attempt_id, task_id, int(rng.random() < skill))

    data_dir = APP / 'data'
    data_dir.mkdir(exist_ok=True)
    for name, rows in tables.items():
        with (data_dir / f'{name}.csv').open('w', encoding='utf-8', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=HEADERS[name], lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)

    data = load_data(data_dir)
    reports = []
    for membership in tables['class_user_link']:
        report = build_report(data, membership['user_id'], membership['class_id'])
        assignments = {a['id']: a for a in data['assignments_by_user'][membership['user_id']]}
        for test in report['tests']:
            assignment = assignments[test['assignment_id']]
            test['topic'] = topic_by_test[test['test_id']]
            test['assigned_at'] = assignment['assigned_at']
            test['attempts'] = []
            for attempt in data['attempts_by_assignment'].get(assignment['id'], []):
                results = data['task_results_by_attempt'].get(attempt['id'], [])
                test['attempts'].append({**attempt,
                    'correct': sum(int(r['is_correct']) for r in results),
                    'answered': len(results), 'total': test['tasks_total']})
            selected = {r['task_id']: r for r in
                        data['task_results_by_attempt'].get(test['attempt_id'], [])}
            test['tasks'] = [
                {'id': link['task_id'], 'title': data['tasks_by_id'][link['task_id']]['title'],
                 'order': int(link['order_number']),
                 'correct': bool(int(selected[link['task_id']]['is_correct']))
                    if link['task_id'] in selected else None}
                for link in data['test_tasks_by_test'][test['test_id']]
            ]
        reports.append(report)

    payload = {
        'meta': {'generated_at': '2026-12-31', 'synthetic': True, 'seed': 20261231,
                 'counts': {name: len(rows) for name, rows in tables.items()}},
        'users': tables['user'], 'classes': tables['class'],
        'memberships': tables['class_user_link'], 'reports': reports,
    }
    output = APP / 'src/generated/demo.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    counts = payload['meta']['counts']
    status_counts = Counter(t['status'] for r in reports for t in r['tests'])
    print(json.dumps({'rows': counts, 'total_rows': sum(counts.values()),
                      'reports': len(reports), 'statuses': dict(status_counts)}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    generate()
