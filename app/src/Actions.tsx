import { useState } from "react";
import {
  api,
  classesFor,
  dataset,
  loadDataset,
  subjectName,
  type LibraryTest,
  type User,
  type Work,
} from "./data";
import { Materials } from "./Authoring";

export function ClassActions({ user }: { user: User }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const teacher = user.role === "teacher";
  return (
    <details className="panel action-panel">
      <summary>{teacher ? "Создать класс" : "Присоединиться к классу"}</summary>
      <form
        className="stack-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setError("");
          setBusy(true);
          try {
            const response = await api<{ id: string }>(
              teacher ? "classes" : "join",
              Object.fromEntries(new FormData(e.currentTarget)),
            );
            await loadDataset(true);
            window.location.hash = teacher
              ? `/class/${response.id}`
              : `/student/${user.id}/${response.id}`;
          } catch (error) {
            setError((error as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {teacher ? (
          <>
            <label>
              Название класса
              <input
                name="name"
                placeholder="Например, 8А"
                maxLength={50}
                required
              />
            </label>
            <label>
              Предмет
              <select name="subject_id" aria-label="Предмет">
                {dataset.subjects.map((s) => (
                  <option value={s.id} key={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
          </>
        ) : (
          <label>
            Код приглашения
            <input
              name="invite_code"
              placeholder="Получите код у преподавателя"
              maxLength={32}
              required
            />
          </label>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button className="button primary" disabled={busy}>
          {teacher ? "Создать класс" : "Присоединиться"}
        </button>
      </form>
    </details>
  );
}

export function AssignPanel({ test, user }: { test: LibraryTest; user: User }) {
  const classes = classesFor(user).filter(
    (c) => c.subject_id === test.subject_id,
  );
  const [classId, setClassId] = useState(classes[0]?.id ?? "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const students = dataset.reports.filter((r) => r.user.class_id === classId);
  return (
    <section className="panel action-panel">
      <h2>Назначить работу</h2>
      {!classes.length ? (
        <p>
          Создайте класс по предмету «{subjectName(test.subject_id)}» в разделе
          «Мои классы».
        </p>
      ) : (
        <form
          className="stack-form"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            setMessage("");
            try {
              const result = await api<{ created: number }>("assign", {
                ...Object.fromEntries(new FormData(e.currentTarget)),
                test_id: test.test_id,
              });
              await loadDataset(true);
              setMessage(
                result.created
                  ? `Работа назначена: ${result.created} учеников.`
                  : "Эта работа уже назначена выбранным ученикам.",
              );
            } catch (error) {
              setError((error as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <div className="form-columns">
            <label>
              Класс для назначения
              <select
                name="class_id"
                value={classId}
                onChange={(e) => {
                  setClassId(e.target.value);
                  setMessage("");
                }}
              >
                {classes.map((c) => (
                  <option value={c.id} key={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Кому назначить
              <select name="student_id" key={classId}>
                <option value="">Всем ученикам класса</option>
                {students.map((r) => (
                  <option key={r.user.user_id} value={r.user.user_id}>
                    {r.user.full_name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          {message && (
            <p className="form-success" role="status">
              {message}
            </p>
          )}
          <button
            className="button primary"
            disabled={busy || !students.length}
          >
            Назначить работу
          </button>
          {!students.length && (
            <p className="form-hint">
              Сначала пригласите учеников по коду класса.
            </p>
          )}
        </form>
      )}
    </section>
  );
}

export function Runner({
  work,
  attemptId,
  close,
}: {
  work: Work;
  attemptId: string;
  close: () => void;
}) {
  const [answers, setAnswers] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      (work.active_attempt?.answers ?? [])
        .filter((a) => a.value)
        .map((a) => [a.task_id, a.value]),
    ),
  );
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function save(submit: boolean) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api(`attempt/${attemptId}/${submit ? "submit" : "save"}`, {
        answers,
      });
      await loadDataset(true);
      if (submit) close();
      else setMessage("Черновик сохранён. Можно выйти и продолжить позже.");
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Materials
        description={work.description}
        attachments={work.attachments}
      />
      <section className="panel runner">
        <div className="section-title">
          <h2>{work.topic}</h2>
          <span>
            {Object.keys(answers).length} / {work.tasks_total}
          </span>
        </div>
        <p className="form-hint">
          Выберите один вариант для каждого задания. Сохраните черновик перед
          выходом.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void save(true);
          }}
        >
          {work.tasks.map((q, i) => (
            <fieldset key={q.id}>
              <legend>
                {i + 1}. {q.title}
              </legend>
              {q.options.map((option) => (
                <label
                  className={`answer-option ${answers[q.id] === option.id ? "selected" : ""}`}
                  key={option.id}
                >
                  <input
                    type="radio"
                    name={q.id}
                    value={option.id}
                    checked={answers[q.id] === option.id}
                    required
                    disabled={busy}
                    onChange={() => {
                      setAnswers({ ...answers, [q.id]: option.id });
                      setMessage("");
                    }}
                  />
                  <span>{option.text}</span>
                </label>
              ))}
            </fieldset>
          ))}
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          {message && (
            <p className="form-success" role="status">
              {message}
            </p>
          )}
          <div className="form-buttons">
            <button type="submit" className="button primary" disabled={busy}>
              Отправить ответы
            </button>
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              onClick={() => void save(false)}
            >
              Сохранить черновик
            </button>
            <button
              type="button"
              className="text-button"
              onClick={close}
              disabled={busy}
            >
              Вернуться к результатам
            </button>
          </div>
        </form>
      </section>
    </>
  );
}
