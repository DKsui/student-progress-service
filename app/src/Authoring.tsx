import { useEffect, useRef, useState } from "react";
import { ArrowLeft, FileText, Plus, Trash2, Upload } from "lucide-react";
import {
  api,
  dataset,
  loadDataset,
  uploadAttachment,
  type Attachment,
  type LibraryTest,
} from "./data";

const go = (path: string) => {
  window.location.hash = `/${path}`;
};
const fileSize = (size: number) =>
  size < 1024 * 1024
    ? `${Math.max(1, Math.round(size / 1024))} КБ`
    : `${(size / 1024 / 1024).toLocaleString("ru", { maximumFractionDigits: 1 })} МБ`;

export function Materials({
  description,
  attachments = [],
}: {
  description?: string;
  attachments?: Attachment[];
}) {
  if (!description && !attachments.length) return null;
  return (
    <section className="panel materials-panel" aria-label="Материалы к работе">
      <h2>Материалы к работе</h2>
      {description && <p className="work-description">{description}</p>}
      {!!attachments.length && (
        <div className="materials-grid">
          {attachments.map((item) => (
            <figure className="material" key={item.id}>
              {item.kind === "image" ? (
                <a href={item.url} target="_blank" rel="noreferrer">
                  <img src={item.url} alt={item.name} loading="lazy" />
                </a>
              ) : item.kind === "audio" ? (
                <audio
                  controls
                  preload="none"
                  src={item.url}
                  aria-label={item.name}
                />
              ) : item.kind === "video" ? (
                <video
                  controls
                  preload="metadata"
                  playsInline
                  src={item.url}
                  aria-label={item.name}
                />
              ) : (
                <FileText size={30} aria-hidden="true" />
              )}
              <figcaption>
                <a href={item.url} target="_blank" rel="noreferrer">
                  {item.name}
                </a>
                <span>{fileSize(item.size)}</span>
              </figcaption>
            </figure>
          ))}
        </div>
      )}
    </section>
  );
}

export function AttachmentManager({ work }: { work: LibraryTest }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <section className="panel action-panel">
      <div className="section-title">
        <h2>Подготовка работы</h2>
        <span>
          {work.editable ? "Можно изменять" : "Уже назначена ученикам"}
        </span>
      </div>
      {work.editable ? (
        <>
          <p className="form-hint">
            Добавьте материалы перед назначением. После назначения содержание
            фиксируется, чтобы все ученики выполняли одинаковую работу.
          </p>
          <div className="form-buttons">
            <button
              className="button secondary"
              onClick={() => go(`edit-test/${work.test_id}`)}
              disabled={busy}
            >
              Редактировать задания
            </button>
            <button
              className="button secondary"
              onClick={() => input.current?.click()}
              disabled={busy}
            >
              <Upload size={16} />
              {busy ? "Загрузка…" : "Добавить файлы"}
            </button>
            <button
              className="text-button danger-text"
              onClick={() => setConfirmDelete(true)}
              disabled={busy}
            >
              Удалить работу
            </button>
          </div>
          <input
            ref={input}
            className="visually-hidden"
            tabIndex={-1}
            aria-label="Файлы к работе"
            type="file"
            multiple
            accept=".jpg,.jpeg,.png,.webp,.mp3,.wav,.mp4,.webm,.pdf"
            onChange={async (event) => {
              const files = Array.from(event.target.files ?? []);
              event.target.value = "";
              if (!files.length) return;
              setBusy(true);
              setError("");
              setMessage("");
              let uploaded = 0;
              try {
                for (const file of files) {
                  if (file.size > 20 * 1024 * 1024)
                    throw new Error(
                      `Файл «${file.name}» больше 20 МБ. Уменьшите его размер.`,
                    );
                  await uploadAttachment(work.test_id, file);
                  uploaded += 1;
                }
                setMessage(`Добавлено файлов: ${uploaded}.`);
              } catch (e) {
                setError(
                  `${uploaded ? `Добавлено: ${uploaded}. ` : ""}${(e as Error).message}`,
                );
              } finally {
                await loadDataset(true).catch(() =>
                  setError(
                    "Файлы отправлены, но список не обновился. Обновите страницу.",
                  ),
                );
                setBusy(false);
              }
            }}
          />
          <p className="form-hint">
            Фото: JPG, PNG, WebP. Аудио: MP3, WAV. Видео: MP4, WebM. Документы:
            PDF. До 20 МБ на файл, 100 МБ на работу.
          </p>
          {!!work.attachments?.length && (
            <ul className="attachment-list">
              {work.attachments.map((item) => (
                <li key={item.id}>
                  <span>
                    {item.name} <small>{fileSize(item.size)}</small>
                  </span>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Удалить файл ${item.name}`}
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      setError("");
                      setMessage("");
                      try {
                        await api(`attachments/${item.id}/delete`);
                        await loadDataset(true);
                      } catch (e) {
                        setError((e as Error).message);
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    <Trash2 size={16} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {confirmDelete && (
            <div
              className="inline-confirm"
              role="group"
              aria-label="Подтверждение удаления"
            >
              <p>
                Удалить эту работу вместе с вложениями? Восстановить её будет
                нельзя.
              </p>
              <div className="form-buttons">
                <button
                  className="button danger-button"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    setError("");
                    try {
                      await api(`tests/${work.test_id}/delete`);
                      await loadDataset(true);
                      go("tests");
                    } catch (e) {
                      setError((e as Error).message);
                      setBusy(false);
                    }
                  }}
                >
                  Да, удалить работу
                </button>
                <button
                  className="button secondary"
                  disabled={busy}
                  onClick={() => setConfirmDelete(false)}
                >
                  Отмена
                </button>
              </div>
            </div>
          )}
        </>
      ) : (
        <p className="form-hint">
          Задания и материалы этой работы защищены от изменений после
          назначения.
        </p>
      )}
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
    </section>
  );
}

interface DraftQuestion {
  title: string;
  options: { id: string; text: string }[];
  correct_option: string;
}
interface Draft {
  title: string;
  topic: string;
  subject_id: string;
  description: string;
  questions: DraftQuestion[];
}
const newQuestion = (): DraftQuestion => ({
  title: "",
  options: [
    { id: "a", text: "" },
    { id: "b", text: "" },
  ],
  correct_option: "a",
});

export function WorkEditor({ testId }: { testId?: string }) {
  const [draft, setDraft] = useState<Draft>(() => ({
    title: "",
    topic: "",
    subject_id: dataset.subjects[0]?.id ?? "",
    description: "",
    questions: [newQuestion()],
  }));
  const [loading, setLoading] = useState(!!testId);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dirty, setDirty] = useState(false);
  useEffect(() => {
    if (!testId) return;
    let active = true;
    fetch(`/api/tests/${testId}/edit`, {
      credentials: "same-origin",
      cache: "no-store",
    })
      .then(async (r) => {
        const body = await r.json();
        if (!r.ok) throw new Error(body.error ?? "Работа недоступна.");
        if (active) setDraft(body);
      })
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [testId]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  function update(patch: Partial<Draft>) {
    setDraft((d) => ({ ...d, ...patch }));
    setDirty(true);
  }
  function updateQuestion(index: number, patch: Partial<DraftQuestion>) {
    update({
      questions: draft.questions.map((q, i) =>
        i === index ? { ...q, ...patch } : q,
      ),
    });
  }
  return (
    <>
      <button
        className="back"
        onClick={() => {
          if (
            !dirty ||
            window.confirm("Изменения ещё не сохранены. Закрыть редактор?")
          )
            go(testId ? `test/${testId}` : "tests");
        }}
      >
        <ArrowLeft size={16} />
        {testId ? "К работе" : "Библиотека работ"}
      </button>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ВАШИ МАТЕРИАЛЫ</div>
          <h1>{testId ? "Редактировать работу" : "Новая работа"}</h1>
          <p>
            Объясните тему своими словами и добавьте вопросы с одним верным
            ответом.
          </p>
        </div>
      </div>
      {loading ? (
        <p role="status">Загружаем задания…</p>
      ) : (
        <form
          className="work-editor stack-form"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            try {
              const result = await api<{ id: string }>(
                testId ? `tests/${testId}/edit` : "tests",
                draft,
              );
              setDirty(false);
              await loadDataset(true);
              go(`test/${result.id ?? testId}`);
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <fieldset className="panel editor-basics" disabled={busy}>
            <legend>О работе</legend>
            <label>
              Название работы
              <input
                required
                maxLength={200}
                value={draft.title}
                placeholder="Например, Закон Ома: первые шаги"
                onChange={(e) => update({ title: e.target.value })}
              />
            </label>
            <div className="form-columns">
              <label>
                Предмет
                <select
                  aria-label="Предмет"
                  value={draft.subject_id}
                  onChange={(e) => update({ subject_id: e.target.value })}
                  required
                >
                  {dataset.subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Тема
                <input
                  required
                  maxLength={150}
                  value={draft.topic}
                  placeholder="Например, Электрический ток"
                  onChange={(e) => update({ topic: e.target.value })}
                />
              </label>
            </div>
            <label>
              Инструкция и текст материала
              <textarea
                rows={6}
                maxLength={20000}
                value={draft.description}
                placeholder="Что нужно прочитать, посмотреть и сделать перед ответами…"
                onChange={(e) => update({ description: e.target.value })}
              />
            </label>
            <p className="form-hint">
              Фото, аудио, видео и PDF можно добавить сразу после сохранения
              работы.
            </p>
          </fieldset>
          {draft.questions.map((q, index) => (
            <fieldset
              className="panel editor-question"
              key={index}
              disabled={busy}
            >
              <legend>Задание {index + 1}</legend>
              <label>
                Текст задания
                <textarea
                  required
                  maxLength={500}
                  rows={3}
                  value={q.title}
                  onChange={(e) =>
                    updateQuestion(index, { title: e.target.value })
                  }
                />
              </label>
              <p className="form-hint">
                Введите варианты и отметьте правильный ответ. Ученик не увидит
                вашу отметку.
              </p>
              <div className="editor-options">
                {q.options.map((o, oi) => (
                  <div className="editor-option" key={o.id}>
                    <input
                      type="radio"
                      name={`correct-${index}`}
                      aria-label={`Правильный ответ ${oi + 1}, задание ${index + 1}`}
                      checked={q.correct_option === o.id}
                      onChange={() =>
                        updateQuestion(index, { correct_option: o.id })
                      }
                    />
                    <input
                      required
                      maxLength={500}
                      aria-label={`Вариант ${oi + 1}, задание ${index + 1}`}
                      placeholder={`Вариант ${oi + 1}`}
                      value={o.text}
                      onChange={(e) =>
                        updateQuestion(index, {
                          options: q.options.map((item, i) =>
                            i === oi ? { ...item, text: e.target.value } : item,
                          ),
                        })
                      }
                    />
                    {q.options.length > 2 && (
                      <button
                        className="icon-button"
                        type="button"
                        aria-label={`Удалить вариант ${oi + 1}, задание ${index + 1}`}
                        onClick={() => {
                          const options = q.options.filter(
                            (item) => item.id !== o.id,
                          );
                          updateQuestion(index, {
                            options,
                            correct_option:
                              q.correct_option === o.id
                                ? options[0].id
                                : q.correct_option,
                          });
                        }}
                      >
                        <Trash2 size={16} />
                      </button>
                    )}
                  </div>
                ))}
              </div>
              <div className="form-buttons">
                {q.options.length < 6 && (
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => {
                      const id = "abcdef"
                        .split("")
                        .find(
                          (letter) => !q.options.some((o) => o.id === letter),
                        )!;
                      updateQuestion(index, {
                        options: [...q.options, { id, text: "" }],
                      });
                    }}
                  >
                    <Plus size={16} />
                    Ещё вариант
                  </button>
                )}
                {draft.questions.length > 1 && (
                  <button
                    type="button"
                    className="text-button danger-text"
                    onClick={() =>
                      update({
                        questions: draft.questions.filter(
                          (_, i) => i !== index,
                        ),
                      })
                    }
                  >
                    Удалить задание
                  </button>
                )}
              </div>
            </fieldset>
          ))}
          {draft.questions.length < 40 && (
            <button
              type="button"
              className="button secondary add-question"
              disabled={busy}
              onClick={() =>
                update({ questions: [...draft.questions, newQuestion()] })
              }
            >
              <Plus size={18} />
              Добавить задание
            </button>
          )}
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <div className="editor-save panel">
            <div>
              <b>Заданий: {draft.questions.length}</b>
              <p>
                Работа появится в вашей библиотеке. Назначить её можно следующим
                шагом.
              </p>
            </div>
            <button
              className="button primary"
              disabled={busy || !draft.subject_id}
            >
              {busy ? "Сохраняем…" : "Сохранить работу"}
            </button>
          </div>
        </form>
      )}
    </>
  );
}
