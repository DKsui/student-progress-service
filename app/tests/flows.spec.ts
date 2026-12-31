import { test, expect, type Page } from "@playwright/test";
import data from "../src/generated/demo.json" with { type: "json" };
import { mkdir } from "node:fs/promises";

async function login(page: Page, role = "teacher", id = "u-900") {
  await page.goto("/");
  if (role === "student")
    await page
      .getByRole("button", { name: "Ученик Мой путь и достижения" })
      .click();
  await page.getByLabel("Демонстрационный профиль").selectOption(id);
  await page.getByRole("button", { name: "Войти в демо" }).click();
  await expect(
    page.getByRole("button", { name: "Выйти", exact: true }),
  ).toBeVisible();
}
async function navigate(page: Page, label: string) {
  await expect(page.locator(".app-shell")).toBeVisible();
  const menu = page.getByRole("button", { name: "Открыть меню", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: label })
    .click();
}

test("teacher explores a class, searches a student and opens a result", async ({
  page,
}) => {
  await login(page);
  await expect(
    page.getByRole("heading", { name: "Всё важное — перед вами." }),
  ).toBeVisible();
  await expect(page.locator(".class-card")).toHaveCount(2);
  await page.locator(".class-card").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "7А · Математика",
  );
  await page.getByLabel("Поиск ученика").fill("Анна Смирнова");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  const report = data.reports.find(
    (r) => r.user.user_id === "u-101" && r.user.class_id === "c-10",
  )!;
  await page
    .getByRole("button", { name: "Открыть: Анна Смирнова", exact: true })
    .click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Анна Смирнова",
  );
  await expect(page.locator(".stat-card").first().locator("strong")).toHaveText(
    String(report.progress.tests_completed),
  );
  await page.getByRole("button", { name: "Завершены", exact: true }).click();
  await expect(page.locator(".work-row")).toHaveCount(
    report.progress.tests_completed,
  );
  await page.locator(".work-row").first().click();
  await expect(page.locator(".task-row")).toHaveCount(6);
  await expect(
    page.getByText("Новые попытки сохраняют выбранные ответы.", {
      exact: false,
    }),
  ).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Анна Смирнова",
  );
});

test("class filters and export use the selected class", async ({ page }) => {
  await login(page);
  await page.locator(".class-card").first().click();
  await page.getByLabel("Поиск ученика").fill("никого-нет");
  await expect(
    page.getByRole("heading", { name: "Ничего не найдено" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Очистить поиск" }).click();
  await page.getByLabel("Фильтр учеников").selectOption("practice");
  const expected = data.reports.filter(
    (r) =>
      r.user.class_id === "c-10" &&
      r.progress.accuracy_average_percent !== null &&
      r.progress.accuracy_average_percent < 60,
  ).length;
  await expect(page.locator("tbody tr")).toHaveCount(expected);
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Скачать CSV" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("kontur-class-progress.csv");
  expect(await file.failure()).toBeNull();
});

test("student sees own classes, exact progress and pending work", async ({
  page,
}) => {
  await login(page, "student", "u-101");
  await expect(
    page.getByRole("heading", { name: "Продолжаем, Анна?" }),
  ).toBeVisible();
  await expect(page.getByLabel("Мой класс").locator("option")).toHaveCount(2);
  await page.getByLabel("Мой класс").selectOption("c-11");
  await expect(page).toHaveURL(/student\/u-101\/c-11/);
  await page.getByRole("button", { name: "Не начаты", exact: true }).click();
  const expected = data.reports
    .find((r) => r.user.user_id === "u-101" && r.user.class_id === "c-11")!
    .tests.filter((t) => t.status === "not_started").length;
  await expect(page.locator(".work-row")).toHaveCount(expected);
  await page.locator(".work-row").first().click();
  await expect(
    page.getByRole("heading", { name: "Работа ждёт первого шага" }),
  ).toBeVisible();
  await expect(page.getByText("Попыток пока нет.")).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Работа ждёт первого шага" }),
  ).toBeVisible();
});

test("a new student gets an honest empty state", async ({ page }) => {
  await login(page, "student", "u-112");
  await expect(page.locator(".stat-card").nth(1).locator("strong")).toHaveText(
    "—",
  );
  await expect(
    page.getByRole("heading", { name: "Первый результат ещё впереди" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Завершены", exact: true }).click();
  await expect(page.locator(".work-row")).toHaveCount(0);
});

test("the demo routing respects the selected profile and can switch users", async ({
  page,
}) => {
  await login(page, "teacher", "u-901");
  await expect(page.locator(".class-card").first()).toContainText(
    "7В · Физика",
  );
  await page.goto("/#/class/c-10");
  await expect(
    page.getByRole("heading", { name: "Вернёмся в своё пространство." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Начнём с вас" }),
  ).toBeVisible();
});

test("library search and question preview work", async ({ page }) => {
  await login(page);
  await navigate(page, "Библиотека работ");
  await page.getByLabel("Поиск теста").fill("дроби");
  await expect(page.locator(".test-card")).toHaveCount(3);
  await page.locator(".test-card").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Обыкновенные дроби",
  );
  await expect(page.locator(".task-row")).toHaveCount(6);
});

test("about dialog has keyboard dismissal and the page has no horizontal overflow", async ({
  page,
}) => {
  await login(page);
  await page
    .getByRole("button", { name: "О данных и расчётах", exact: true })
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflow).toBe(false);
});

test("screens render without browser errors", async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await mkdir(".screenshots", { recursive: true });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Начнём с вас" }),
  ).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: `.screenshots/${testInfo.project.name}-login.png`,
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: "Войти в демо" }).click();
  await expect(
    page.getByRole("heading", { name: "Всё важное — перед вами." }),
  ).toBeVisible();
  await page.screenshot({
    path: `.screenshots/${testInfo.project.name}-overview.png`,
    fullPage: true,
    animations: "disabled",
  });
  await navigate(page, "Библиотека работ");
  await page.getByRole("button", { name: "F Физика 8", exact: true }).click();
  await expect(page.locator(".test-card")).toHaveCount(8);
  await page.screenshot({
    path: `.screenshots/${testInfo.project.name}-library.png`,
    animations: "disabled",
  });
  await navigate(page, "Обзор");
  await page.locator(".class-card").first().click();
  await page.screenshot({
    path: `.screenshots/${testInfo.project.name}-class.png`,
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: "Открыть: Анна Смирнова" }).click();
  await page.screenshot({
    path: `.screenshots/${testInfo.project.name}-student.png`,
    fullPage: true,
    animations: "disabled",
  });
  await page.locator(".work-row").first().click();
  await page.screenshot({
    path: `.screenshots/${testInfo.project.name}-work.png`,
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await page
    .getByRole("button", { name: "Ученик Мой путь и достижения" })
    .click();
  await page.getByRole("button", { name: "Войти в демо" }).click();
  await expect(
    page.getByRole("heading", { name: "Продолжаем, Анна?" }),
  ).toBeVisible();
  await page.screenshot({
    path: `.screenshots/${testInfo.project.name}-my-progress.png`,
    fullPage: true,
    animations: "disabled",
  });
  expect(errors).toEqual([]);
});

test("data loading failure offers a working retry", async ({ page }) => {
  await page.route("**/api/bootstrap", (route) => route.abort());
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Не удалось загрузить данные" }),
  ).toBeVisible();
  await page.unroute("**/api/bootstrap");
  await page.getByRole("button", { name: "Повторить загрузку" }).click();
  await expect(
    page.getByRole("heading", { name: "Начнём с вас" }),
  ).toBeVisible();
});

test("keyboard skip link focuses content without changing the route", async ({
  page,
}) => {
  await login(page);
  await page.locator(".skip-link").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  await expect(
    page.getByRole("heading", { name: "Всё важное — перед вами." }),
  ).toBeVisible();
  await expect(page).toHaveURL(/#\/overview$/);
});

test("visible logout works inside a class and switches between both roles", async ({
  page,
}) => {
  await login(page);
  await page.locator(".class-card").first().click();
  const logout = page.getByRole("button", { name: "Выйти", exact: true });
  await expect(logout).toBeInViewport();
  await logout.click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Начнём с вас" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Ученик Мой путь и достижения" })
    .click();
  await page.getByRole("button", { name: "Войти в демо" }).click();
  await expect(
    page.getByRole("heading", { name: "Продолжаем, Анна?" }),
  ).toBeVisible();
  await logout.click();
  await page.getByLabel("Демонстрационный профиль").selectOption("u-901");
  await page.getByRole("button", { name: "Войти в демо" }).click();
  await expect(page.locator(".class-card").first()).toContainText("Физика");
});

test("library filters subjects and preserves the back route", async ({
  page,
}, info) => {
  await login(page);
  await navigate(page, "Библиотека работ");
  await page.getByRole("button", { name: "F Физика 8", exact: true }).click();
  await expect(page.locator(".test-card")).toHaveCount(8);
  await mkdir(".screenshots", { recursive: true });
  await page.screenshot({
    path: `.screenshots/${info.project.name}-library.png`,
  });
  await expect(page.locator(".test-card .subject-label").first()).toHaveText(
    "Физика",
  );
  await page.locator(".test-card").first().click();
  await expect(
    page.getByText("Создайте класс по предмету «Физика»", { exact: false }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Библиотека работ", exact: true })
    .last()
    .click();
  await expect(
    page.getByRole("heading", { name: "Работы для новых открытий." }),
  ).toBeVisible();
});

test("a student saves a draft, reloads, submits and sees saved answers", async ({
  page,
}) => {
  await login(page, "student", "u-124");
  await page.locator(".work-row").first().click();
  await page
    .getByRole("button", {
      name: /Начать работу|Продолжить работу|Попробовать ещё раз/,
    })
    .click();
  await page.locator("fieldset").first().getByRole("radio").first().check();
  await page.getByRole("button", { name: "Сохранить черновик" }).click();
  await expect(page.getByRole("status")).toContainText("Черновик сохранён");
  await page.reload();
  await page.getByRole("button", { name: "Продолжить работу" }).click();
  await expect(
    page.locator("fieldset").first().getByRole("radio").first(),
  ).toBeChecked();
  for (const field of await page.locator("fieldset").all())
    await field.getByRole("radio").first().check();
  await page.getByRole("button", { name: "Отправить ответы" }).click();
  await expect(
    page.getByRole("button", { name: "Попробовать ещё раз" }),
  ).toBeVisible();
  await expect(page.locator(".saved-answer").first()).toContainText("Ответ:");
  await page.reload();
  await expect(page.locator(".saved-answer").first()).toContainText("Ответ:");
});

test("new teacher creates class, student joins, teacher assigns and sees submission", async ({
  page,
}, info) => {
  const suffix = `${info.project.name}-${Date.now()}`;
  const teacherEmail = `teacher-${suffix}@example.test`;
  const studentEmail = `student-${suffix}@example.test`;
  async function register(email: string, student = false) {
    await page.goto("/");
    await page
      .getByRole("button", { name: "Регистрация", exact: true })
      .click();
    if (student)
      await page
        .getByRole("button", { name: "Ученик Мой путь и достижения" })
        .click();
    await page
      .getByLabel("Имя", { exact: true })
      .fill(student ? "Павел" : "Ирина");
    await page.getByLabel("Фамилия", { exact: true }).fill("Проверкина");
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Пароль", { exact: true }).fill("LearningJourney42!");
    await page
      .getByRole("button", { name: "Создать аккаунт", exact: true })
      .click();
  }
  async function signIn(email: string) {
    await page.getByRole("button", { name: "Вход", exact: true }).click();
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Пароль", { exact: true }).fill("LearningJourney42!");
    await page.getByRole("button", { name: "Войти", exact: true }).click();
  }
  await register(teacherEmail);
  await navigate(page, "Мои классы");
  await page.locator("summary").click();
  await page.getByLabel("Название класса").fill("Новый класс");
  await page
    .getByRole("combobox", { name: "Предмет", exact: true })
    .selectOption("physics");
  await page
    .getByRole("button", { name: "Создать класс", exact: true })
    .click();
  const code = await page.locator(".invite-banner code").innerText();
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await register(studentEmail, true);
  await page.locator("summary").click();
  await page.getByLabel("Код приглашения", { exact: true }).fill(code);
  await page
    .getByRole("button", { name: "Присоединиться", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Продолжаем, Павел?" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await signIn(teacherEmail);
  await navigate(page, "Библиотека работ");
  await page.getByRole("button", { name: "F Физика 8", exact: true }).click();
  await page.locator(".test-card").first().click();
  await page
    .getByRole("button", { name: "Назначить работу", exact: true })
    .click();
  await expect(page.getByRole("status")).toContainText("Работа назначена: 1");
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await signIn(studentEmail);
  await page.locator(".work-row").first().click();
  await page
    .getByRole("button", { name: "Начать работу", exact: true })
    .click();
  await expect(page.locator("fieldset")).toHaveCount(6);
  await page.screenshot({
    path: `.screenshots/${info.project.name}-runner.png`,
  });
  for (const field of await page.locator("fieldset").all())
    await field.getByRole("radio").first().check();
  await page.getByRole("button", { name: "Отправить ответы" }).click();
  await expect(
    page.getByRole("button", { name: "Попробовать ещё раз" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await signIn(teacherEmail);
  await page.locator(".class-card").first().click();
  await page
    .getByRole("button", { name: "Открыть: Павел Проверкина", exact: true })
    .click();
  await expect(page.locator(".stat-card").first().locator("strong")).toHaveText(
    "1",
  );
  await page.locator(".work-row").first().click();
  await expect(page.locator(".saved-answer").first()).toContainText("Ответ:");
});
