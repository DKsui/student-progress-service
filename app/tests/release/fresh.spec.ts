import { test, expect, type Page } from "@playwright/test";
import { mkdir } from "node:fs/promises";

const password = "A learning journey 2026!";
async function navigate(page: Page, name: string) {
  await expect(page.locator(".app-shell")).toBeVisible();
  const menu = page.getByRole("button", { name: "Открыть меню", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("navigation").getByRole("button", { name }).click();
}
async function register(page: Page, email: string, student = false) {
  await page.goto("/");
  await page.getByRole("button", { name: "Регистрация", exact: true }).click();
  if (student)
    await page
      .getByRole("button", { name: "Ученик Мой путь и достижения" })
      .click();
  await page
    .getByLabel("Имя", { exact: true })
    .fill(student ? "Елена" : "Ольга");
  await page.getByLabel("Фамилия", { exact: true }).fill("Тестовая");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Пароль", { exact: true }).fill(password);
  await page
    .getByRole("button", { name: "Создать аккаунт", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Выйти", exact: true }),
  ).toBeVisible();
}
async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Пароль", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Выйти", exact: true }),
  ).toBeVisible();
}

test("fresh application shows no demo and installs a public-only PWA", async ({
  page,
  context,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: "Войти", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Демо", exact: true }),
  ).toHaveCount(0);
  const bootstrap = await (await page.request.get("/api/bootstrap")).json();
  expect(bootstrap.demo_profiles).toEqual([]);
  expect(bootstrap.user).toBeNull();
  expect(bootstrap.dataset.users).toEqual([]);
  expect(bootstrap.dataset.classes).toEqual([]);
  expect(bootstrap.dataset.catalog).toEqual([]);
  const manifest = await (
    await page.request.get("/manifest.webmanifest")
  ).json();
  expect(manifest.display).toBe("standalone");
  expect(
    manifest.icons.some((icon: { sizes: string }) => icon.sizes === "512x512"),
  ).toBeTruthy();
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Войти", exact: true }),
  ).toBeVisible();
  const cached = await page.evaluate(async () =>
    (
      await Promise.all(
        (await caches.keys()).map(async (key) =>
          (await (await caches.open(key)).keys()).map((r) => r.url),
        ),
      )
    ).flat(),
  );
  expect(cached.every((url) => !url.includes("/api/"))).toBeTruthy();
  await context.setOffline(true);
  await page.reload();
  await expect(page.locator("h1")).toContainText(
    /соединен|соединён|связ|сети|интернет/i,
  );
  await context.setOffline(false);
});

test("teacher authors text and photo, rotates invite, student completes assigned work", async ({
  page,
  browser,
}, info) => {
  const suffix = `${info.project.name}-${Date.now()}`;
  const teacherEmail = `teacher-${suffix}@example.test`;
  const studentEmail = `student-${suffix}@example.test`;
  await register(page, teacherEmail);
  await navigate(page, "Библиотека работ");
  await expect(
    page.getByRole("heading", { name: "Место для ваших первых заданий" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Создать работу", exact: true })
    .click();
  await page
    .getByLabel("Название работы", { exact: true })
    .fill("Моя первая работа");
  await page.getByLabel("Предмет", { exact: true }).selectOption("physics");
  await page.getByLabel("Тема", { exact: true }).fill("Энергия");
  await page
    .getByLabel("Инструкция и текст материала")
    .fill("Посмотрите рисунок. Выберите единицу измерения энергии.");
  await page
    .getByLabel("Текст задания", { exact: true })
    .fill("В каких единицах измеряется энергия?");
  await page.getByLabel("Вариант 1, задание 1", { exact: true }).fill("Джоуль");
  await page.getByLabel("Вариант 2, задание 1", { exact: true }).fill("Метр");
  await mkdir(".screenshots", { recursive: true });
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: `.screenshots/${info.project.name}-editor.png`,
    fullPage: true,
    animations: "disabled",
  });
  await page
    .getByRole("button", { name: "Сохранить работу", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Моя первая работа", exact: true }),
  ).toBeVisible();
  const workId = page.url().split("/test/")[1];
  await page.getByLabel("Файлы к работе").setInputFiles({
    name: "energy.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAACAAAAAYCAIAAAAUMWhjAAAANElEQVR4nGN88HYHAy0BE01NZxi1gAgwGgcEwWgQEQSjQUQQjAYRQTAaRATBaBARBDQPIgDJRwK14z0cPQAAAABJRU5ErkJggg==",
      "base64",
    ),
  });
  await expect(page.getByRole("status")).toContainText("Добавлено файлов: 1");
  await expect(page.getByRole("img", { name: "energy.png" })).toBeVisible();
  await page.getByRole("button", { name: "Редактировать задания" }).click();
  await expect(page.getByLabel("Название работы")).toHaveValue(
    "Моя первая работа",
  );
  await page.getByLabel("Название работы").fill("Энергия: проверяем себя");
  await page
    .getByRole("button", { name: "Сохранить работу", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Энергия: проверяем себя", exact: true }),
  ).toBeVisible();
  await navigate(page, "Мои классы");
  await page.locator("summary").click();
  await page.getByLabel("Название класса").fill("Онлайн-группа");
  await page.getByLabel("Предмет", { exact: true }).selectOption("physics");
  await page
    .getByRole("button", { name: "Создать класс", exact: true })
    .click();
  const oldCode = await page.locator(".invite-banner code").innerText();
  await page.getByRole("button", { name: "Заменить код", exact: true }).click();
  await page
    .getByRole("button", { name: "Создать новый код", exact: true })
    .click();
  await expect(page.locator(".invite-banner code")).not.toHaveText(oldCode);
  const code = await page.locator(".invite-banner code").innerText();
  expect(code).toHaveLength(32);
  await page.screenshot({
    path: `.screenshots/${info.project.name}-invitation.png`,
    fullPage: true,
    animations: "disabled",
  });

  const studentContext = await browser.newContext(info.project.use);
  const student = await studentContext.newPage();
  await register(student, studentEmail, true);
  await student.locator("summary").click();
  await student.getByLabel("Код приглашения", { exact: true }).fill(oldCode);
  await student
    .getByRole("button", { name: "Присоединиться", exact: true })
    .click();
  await expect(student.getByRole("alert")).toBeVisible();
  await student.getByLabel("Код приглашения", { exact: true }).fill(code);
  await student
    .getByRole("button", { name: "Присоединиться", exact: true })
    .click();
  await expect(
    student.getByRole("heading", { name: "Продолжаем, Елена?" }),
  ).toBeVisible();
  await page.goto(`/#/test/${workId}`);
  await page.reload();
  await page
    .getByRole("button", { name: "Назначить работу", exact: true })
    .click();
  await expect(page.getByRole("status")).toContainText("Работа назначена: 1");
  await expect(
    page.getByRole("button", { name: "Редактировать задания" }),
  ).toHaveCount(0);
  await student.reload();
  await student.locator(".work-row").first().click();
  await expect(student.getByRole("img", { name: "energy.png" })).toBeVisible();
  const attachmentUrl = await student
    .getByRole("img", { name: "energy.png" })
    .getAttribute("src");
  expect((await student.request.get(attachmentUrl!)).status()).toBe(200);
  await student
    .getByRole("button", { name: "Начать работу", exact: true })
    .click();
  await student.getByRole("radio", { name: "Джоуль", exact: true }).check();
  await student.getByRole("button", { name: "Сохранить черновик" }).click();
  await expect(student.getByRole("status")).toContainText("Черновик сохранён");
  await student.reload();
  await student.getByRole("button", { name: "Продолжить работу" }).click();
  await expect(
    student.getByRole("radio", { name: "Джоуль", exact: true }),
  ).toBeChecked();
  await student
    .getByRole("button", { name: "Отправить ответы", exact: true })
    .click();
  await expect(student.locator(".big-score")).toContainText("100%");
  await student.screenshot({
    path: `.screenshots/${info.project.name}-release-result.png`,
    fullPage: true,
    animations: "disabled",
  });
  await student.getByRole("button", { name: "Выйти", exact: true }).click();
  await expect(
    student.getByRole("button", { name: "Войти", exact: true }),
  ).toBeVisible();
  expect((await student.request.get(attachmentUrl!)).status()).toBe(401);
  await page.goto("/#/overview");
  await page.reload();
  await page.locator(".class-card").first().click();
  await page
    .getByRole("button", { name: "Открыть: Елена Тестовая", exact: true })
    .click();
  await expect(page.locator(".stat-card").first().locator("strong")).toHaveText(
    "1",
  );
  await studentContext.close();
});

test("an unrelated teacher cannot read another teacher library", async ({
  page,
}, info) => {
  await register(
    page,
    `outsider-${info.project.name}-${Date.now()}@example.test`,
  );
  await navigate(page, "Библиотека работ");
  await expect(page.locator(".test-card")).toHaveCount(0);
  const data = await (await page.request.get("/api/bootstrap")).json();
  expect(data.dataset.catalog).toEqual([]);
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Войти", exact: true }),
  ).toBeVisible();
});
