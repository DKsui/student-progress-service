export type Role = "teacher" | "student";
export type Status = "completed" | "in_progress" | "not_started";
export interface User {
  id: string;
  role: Role;
  first_name: string;
  last_name: string;
  email: string;
  is_demo: boolean;
}
export interface Classroom {
  id: string;
  name: string;
  teacher_id: string;
  subject_id: string;
  invite_code?: string;
  invite_expires_at?: string;
}
export interface Attachment {
  id: string;
  name: string;
  mime: string;
  size: number;
  url: string;
  kind: "image" | "audio" | "video" | "document";
}
export interface Task {
  id: string;
  title: string;
  order: number;
  correct: boolean | null;
  options: { id: string; text: string }[];
  answer: string;
}
export interface Attempt {
  id: string;
  status: string;
  started_at: string;
  finished_at: string;
  correct: number;
  answered: number;
  total: number;
  answers: {
    task_id: string;
    value: string;
    correct: boolean | null;
    legacy: boolean;
  }[];
}
export interface Work {
  assignment_id: string;
  test_id: string;
  title: string;
  topic: string;
  status: Status;
  attempt_id: string | null;
  tasks_total: number;
  tasks_answered: number;
  tasks_correct: number;
  accuracy_percent: number | null;
  assigned_at: string;
  attempts: Attempt[];
  tasks: Task[];
  subject_id: string;
  active_attempt: Attempt | null;
  description: string;
  attachments: Attachment[];
  editable: boolean;
}
export type LibraryTest = Pick<
  Work,
  | "test_id"
  | "title"
  | "topic"
  | "subject_id"
  | "tasks_total"
  | "tasks"
  | "description"
  | "attachments"
  | "editable"
>;
export interface Report {
  user: { user_id: string; full_name: string; class_id: string };
  progress: {
    tests_completed: number;
    tests_total: number;
    accuracy_average_percent: number | null;
  };
  tests: Work[];
}
interface Dataset {
  meta: {
    generated_at: string;
    synthetic: boolean;
    seed: number;
    counts: Record<string, number>;
  };
  users: User[];
  classes: Classroom[];
  memberships: { class_id: string; user_id: string }[];
  reports: Report[];
  subjects: { id: string; name: string; symbol: string }[];
  catalog: LibraryTest[];
}
export let dataset: Dataset;
export let currentUser: User | null = null;
export let demoProfiles: User[] = [];
export let passwordResetAvailable = false;
let csrf = "";
let pending: Promise<void> | null = null;
const sessionChannel =
  typeof BroadcastChannel !== "undefined"
    ? new BroadcastChannel("kontur-session")
    : null;
if (sessionChannel)
  sessionChannel.onmessage = () => {
    currentUser = null;
    if (dataset)
      dataset = {
        ...dataset,
        users: [],
        classes: [],
        memberships: [],
        reports: [],
        catalog: [],
      };
    window.dispatchEvent(new Event("kontur-refresh"));
    void loadDataset(true).catch(() => undefined);
  };
export function loadDataset(force = false): Promise<void> {
  if (dataset && !force) return Promise.resolve();
  if (force && pending) return pending.then(() => loadDataset(true));
  if (!pending)
    pending = fetch("/api/bootstrap", {
      credentials: "same-origin",
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Не удалось подключиться к серверу");
        const payload = await response.json();
        dataset = payload.dataset;
        currentUser = payload.user;
        demoProfiles = payload.demo_profiles;
        passwordResetAvailable = payload.password_reset_available === true;
        csrf = payload.csrf;
        window.dispatchEvent(new Event("kontur-refresh"));
      })
      .finally(() => {
        pending = null;
      });
  return pending;
}
export async function api<T = { ok: boolean }>(
  path: string,
  body: unknown = {},
): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
    body: JSON.stringify(body),
  });
  const result = await response
    .json()
    .catch(() => ({ error: "Сервер недоступен. Попробуйте ещё раз." }));
  if (!response.ok) {
    if (response.status === 401 && path !== "login") await loadDataset(true);
    throw new Error(result.error ?? "Не удалось выполнить действие");
  }
  if (
    ["login", "register", "logout", "auth/password-reset/confirm"].includes(
      path,
    )
  )
    sessionChannel?.postMessage("changed");
  return result as T;
}
export async function uploadAttachment(
  testId: string,
  file: File,
): Promise<void> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(`/api/tests/${testId}/attachments`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrf },
    body: form,
  });
  const result = await response.json().catch(() => ({
    error: "Не удалось загрузить файл. Проверьте соединение и размер файла.",
  }));
  if (!response.ok) {
    if (response.status === 401) await loadDataset(true);
    throw new Error(result.error ?? "Не удалось загрузить файл");
  }
}
export const subjectName = (id: string) =>
  dataset.subjects.find((s) => s.id === id)?.name ?? id;
export const fullName = (user: User) => `${user.first_name} ${user.last_name}`;
export const initials = (name: string) =>
  name
    .split(" ")
    .slice(0, 2)
    .map((p) => p[0])
    .join("");
export const percent = (value: number | null) =>
  value === null
    ? "—"
    : `${new Intl.NumberFormat("ru", { maximumFractionDigits: 2 }).format(value)}%`;
export const shortDate = (date: string) =>
  new Date(date).toLocaleDateString("ru", {
    day: "numeric",
    month: "short",
    timeZone: "Europe/Moscow",
  });
export const statusLabels: Record<Status, string> = {
  completed: "Завершена",
  in_progress: "В процессе",
  not_started: "Не начата",
};
export function classesFor(user: User) {
  return dataset.classes.filter((c) =>
    user.role === "teacher"
      ? c.teacher_id === user.id
      : dataset.memberships.some(
          (m) => m.user_id === user.id && m.class_id === c.id,
        ),
  );
}
export function reportsFor(user: User) {
  const allowed = new Set(classesFor(user).map((c) => c.id));
  return dataset.reports.filter(
    (r) =>
      allowed.has(r.user.class_id) &&
      (user.role === "teacher" || r.user.user_id === user.id),
  );
}
export function summary(reports: Report[]) {
  const scores = reports
    .map((r) => r.progress.accuracy_average_percent)
    .filter((n): n is number => n !== null);
  const total = reports.reduce((n, r) => n + r.progress.tests_total, 0);
  const completed = reports.reduce((n, r) => n + r.progress.tests_completed, 0);
  return {
    total,
    completed,
    students: new Set(reports.map((r) => r.user.user_id)).size,
    average: scores.length
      ? Math.round((scores.reduce((a, b) => a + b, 0) / scores.length) * 100) /
        100
      : null,
    completion: total ? Math.round((completed / total) * 100) : 0,
    needsPractice: reports.filter(
      (r) =>
        r.progress.accuracy_average_percent !== null &&
        r.progress.accuracy_average_percent < 60,
    ).length,
  };
}
export function exportRoster(reports: Report[]) {
  const rows = [
    ["Ученик", "Класс", "Завершено", "Назначено", "Средняя точность (%)"],
    ...reports.map((r) => [
      r.user.full_name,
      dataset.classes.find((c) => c.id === r.user.class_id)?.name ?? "",
      r.progress.tests_completed,
      r.progress.tests_total,
      r.progress.accuracy_average_percent ?? "",
    ]),
  ];
  const text =
    "\ufeff" +
    rows
      .map((row) =>
        row
          .map((cell) => {
            const value =
              typeof cell === "string" && /^[=+@\-\t\r]/.test(cell)
                ? "'" + cell
                : String(cell);
            return `"${value.replaceAll('"', '""')}"`;
          })
          .join(";"),
      )
      .join("\r\n");
  const url = URL.createObjectURL(
    new Blob([text], { type: "text/csv;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "kontur-class-progress.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
