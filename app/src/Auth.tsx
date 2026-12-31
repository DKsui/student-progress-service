import { useState } from "react";
import { ArrowRight, GraduationCap, Users } from "lucide-react";
import {
  api,
  currentUser,
  demoProfiles,
  fullName,
  loadDataset,
  passwordResetAvailable,
  type Role,
  type User,
} from "./data";
import { PasswordRecovery } from "./Account";

export default function Auth({ onLogin }: { onLogin: (user: User) => void }) {
  const [mode, setMode] = useState<"login" | "register" | "demo">(
    demoProfiles.length ? "demo" : "login",
  );
  const [role, setRole] = useState<Role>("teacher");
  const [selected, setSelected] = useState("u-900");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [recover, setRecover] = useState(false);
  const profiles = demoProfiles.filter((u) => u.role === role);
  return (
    <div className="login-page">
      <div className="login-story">
        <div className="brand">
          <span className="brand-mark">к</span>
          <span>
            контур<small>пространство обучения</small>
          </span>
        </div>
        <div className="story-copy">
          <div className="eyebrow">МАЛЕНЬКИЕ ШАГИ. БОЛЬШОЙ ПРОГРЕСС.</div>
          <h1>
            У каждого <br />
            свой темп. <br />
            <em>И свой путь.</em>
          </h1>
          <p>
            Разные предметы. Новые открытия.
            <br />
            Одно место для вашего прогресса.
          </p>
        </div>
        <div className="story-preview">
          <div className="preview-steps">
            <span>Учиться</span>
            <i />
            <span>Пробовать</span>
            <i />
            <span>Расти</span>
          </div>
        </div>
        <div className="story-footer">Учиться становится понятнее вместе.</div>
      </div>
      <div className="login-form-area">
        <div className="login-form">
          {recover ? (
            <PasswordRecovery cancel={() => setRecover(false)} />
          ) : (
            <>
              <div className="eyebrow">РАДЫ ВАС ВИДЕТЬ</div>
              <h2>Начнём с вас</h2>
              <p>
                {mode === "demo"
                  ? "Познакомьтесь с кабинетами на учебных профилях."
                  : mode === "register"
                    ? "Создайте своё пространство обучения."
                    : "Войдите в свой аккаунт."}
              </p>
              <div className="tabs auth-tabs" aria-label="Способ входа">
                {(
                  [
                    ["login", "Вход"],
                    ["register", "Регистрация"],
                    ...(demoProfiles.length ? [["demo", "Демо"]] : []),
                  ] as [typeof mode, string][]
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    className={mode === id ? "active" : ""}
                    onClick={() => {
                      setMode(id);
                      setError("");
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {mode !== "login" && (
                <div className="role-picker" aria-label="Роль">
                  {(
                    [
                      [
                        "teacher",
                        "Преподаватель",
                        "Классы и результаты",
                        Users,
                      ],
                      [
                        "student",
                        "Ученик",
                        "Мой путь и достижения",
                        GraduationCap,
                      ],
                    ] as const
                  ).map(([id, title, subtitle, Icon]) => (
                    <button
                      key={id}
                      type="button"
                      className={role === id ? "selected" : ""}
                      aria-pressed={role === id}
                      onClick={() => {
                        setRole(id);
                        setSelected(id === "teacher" ? "u-900" : "u-101");
                      }}
                    >
                      <Icon size={22} />
                      <span>{title}</span>
                      <small>{subtitle}</small>
                    </button>
                  ))}
                </div>
              )}
              <form
                className="stack-form"
                key={mode}
                onSubmit={async (event) => {
                  event.preventDefault();
                  setBusy(true);
                  setError("");
                  const fields = Object.fromEntries(
                    new FormData(event.currentTarget),
                  );
                  try {
                    if (mode === "demo") {
                      const profile = profiles.find((p) => p.id === selected);
                      await api("login", {
                        email: profile?.email,
                        password: "KonturDemo2026!",
                      });
                    } else
                      await api(mode === "register" ? "register" : "login", {
                        ...fields,
                        role,
                      });
                    await loadDataset(true);
                    if (currentUser) onLogin(currentUser);
                  } catch (e) {
                    setError((e as Error).message);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                {mode === "demo" ? (
                  <label>
                    Демонстрационный профиль
                    <select
                      value={selected}
                      onChange={(e) => setSelected(e.target.value)}
                    >
                      {profiles.map((p) => (
                        <option key={p.id} value={p.id}>
                          {fullName(p)}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  <>
                    {mode === "register" && (
                      <div className="form-columns">
                        <label>
                          Имя
                          <input
                            name="first_name"
                            autoComplete="given-name"
                            maxLength={60}
                            required
                          />
                        </label>
                        <label>
                          Фамилия
                          <input
                            name="last_name"
                            autoComplete="family-name"
                            maxLength={60}
                            required
                          />
                        </label>
                      </div>
                    )}
                    <label>
                      Email
                      <input
                        name="email"
                        type="email"
                        autoComplete="username"
                        maxLength={150}
                        required
                      />
                    </label>
                    <label>
                      Пароль
                      <input
                        name="password"
                        type="password"
                        autoComplete={
                          mode === "register"
                            ? "new-password"
                            : "current-password"
                        }
                        minLength={mode === "register" ? 15 : undefined}
                        maxLength={256}
                        required
                      />
                    </label>
                    {mode === "register" && (
                      <p className="form-hint">
                        Не менее 15 символов. Можно использовать длинную фразу.
                      </p>
                    )}
                    {mode === "register" && role === "student" && (
                      <label>
                        Код класса (если есть)
                        <input
                          name="invite_code"
                          maxLength={32}
                          autoComplete="off"
                          placeholder="Можно присоединиться позже"
                        />
                      </label>
                    )}
                  </>
                )}
                {error && (
                  <p role="alert" className="form-error">
                    {error}
                  </p>
                )}
                <button className="button primary login-submit" disabled={busy}>
                  {busy
                    ? "Подождите…"
                    : mode === "demo"
                      ? "Войти в демо"
                      : mode === "register"
                        ? "Создать аккаунт"
                        : "Войти"}{" "}
                  <ArrowRight size={17} />
                </button>
              </form>
              {mode === "login" && passwordResetAvailable && (
                <button
                  className="text-button recovery-link"
                  onClick={() => setRecover(true)}
                >
                  Забыли пароль?
                </button>
              )}
              <p className="auth-note">
                {mode === "demo"
                  ? "Учебные профили общедоступны. Новые ответы сохраняются. Для своего пространства используйте регистрацию."
                  : "Войдите на том же сайте, что и ваш преподаватель или ученик. Email используется как логин."}
              </p>
              <p className="auth-install-note">
                Можно добавить приложение на главный экран через меню браузера.
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
