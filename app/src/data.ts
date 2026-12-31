import dataUrl from "./generated/demo.json?url";

export type Role = "teacher" | "student";
export type Status = "completed" | "in_progress" | "not_started";
export interface User {
  id: string;
  role: Role;
  first_name: string;
  last_name: string;
}
export interface Classroom {
  id: string;
  name: string;
  teacher_id: string;
}
export interface Task {
  id: string;
  title: string;
  order: number;
  correct: boolean | null;
}
export interface Attempt {
  id: string;
  status: string;
  started_at: string;
  finished_at: string;
  correct: number;
  answered: number;
  total: number;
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
}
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
}
export let dataset: Dataset;
let pending: Promise<void> | null = null;
export function loadDataset(): Promise<void> {
  if (dataset) return Promise.resolve();
  if (!pending)
    pending = fetch(dataUrl)
      .then(async (response) => {
        if (!response.ok)
          throw new Error("Не удалось загрузить демонстрационные данные");
        dataset = (await response.json()) as Dataset;
      })
      .catch((error) => {
        pending = null;
        throw error;
      });
  return pending;
}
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
        row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(";"),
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
