import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  CheckCheck,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Clock3,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Sparkles,
  Target,
  TrendingUp,
  Users,
  X,
  Circle,
  CheckCircle2,
  FileText,
  Plus,
} from "lucide-react";
import {
  classesFor,
  dataset,
  exportRoster,
  fullName,
  initials,
  percent,
  reportsFor,
  shortDate,
  statusLabels,
  summary,
  type Classroom,
  type Report,
  type Role,
  type Status,
  type User,
  type Work,
} from "./data";

import Login from "./Auth";
import { AssignPanel, ClassActions, Runner } from "./Actions";
import { AttachmentManager, Materials, WorkEditor } from "./Authoring";
import { InvitePanel, ResetPassword } from "./Account";
import {
  api,
  currentUser,
  demoProfiles,
  loadDataset,
  subjectName,
  type LibraryTest,
} from "./data";

const go = (path: string) => {
  window.location.hash = "/" + path;
};
const className = (id: string) =>
  dataset.classes.find((c) => c.id === id)?.name ?? "";
function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`brand ${compact ? "compact" : ""}`}>
      <span className="brand-mark">к</span>
      <span>
        контур<small>пространство обучения</small>
      </span>
    </div>
  );
}
function Avatar({ name, large = false }: { name: string; large?: boolean }) {
  return (
    <span className={`avatar ${large ? "large" : ""}`}>{initials(name)}</span>
  );
}
function Badge({ status }: { status: Status }) {
  return (
    <span className={`badge ${status}`}>
      {status === "completed" ? (
        <Check size={12} />
      ) : status === "in_progress" ? (
        <Clock3 size={12} />
      ) : (
        <Circle size={10} />
      )}
      {statusLabels[status]}
    </span>
  );
}
function Progress({ value, label }: { value: number; label: string }) {
  return (
    <div
      className="progress-track"
      role="progressbar"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span style={{ width: `${value}%` }} />
    </div>
  );
}
function Empty({
  title = "Ничего не найдено",
  text = "Попробуйте изменить поиск или сбросить фильтры.",
}: {
  title?: string;
  text?: string;
}) {
  return (
    <div className="empty">
      <Search size={28} />
      <h3>{title}</h3>
      <p>{text}</p>
    </div>
  );
}
function PageHeading({
  eyebrow,
  title,
  text,
  action,
}: {
  eyebrow: string;
  title: string;
  text: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{text}</p>
      </div>
      {action}
    </div>
  );
}
function HeroArt() {
  return (
    <div className="hero-art" aria-hidden="true">
      <svg viewBox="0 0 310 180">
        <g fill="none" stroke="currentColor" strokeWidth="1">
          <ellipse
            cx="170"
            cy="90"
            rx="115"
            ry="52"
            transform="rotate(-28 170 90)"
          />
          <ellipse
            cx="170"
            cy="90"
            rx="115"
            ry="52"
            transform="rotate(28 170 90)"
          />
          <ellipse cx="170" cy="90" rx="48" ry="84" />
        </g>
        <circle cx="170" cy="90" r="37" fill="#d5ef8c" />
        <path
          d="m155 91 10 10 21-24"
          stroke="#204840"
          strokeWidth="4"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="76" cy="50" r="8" fill="#98c3b4" />
        <circle cx="263" cy="132" r="5" fill="#f2bf88" />
        <path d="m274 32 3 8 8 3-8 3-3 8-3-8-8-3 8-3Z" fill="#204840" />
      </svg>
    </div>
  );
}
function Stats({ reports, teacher }: { reports: Report[]; teacher: boolean }) {
  const s = summary(reports);
  const items = teacher
    ? [
        {
          label: "Учеников",
          value: s.students,
          note: "в ваших классах",
          icon: Users,
        },
        {
          label: "Работ завершено",
          value: s.completed,
          note: `из ${s.total} назначенных`,
          icon: CheckCheck,
        },
        {
          label: "Средняя точность",
          value: percent(s.average),
          note: "по ученикам в каждом классе",
          icon: Target,
        },
        {
          label: "Нужна практика",
          value: s.needsPractice,
          note: "профилей с точностью ниже 60%",
          icon: BookOpen,
        },
      ]
    : [
        {
          label: "Завершено",
          value: s.completed,
          note: `из ${s.total} назначенных работ`,
          icon: CheckCheck,
        },
        {
          label: "Средняя точность",
          value: percent(s.average),
          note: "по завершённым работам",
          icon: Target,
        },
        {
          label: "В процессе",
          value: reports
            .flatMap((r) => r.tests)
            .filter((t) => t.status === "in_progress").length,
          note: "начатых работ",
          icon: Clock3,
        },
        {
          label: "Впереди",
          value: reports
            .flatMap((r) => r.tests)
            .filter((t) => t.status === "not_started").length,
          note: "работ ждут своего часа",
          icon: BookOpen,
        },
      ];
  return (
    <div className="stats-grid">
      {items.map(({ label, value, note, icon: Icon }) => (
        <div className="stat-card" key={label}>
          <div className="stat-top">
            <span>{label}</span>
            <Icon size={18} />
          </div>
          <strong>{value}</strong>
          <small>{note}</small>
        </div>
      ))}
    </div>
  );
}
function ClassCards({
  classes,
  reports,
}: {
  classes: Classroom[];
  reports: Report[];
}) {
  return (
    <div className="class-grid">
      {classes.map((c, i) => {
        const s = summary(reports.filter((r) => r.user.class_id === c.id));
        return (
          <button
            className="class-card"
            key={c.id}
            onClick={() => go(`class/${c.id}`)}
          >
            <div className="class-card-top">
              <span className={`class-symbol tone-${i % 3}`}>
                {c.name.split(" · ")[0]}
              </span>
              <span className="round-arrow">
                <ArrowRight size={19} />
              </span>
            </div>
            <h3>{c.name}</h3>
            <p>
              {s.students} учеников <span>·</span> 8 тем
            </p>
            <div className="class-metrics">
              <span>
                <b>{percent(s.average)}</b> средняя точность
              </span>
              <span>
                {s.completed}/{s.total}
              </span>
            </div>
            <Progress
              value={s.completion}
              label={`Выполнение работ ${c.name}`}
            />
            <div className="class-card-bottom">
              <span>{s.completion}% работ завершено</span>
              {s.needsPractice > 0 && (
                <span className="practice-dot">
                  {s.needsPractice} нужна практика
                </span>
              )}
            </div>
          </button>
        );
      })}
    </div>
  );
}
function Activity({ reports }: { reports: Report[] }) {
  const events = reports
    .flatMap((r) =>
      r.tests.flatMap((work) =>
        work.attempts
          .filter((a) => a.status === "completed")
          .map((attempt) => ({ report: r, work, attempt })),
      ),
    )
    .sort((a, b) => b.attempt.finished_at.localeCompare(a.attempt.finished_at))
    .slice(0, 4);
  return (
    <section className="panel activity">
      <div className="section-title">
        <h2>Последние результаты</h2>
        <span>По дате завершения</span>
      </div>
      {events.length ? (
        events.map(({ report, work, attempt }) => (
          <button
            className="activity-row"
            key={attempt.id}
            onClick={() => go(`work/${work.assignment_id}`)}
          >
            <Avatar name={report.user.full_name} />
            <span className="activity-person">
              <b>{report.user.full_name}</b>
              <small>
                {work.topic} · {shortDate(attempt.finished_at)}
              </small>
            </span>
            <span className="activity-score">
              {attempt.correct}/{attempt.total}
            </span>
            <ChevronRight size={17} />
          </button>
        ))
      ) : (
        <Empty
          title="История начинается здесь"
          text="Завершённые попытки появятся в этой ленте."
        />
      )}
    </section>
  );
}
function TeacherOverview({
  user,
  reports,
  classes,
}: {
  user: User;
  reports: Report[];
  classes: Classroom[];
}) {
  return (
    <>
      <PageHeading
        eyebrow="ОБЗОР ОБУЧЕНИЯ"
        title="Всё важное — перед вами."
        text={`${user.first_name}, здесь собраны классы, работы и маленькие победы ваших учеников.`}
      />
      <div className="welcome-banner">
        <div>
          <span className="eyebrow">РАСТЁМ ВМЕСТЕ</span>
          <h2>
            За каждым результатом —<br />
            чей-то следующий шаг.
          </h2>
          <p>Замечайте достижения. Находите точки роста.</p>
          <button className="text-button" onClick={() => go("classes")}>
            Перейти к классам <ArrowRight size={16} />
          </button>
        </div>
        <HeroArt />
      </div>
      <Stats reports={reports} teacher />
      <div className="section-title">
        <h2>
          Мои классы <span className="count">{classes.length}</span>
        </h2>
        <button className="text-button" onClick={() => go("classes")}>
          Все классы <ArrowRight size={16} />
        </button>
      </div>
      <ClassCards classes={classes} reports={reports} />
      <div className="dashboard-bottom">
        <Activity reports={reports} />
        <div className="insight-card">
          <span className="mini-icon">
            <BookOpen size={22} />
          </span>
          <div className="eyebrow">В ФОКУСЕ</div>
          <h2>
            Ошибки показывают,
            <br />
            куда двигаться.
          </h2>
          <p>
            Откройте класс и включите фильтр «Нужна практика», чтобы увидеть
            учеников со средней точностью ниже 60%.
          </p>
          <button
            className="button secondary"
            onClick={() => go(`class/${classes[0]?.id}`)}
          >
            Посмотреть учеников <ArrowRight size={16} />
          </button>
        </div>
      </div>
    </>
  );
}
function Roster({
  classroom,
  reports,
}: {
  classroom: Classroom;
  reports: Report[];
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [sort, setSort] = useState("name");
  const filtered = reports
    .filter((r) =>
      r.user.full_name.toLowerCase().includes(query.toLowerCase().trim()),
    )
    .filter(
      (r) =>
        filter === "all" ||
        (filter === "practice"
          ? r.progress.accuracy_average_percent !== null &&
            r.progress.accuracy_average_percent < 60
          : r.progress.tests_completed === 0),
    )
    .sort((a, b) =>
      sort === "name"
        ? a.user.full_name.localeCompare(b.user.full_name, "ru")
        : (b.progress.accuracy_average_percent ?? -1) -
          (a.progress.accuracy_average_percent ?? -1),
    );
  return (
    <>
      <button className="back" onClick={() => go("classes")}>
        <ArrowLeft size={16} /> Мои классы
      </button>
      <PageHeading
        eyebrow="КЛАСС"
        title={classroom.name}
        text={`${reports.length} учеников · индивидуальный прогресс каждого`}
        action={
          <button
            className="button secondary"
            onClick={() => exportRoster(reports)}
          >
            <ArrowDownToLine size={16} /> Скачать CSV
          </button>
        }
      />
      <Stats reports={reports} teacher />
      <InvitePanel classroom={classroom} />
      <section className="panel roster-panel">
        <div className="section-title">
          <h2>
            Ученики <span className="count">{reports.length}</span>
          </h2>
          <span>Выберите ученика для подробностей</span>
        </div>
        <div className="filters">
          <label className="search-box">
            <Search size={17} />
            <input
              aria-label="Поиск ученика"
              placeholder="Найти ученика…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            {query && (
              <button aria-label="Очистить поиск" onClick={() => setQuery("")}>
                <X size={14} />
              </button>
            )}
          </label>
          <select
            aria-label="Фильтр учеников"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="all">Все ученики</option>
            <option value="practice">Нужна практика</option>
            <option value="new">Нет завершённых работ</option>
          </select>
          <select
            aria-label="Сортировка учеников"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option value="name">По имени</option>
            <option value="score">По точности</option>
          </select>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Ученик</th>
                <th>Выполнение работ</th>
                <th>Средняя точность</th>
                <th>Состояние</th>
                <th>
                  <span className="sr-only">Открыть</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => {
                const p = r.progress;
                return (
                  <tr key={r.user.user_id}>
                    <td>
                      <button
                        className="person-link"
                        onClick={() =>
                          go(`student/${r.user.user_id}/${r.user.class_id}`)
                        }
                      >
                        <Avatar name={r.user.full_name} />
                        <span>
                          {r.user.full_name}
                          <small>{classroom.name.split(" · ")[0]}</small>
                        </span>
                      </button>
                    </td>
                    <td>
                      <div className="table-progress">
                        <span>
                          {p.tests_completed} из {p.tests_total}
                        </span>
                        <Progress
                          value={
                            p.tests_total
                              ? (p.tests_completed / p.tests_total) * 100
                              : 0
                          }
                          label={`Выполнение: ${r.user.full_name}`}
                        />
                      </div>
                    </td>
                    <td>
                      <b
                        className={
                          p.accuracy_average_percent !== null &&
                          p.accuracy_average_percent < 60
                            ? "warm-text"
                            : ""
                        }
                      >
                        {percent(p.accuracy_average_percent)}
                      </b>
                    </td>
                    <td>
                      <span
                        className={`student-state ${p.accuracy_average_percent === null ? "new" : p.accuracy_average_percent < 60 ? "practice" : "steady"}`}
                      >
                        {p.accuracy_average_percent === null
                          ? "Первые шаги"
                          : p.accuracy_average_percent < 60
                            ? "Нужна практика"
                            : "В своём темпе"}
                      </span>
                    </td>
                    <td>
                      <button
                        className="icon-button"
                        aria-label={`Открыть: ${r.user.full_name}`}
                        onClick={() =>
                          go(`student/${r.user.user_id}/${r.user.class_id}`)
                        }
                      >
                        <ChevronRight size={19} />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {filtered.length === 0 && <Empty />}
        <div className="table-footer">
          Показано {filtered.length} из {reports.length} учеников{" "}
          <span>Точность учитывает только завершённые работы.</span>
        </div>
      </section>
    </>
  );
}
function HistoryChart({ report }: { report: Report }) {
  const attempts = report.tests
    .flatMap((t) => t.attempts.filter((a) => a.status === "completed"))
    .sort((a, b) => a.finished_at.localeCompare(b.finished_at))
    .slice(-8);
  const points = attempts.map((a, i) => ({
    x: attempts.length === 1 ? 250 : 35 + i * (430 / (attempts.length - 1)),
    y: 145 - (a.correct / a.total) * 115,
    a,
  }));
  return (
    <section className="panel chart-panel">
      <div className="section-title">
        <h2>Каждая попытка — опыт</h2>
        <span>Последние {attempts.length}</span>
      </div>
      <p>Точность завершённых попыток, включая повторные.</p>
      {attempts.length ? (
        <svg
          className="history-chart"
          viewBox="0 0 500 190"
          role="img"
          aria-label={attempts
            .map(
              (a) => `${shortDate(a.finished_at)}: ${a.correct} из ${a.total}`,
            )
            .join("; ")}
        >
          {[0, 50, 100].map((n) => (
            <g key={n}>
              <line
                x1="35"
                x2="465"
                y1={145 - n * 1.15}
                y2={145 - n * 1.15}
                stroke="#e7ebe7"
                strokeDasharray="4 5"
              />
              <text x="3" y={149 - n * 1.15}>
                {n}
              </text>
            </g>
          ))}
          <polyline
            points={points.map((p) => `${p.x},${p.y}`).join(" ")}
            fill="none"
            stroke="#377c6d"
            strokeWidth="2.5"
            strokeLinejoin="round"
          />
          {points.map(({ x, y, a }, i) => (
            <g key={a.id}>
              <circle
                cx={x}
                cy={y}
                r="5"
                fill="#fff"
                stroke="#377c6d"
                strokeWidth="2.5"
              />
              <title>
                {shortDate(a.finished_at)}:{" "}
                {percent((a.correct / a.total) * 100)}
              </title>
              {(i === 0 || i === points.length - 1 || i % 2 === 0) && (
                <text x={x} y="177" textAnchor="middle">
                  {shortDate(a.finished_at)}
                </text>
              )}
            </g>
          ))}
        </svg>
      ) : (
        <Empty
          title="Первый результат ещё впереди"
          text="График появится после завершённой попытки."
        />
      )}
    </section>
  );
}
function WorkList({
  reports,
  title = "Назначенные работы",
}: {
  reports: Report[];
  title?: string;
}) {
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const items = reports
    .flatMap((report) => report.tests.map((work) => ({ report, work })))
    .filter(
      ({ work }) =>
        (filter === "all" || work.status === filter) &&
        work.title.toLowerCase().includes(query.toLowerCase().trim()),
    );
  return (
    <section className="panel work-list">
      <div className="section-title">
        <h2>{title}</h2>
        <span>{items.length} работ</span>
      </div>
      <div className="filters">
        <div className="tabs" aria-label="Состояние работ">
          {[
            ["all", "Все"],
            ["completed", "Завершены"],
            ["in_progress", "В процессе"],
            ["not_started", "Не начаты"],
          ].map(([value, label]) => (
            <button
              aria-pressed={filter === value}
              className={filter === value ? "active" : ""}
              key={value}
              onClick={() => setFilter(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="search-box small-search">
          <Search size={16} />
          <input
            aria-label="Поиск работы"
            placeholder="Название работы…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
      </div>
      <div className="work-rows">
        {items.map(({ report, work }) => (
          <button
            className="work-row"
            key={work.assignment_id}
            onClick={() => go(`work/${work.assignment_id}`)}
          >
            <span className={`work-icon ${work.status}`}>
              <BookOpen size={20} />
            </span>
            <span className="work-name">
              <b>{work.topic}</b>
              <small>
                {className(report.user.class_id)} · {work.tasks_total} заданий ·{" "}
                {shortDate(work.assigned_at)}
              </small>
            </span>
            <Badge status={work.status} />
            <span className="work-score">{percent(work.accuracy_percent)}</span>
            <ChevronRight size={18} />
          </button>
        ))}
      </div>
      {!items.length && <Empty />}
    </section>
  );
}
function StudentView({
  report,
  self = false,
  choices = [],
}: {
  report: Report;
  self?: boolean;
  choices?: Report[];
}) {
  const completed = report.progress.tests_completed;
  const total = report.progress.tests_total;
  const current =
    report.tests.find((t) => t.status === "in_progress") ??
    report.tests.find((t) => t.status === "not_started");
  return (
    <>
      {!self && (
        <button
          className="back"
          onClick={() => go(`class/${report.user.class_id}`)}
        >
          <ArrowLeft size={16} /> {className(report.user.class_id)}
        </button>
      )}
      <PageHeading
        eyebrow={self ? "МОЁ ОБУЧЕНИЕ" : "ПРОФИЛЬ УЧЕНИКА"}
        title={
          self
            ? `Продолжаем, ${report.user.full_name.split(" ")[0]}?`
            : report.user.full_name
        }
        text={
          self
            ? "Замечайте свой прогресс. Даже небольшие шаги имеют значение."
            : `${className(report.user.class_id)} · результаты и история работ`
        }
        action={
          self && choices.length > 1 ? (
            <select
              aria-label="Мой класс"
              value={report.user.class_id}
              onChange={(e) =>
                go(`student/${report.user.user_id}/${e.target.value}`)
              }
            >
              {choices.map((r) => (
                <option value={r.user.class_id} key={r.user.class_id}>
                  {className(r.user.class_id)}
                </option>
              ))}
            </select>
          ) : undefined
        }
      />
      {self && (
        <div className="student-banner">
          <div>
            <span className="eyebrow">ВАШ ПУТЬ</span>
            <h2>
              {current ? "Следующий шаг уже рядом." : "Новых работ пока нет."}
            </h2>
            <p>
              {current
                ? `${current.topic} · ${statusLabels[current.status].toLowerCase()}`
                : "Можно вернуться к результатам и посмотреть свои достижения."}
            </p>
            {current && (
              <button
                className="button primary"
                onClick={() => go(`work/${current.assignment_id}`)}
              >
                Открыть работу <ArrowRight size={16} />
              </button>
            )}
          </div>
          <div
            className="completion-ring"
            style={
              {
                "--progress": `${total ? (completed / total) * 100 : 0}%`,
              } as React.CSSProperties
            }
          >
            <span>
              <b>
                {completed}
                <small>/{total}</small>
              </b>
              <small>работ завершено</small>
            </span>
          </div>
        </div>
      )}
      <Stats reports={[report]} teacher={false} />
      <div className="student-charts">
        <HistoryChart report={report} />
        <section className="panel learning-note">
          <span className="mini-icon">
            <Target size={22} />
          </span>
          <h2>
            Прогресс — это больше,
            <br />
            чем одна оценка.
          </h2>
          <p>
            Средняя точность учитывает последнюю завершённую попытку каждой
            работы. Начатые работы в среднее не входят.
          </p>
          <div className="note-bottom">
            <CheckCircle2 size={17} /> Можно ошибаться и пробовать снова.
          </div>
        </section>
      </div>
      <WorkList key={report.user.class_id} reports={[report]} />
    </>
  );
}
function WorkDetail({
  work,
  report,
  teacher,
}: {
  work: Work;
  report: Report;
  teacher: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [attemptId, setAttemptId] = useState("");
  const [viewAttempt, setViewAttempt] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const selected =
    work.attempts.find((a) => a.id === viewAttempt) ??
    work.attempts.find((a) => a.id === work.attempt_id);
  const displayStatus = (selected?.status as Status) ?? work.status;
  const displayScore = selected
    ? selected.status === "completed"
      ? (selected.correct / selected.total) * 100
      : null
    : work.accuracy_percent;
  const tasks = work.tasks.map((t) => {
    const answer = selected?.answers.find((a) => a.task_id === t.id);
    return {
      ...t,
      answer: answer?.value ?? "",
      correct:
        selected?.status === "completed" ? (answer?.correct ?? null) : null,
      legacy: answer?.legacy,
    };
  });
  if (editing)
    return (
      <Runner
        work={work}
        attemptId={attemptId}
        close={() => {
          setEditing(false);
          setViewAttempt(null);
        }}
      />
    );
  return (
    <>
      <button
        className="back"
        onClick={() =>
          go(`student/${report.user.user_id}/${report.user.class_id}`)
        }
      >
        <ArrowLeft size={16} />{" "}
        {teacher ? report.user.full_name : "Мой прогресс"}
      </button>
      <PageHeading
        eyebrow="ПОДРОБНОСТИ РАБОТЫ"
        title={work.title.includes(" · ") ? work.topic : work.title}
        text={[
          report.user.full_name,
          className(report.user.class_id),
          work.title.split(" · ")[1],
        ]
          .filter(Boolean)
          .join(" · ")}
      />
      <Materials
        description={work.description}
        attachments={work.attachments}
      />
      {!teacher && (
        <div className="work-actions">
          <button
            className="button primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError("");
              try {
                const result = await api<{ id: string }>(
                  `work/${work.assignment_id}/start`,
                );
                await loadDataset(true);
                setAttemptId(result.id);
                setEditing(true);
              } catch (e) {
                setError((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            {work.active_attempt
              ? "Продолжить работу"
              : work.status === "completed"
                ? "Попробовать ещё раз"
                : "Начать работу"}
          </button>
          <span>Черновики и отправленные ответы сохраняются в аккаунте.</span>
        </div>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="work-summary">
        <div>
          <Badge status={(selected?.status as Status) ?? work.status} />
          <h2>
            {displayStatus === "completed"
              ? `${selected?.correct ?? work.tasks_correct} из ${work.tasks_total} заданий выполнено верно`
              : displayStatus === "in_progress"
                ? `Даны ответы на ${selected?.answered ?? work.tasks_answered} из ${work.tasks_total} заданий`
                : "Работа ждёт первого шага"}
          </h2>
          <p>
            {selected?.finished_at
              ? `Завершена ${shortDate(selected.finished_at)}`
              : `Назначена ${shortDate(work.assigned_at)}`}
          </p>
        </div>
        <div className="big-score">
          <b>{percent(displayScore)}</b>
          <span>точность завершённой работы</span>
        </div>
      </div>
      <div className="detail-grid">
        <section className="panel task-panel">
          <div className="section-title">
            <h2>Задания</h2>
            <span>{work.tasks_total} в работе</span>
          </div>
          {tasks.map((task) => (
            <div className="task-row" key={task.id}>
              <span className="task-number">
                {task.order.toString().padStart(2, "0")}
              </span>
              <div>
                <h3>{task.title}</h3>
                <p className="saved-answer">
                  {task.answer
                    ? `Ответ: ${task.options.find((o) => o.id === task.answer)?.text}`
                    : task.legacy
                      ? "Историческая запись: текст ответа не сохранён."
                      : ""}
                </p>
                <span
                  className={`task-result ${task.correct === null ? "" : task.correct ? "correct" : "incorrect"}`}
                >
                  {task.correct === null
                    ? "Ответ ещё не получен"
                    : task.correct
                      ? "Выполнено верно"
                      : "Есть ошибка"}
                </span>
              </div>
              <span
                className={`result-icon ${task.correct === null ? "" : task.correct ? "correct" : "incorrect"}`}
              >
                {task.correct === null ? (
                  <Circle size={17} />
                ) : task.correct ? (
                  <Check size={18} />
                ) : (
                  <X size={18} />
                )}
              </span>
            </div>
          ))}
          <div className="data-note">
            <CircleHelp size={17} />
            <p>
              Новые попытки сохраняют выбранные ответы.{" "}
              {work.attempts.some((a) =>
                a.answers.some((answer) => answer.legacy),
              ) &&
                "Для старых учебных записей доступны только отметки правильности. "}
              Выберите запись в блоке «Попытки», чтобы посмотреть её результат.
            </p>
          </div>
        </section>
        <section className="panel attempts-panel">
          <div className="section-title">
            <h2>Попытки</h2>
            <span>{work.attempts.length}</span>
          </div>
          {work.attempts.length ? (
            [...work.attempts].reverse().map((attempt, i) => (
              <button
                className={`attempt attempt-button ${selected?.id === attempt.id ? "active" : ""}`}
                key={attempt.id}
                onClick={() => setViewAttempt(attempt.id)}
              >
                <div>
                  <b>Попытка {work.attempts.length - i}</b>
                  {attempt.id === work.attempt_id && (
                    <span className="selected-attempt">В отчёте</span>
                  )}
                </div>
                <p>{shortDate(attempt.started_at)}</p>
                <strong>
                  {attempt.status === "completed"
                    ? percent((attempt.correct / attempt.total) * 100)
                    : "В процессе"}
                </strong>
                <small>
                  {attempt.correct} верных · {attempt.answered} ответов из{" "}
                  {attempt.total}
                </small>
              </button>
            ))
          ) : (
            <p className="muted">Попыток пока нет.</p>
          )}
        </section>
      </div>
    </>
  );
}
function TestLibrary({ reports }: { reports: Report[] }) {
  const [query, setQuery] = useState("");
  const [subject, setSubject] = useState("all");
  const works = reports.flatMap((r) => r.tests);
  const tests = dataset.catalog.filter(
    (t) =>
      (subject === "all" || t.subject_id === subject) &&
      t.title.toLowerCase().includes(query.toLowerCase().trim()),
  );
  return (
    <>
      <PageHeading
        eyebrow="БИБЛИОТЕКА"
        title="Работы для новых открытий."
        text="Выберите предмет, изучите задания и назначьте работу своему классу."
        action={
          <button className="button primary" onClick={() => go("new-test")}>
            <Plus size={18} />
            Создать работу
          </button>
        }
      />
      <div className="subject-picker" aria-label="Предметы">
        <button
          className={subject === "all" ? "active" : ""}
          aria-pressed={subject === "all"}
          onClick={() => setSubject("all")}
        >
          Все предметы <small>{dataset.catalog.length}</small>
        </button>
        {dataset.subjects.map((s) => (
          <button
            key={s.id}
            className={subject === s.id ? "active" : ""}
            aria-pressed={subject === s.id}
            onClick={() => setSubject(s.id)}
          >
            <b>{s.symbol}</b>
            {s.name}
            <small>
              {dataset.catalog.filter((t) => t.subject_id === s.id).length}
            </small>
          </button>
        ))}
      </div>
      <label className="search-box library-search">
        <Search size={18} />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Поиск по теме…"
          aria-label="Поиск теста"
        />
      </label>
      <div className="test-grid">
        {tests.map((t, i) => (
          <button
            className="test-card"
            key={t.test_id}
            onClick={() => go(`test/${t.test_id}`)}
          >
            <div className={`test-cover tone-${i % 3}`}>
              <span className="test-art">
                {dataset.subjects.find((s) => s.id === t.subject_id)?.symbol}
              </span>
              <span className="test-variant">{t.title.split(" · ")[1]}</span>
            </div>
            <div className="test-card-body">
              <span className="subject-label">{subjectName(t.subject_id)}</span>
              <h3>{t.title.includes(" · ") ? t.topic : t.title}</h3>
              <p>
                {t.tasks_total} заданий ·{" "}
                {works.filter((w) => w.test_id === t.test_id).length} назначений
              </p>
              <span className="text-button">
                Открыть работу <ArrowRight size={16} />
              </span>
            </div>
          </button>
        ))}
      </div>
      {!tests.length &&
        (dataset.catalog.length ? (
          <Empty />
        ) : (
          <Empty
            title="Место для ваших первых заданий"
            text="Нажмите «Создать работу»: добавьте текст, вопросы и материалы, затем назначьте её ученикам."
          />
        ))}
    </>
  );
}
function TestPreview({ work, user }: { work: LibraryTest; user: User }) {
  return (
    <>
      <button className="back" onClick={() => go("tests")}>
        <ArrowLeft size={16} />
        Библиотека работ
      </button>
      <PageHeading
        eyebrow={subjectName(work.subject_id).toUpperCase()}
        title={work.title.includes(" · ") ? work.topic : work.title}
        text={`${work.title.split(" · ")[1] ?? work.topic} · ${work.tasks_total} заданий`}
      />
      <AttachmentManager key={`attachments-${work.test_id}`} work={work} />
      <Materials
        description={work.description}
        attachments={work.attachments}
      />
      <AssignPanel key={`assign-${work.test_id}`} test={work} user={user} />
      <section className="panel task-panel">
        {work.tasks.map((t) => (
          <div className="task-row" key={t.id}>
            <span className="task-number">
              {String(t.order).padStart(2, "0")}
            </span>
            <div>
              <h3>{t.title}</h3>
              <ul className="preview-options">
                {t.options.map((o) => (
                  <li key={o.id}>{o.text}</li>
                ))}
              </ul>
            </div>
          </div>
        ))}
      </section>
    </>
  );
}
function About({ close }: { close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog ref={dialog} onCancel={close} className="about-dialog">
      <button
        className="icon-button close-dialog"
        onClick={close}
        aria-label="Закрыть описание"
      >
        <X size={22} />
      </button>
      <Brand compact />
      <h2>
        Пространство, в котором
        <br />
        видно движение.
      </h2>
      <p>
        Контур — пространство преподавателей и учеников. Вход, классы, ответы и
        результаты хранятся на сервере.
      </p>
      {!!demoProfiles.length && (
        <p>
          Учебные профили вымышлены и общедоступны. Для своего пространства
          создайте новый аккаунт. Кнопка «Выйти» находится в верхней панели на
          каждом экране.
        </p>
      )}
      <p>
        Средняя точность учитывает последнюю завершённую попытку каждой работы.
        Черновики в среднее не входят. Кнопка «Выйти» доступна на каждом экране.
      </p>
      <h3>Приложение на вашем устройстве</h3>
      <p>
        На iPhone и iPad: откройте сайт в Safari, нажмите «Поделиться» → «На
        экран Домой». На Android и компьютере: выберите «Установить приложение»
        в меню браузера, если этот пункт доступен.
      </p>
      <p>
        Для работ и результатов нужно соединение с сервером. Перед выходом
        сохраняйте черновики. Приглашённые ученики должны открыть тот же адрес
        сайта, что и преподаватель.
      </p>
      <button className="button primary" onClick={close}>
        Всё понятно <Check size={17} />
      </button>
    </dialog>
  );
}
export default function App() {
  const [user, setUser] = useState<User | null>(currentUser);
  const [, redraw] = useState(0);
  const [sessionError, setSessionError] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  useEffect(() => {
    const refresh = () => {
      setUser(currentUser);
      redraw((n) => n + 1);
    };
    const focus = () => {
      void loadDataset(true).catch(() =>
        setSessionError("Не удалось обновить данные."),
      );
    };
    window.addEventListener("kontur-refresh", refresh);
    window.addEventListener("focus", focus);
    return () => {
      window.removeEventListener("kontur-refresh", refresh);
      window.removeEventListener("focus", focus);
    };
  }, []);
  const [route, setRoute] = useState(
    window.location.hash.replace(/^#\/?/, "") || "overview",
  );
  const [menu, setMenu] = useState(false);
  const [about, setAbout] = useState(false);
  const mainRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const navigate = () => {
      setRoute(window.location.hash.replace(/^#\/?/, "") || "overview");
      setMenu(false);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    if (user) mainRef.current?.focus({ preventScroll: true });
  }, [route, user]);
  const enter = (next: User) => {
    setUser(next);
    setMenu(false);
    setAbout(false);
    setSessionError("");
    go("overview");
    setRoute("overview");
  };
  const logout = async () => {
    setLoggingOut(true);
    setSessionError("");
    try {
      await api("logout");
      await loadDataset(true);
      setMenu(false);
      setAbout(false);
      go("overview");
    } catch (e) {
      setSessionError((e as Error).message);
    } finally {
      setLoggingOut(false);
    }
  };
  if (route.startsWith("reset/")) {
    const [, uid, token] = route.split("/");
    return (
      <ResetPassword key={uid + token} uid={uid ?? ""} token={token ?? ""} />
    );
  }
  if (!user) return <Login onLogin={enter} />;
  const teacher = user.role === "teacher";
  const classes = classesFor(user);
  const reports = reportsFor(user);
  const [page, id, classId] = route.split("/");
  const nav = teacher
    ? [
        { id: "overview", label: "Обзор", icon: LayoutDashboard },
        { id: "classes", label: "Мои классы", icon: Users },
        { id: "tests", label: "Библиотека работ", icon: BookOpen },
      ]
    : [
        { id: "overview", label: "Мой прогресс", icon: LayoutDashboard },
        { id: "works", label: "Мои работы", icon: BookOpen },
        { id: "classes", label: "Мои классы", icon: Users },
      ];
  let content: ReactNode;
  if (page === "overview")
    content = teacher ? (
      <TeacherOverview user={user} reports={reports} classes={classes} />
    ) : reports.length ? (
      <StudentView report={reports[0]} self choices={reports} />
    ) : (
      <>
        <PageHeading
          eyebrow="МОЁ ОБУЧЕНИЕ"
          title={`Добро пожаловать, ${user.first_name}!`}
          text="Присоединитесь к классу по коду преподавателя. Здесь появятся ваши работы и прогресс."
        />
        <ClassActions user={user} />
      </>
    );
  else if (page === "classes")
    content = (
      <>
        <PageHeading
          eyebrow="МОИ КЛАССЫ"
          title="Разные ученики. Общий путь."
          text="У каждого класса своя история. Выберите класс, чтобы увидеть её подробнее."
        />
        <ClassActions user={user} />
        {teacher ? (
          <ClassCards classes={classes} reports={reports} />
        ) : (
          classes.map((c) => (
            <button
              className="class-card"
              key={c.id}
              onClick={() => go(`student/${user.id}/${c.id}`)}
            >
              <h2>{c.name}</h2>
              <span>Посмотреть прогресс →</span>
            </button>
          ))
        )}
      </>
    );
  else if (teacher && page === "class" && classes.some((c) => c.id === id))
    content = (
      <Roster
        key={id}
        classroom={classes.find((c) => c.id === id)!}
        reports={reports.filter((r) => r.user.class_id === id)}
      />
    );
  else if (
    page === "student" &&
    reports.some((r) => r.user.user_id === id && r.user.class_id === classId)
  )
    content = (
      <StudentView
        key={id + classId}
        report={reports.find(
          (r) => r.user.user_id === id && r.user.class_id === classId,
        )!}
        self={!teacher}
        choices={reports}
      />
    );
  else if (
    page === "work" &&
    reports.some((r) => r.tests.some((t) => t.assignment_id === id))
  ) {
    const report = reports.find((r) =>
      r.tests.some((t) => t.assignment_id === id),
    )!;
    content = (
      <WorkDetail
        key={id}
        report={report}
        work={report.tests.find((t) => t.assignment_id === id)!}
        teacher={teacher}
      />
    );
  } else if (teacher && page === "new-test") content = <WorkEditor key="new" />;
  else if (
    teacher &&
    page === "edit-test" &&
    dataset.catalog.some((t) => t.test_id === id && t.editable)
  )
    content = <WorkEditor key={id} testId={id} />;
  else if (teacher && page === "tests")
    content = <TestLibrary reports={reports} />;
  else if (
    teacher &&
    page === "test" &&
    dataset.catalog.some((t) => t.test_id === id)
  )
    content = (
      <TestPreview
        work={dataset.catalog.find((t) => t.test_id === id)!}
        user={user}
      />
    );
  else if (!teacher && page === "works")
    content = (
      <>
        <PageHeading
          eyebrow="МОИ РАБОТЫ"
          title="От вопроса — к пониманию."
          text="Все назначенные работы в ваших классах и результаты последних попыток."
        />
        <WorkList reports={reports} />
      </>
    );
  else
    content = (
      <>
        <PageHeading
          eyebrow="СТРАНИЦА НЕДОСТУПНА"
          title="Вернёмся в своё пространство."
          text="Эта страница недоступна вашему аккаунту."
        />
        <button className="button primary" onClick={() => go("overview")}>
          Открыть обзор <ArrowRight size={17} />
        </button>
      </>
    );
  const selectedNav =
    page === "class" || (teacher && (page === "student" || page === "work"))
      ? "classes"
      : ["test", "new-test", "edit-test"].includes(page)
        ? "tests"
        : !teacher && page === "student"
          ? "overview"
          : page;
  return (
    <div className="app-shell">
      <a
        className="skip-link"
        href="#main-content"
        onClick={(event) => {
          event.preventDefault();
          mainRef.current?.focus();
        }}
      >
        К содержимому
      </a>
      {menu && (
        <button
          className="sidebar-backdrop"
          onClick={() => setMenu(false)}
          aria-label="Закрыть меню"
        />
      )}
      <aside className={`sidebar ${menu ? "open" : ""}`}>
        <Brand />
        <div className="workspace-pill">
          <span>
            <GraduationCap size={17} />
          </span>
          <div>
            Учебное пространство
            <small>
              {teacher ? "Кабинет преподавателя" : "Кабинет ученика"}
            </small>
          </div>
        </div>
        <div className="nav-caption">ПРОСТРАНСТВО</div>
        <nav>
          {nav.map(({ id: navId, label, icon: Icon }) => (
            <button
              key={navId}
              className={selectedNav === navId ? "active" : ""}
              aria-current={selectedNav === navId ? "page" : undefined}
              onClick={() => {
                setMenu(false);
                go(navId);
              }}
            >
              <Icon size={19} />
              {label}
              {navId === "classes" && (
                <span className="nav-count">{classes.length}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-note">
          <Sparkles size={21} />
          <p>
            Большой путь
            <br />
            из маленьких шагов.
          </p>
          <span>Учиться можно в своём темпе.</span>
        </div>
        <button className="about-button" onClick={() => setAbout(true)}>
          <CircleHelp size={18} /> О приложении
        </button>
        <div className="sidebar-profile">
          <Avatar name={fullName(user)} />
          <div>
            <b>{fullName(user)}</b>
            <small>{teacher ? "Преподаватель" : "Ученик"}</small>
          </div>
          <button
            className="icon-button"
            onClick={logout}
            aria-label="Выйти из аккаунта"
            title="Выйти из аккаунта"
          >
            <LogOut size={18} />
          </button>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div>
            <button
              className="menu-button icon-button"
              aria-label="Открыть меню"
              aria-expanded={menu}
              onClick={() => setMenu(!menu)}
            >
              <Menu size={21} />
            </button>
            <span className="breadcrumb">
              Пространство <ChevronRight size={13} />{" "}
              <b>
                {nav.find((n) => n.id === selectedNav)?.label ?? "Результаты"}
              </b>
            </span>
          </div>
          <div className="topbar-right">
            <button
              className="text-button refresh-button"
              onClick={() =>
                void loadDataset(true).catch(() =>
                  setSessionError("Не удалось обновить данные."),
                )
              }
            >
              Обновить
            </button>
            <button className="demo-chip" onClick={() => setAbout(true)}>
              <span /> О приложении
            </button>
            <button
              className="button logout-button"
              disabled={loggingOut}
              onClick={() => void logout()}
            >
              <LogOut size={17} /> {loggingOut ? "Выходим…" : "Выйти"}
            </button>
          </div>
        </header>
        <main id="main-content" ref={mainRef} tabIndex={-1}>
          {sessionError && (
            <p className="form-error" role="alert">
              {sessionError}
            </p>
          )}
          {content}
          <footer className="page-footer">
            <span>
              КОНТУР <i>·</i> Учиться — значит двигаться.
            </span>
            <button onClick={() => setAbout(true)}>
              О данных и расчётах <CircleHelp size={13} />
            </button>
          </footer>
        </main>
      </div>
      {about && <About close={() => setAbout(false)} />}
    </div>
  );
}
