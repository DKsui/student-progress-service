import { useState } from "react";
import { Copy, RefreshCw } from "lucide-react";
import { api, loadDataset, type Classroom } from "./data";

export function InvitePanel({ classroom }: { classroom: Classroom }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [confirm, setConfirm] = useState(false);
  if (!classroom.invite_code) return null;
  return (
    <section className="invite-banner" aria-label="Приглашение в класс">
      <b>Пригласить ученика</b>
      <p>
        Передайте ученику адрес приложения и этот код. Он войдёт в свой аккаунт
        и присоединится в разделе «Мои классы».
      </p>
      <code>{classroom.invite_code}</code>
      {classroom.invite_expires_at && (
        <span>
          Код действует до{" "}
          {new Date(classroom.invite_expires_at).toLocaleDateString("ru")}. Уже
          присоединившиеся ученики остаются в классе после замены кода.
        </span>
      )}
      <div className="form-buttons">
        <button
          type="button"
          className="button secondary"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(
                `${window.location.origin}\nКод класса: ${classroom.invite_code}`,
              );
              setMessage("Адрес и код скопированы.");
              setError("");
            } catch {
              setError(
                "Не удалось скопировать автоматически. Выделите код и скопируйте вручную.",
              );
            }
          }}
        >
          <Copy size={16} />
          Скопировать приглашение
        </button>
        <button
          type="button"
          className="text-button"
          disabled={busy}
          onClick={() => setConfirm(true)}
        >
          <RefreshCw size={16} />
          Заменить код
        </button>
      </div>
      {confirm && (
        <div className="inline-confirm">
          <p>Старый код перестанет принимать новых учеников. Создать новый?</p>
          <div className="form-buttons">
            <button
              className="button secondary"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setError("");
                setMessage("");
                try {
                  await api(`classes/${classroom.id}/invite/rotate`);
                  await loadDataset(true);
                  setConfirm(false);
                  setMessage(
                    "Новый код готов. Передайте его ученикам, которых хотите пригласить.",
                  );
                } catch (e) {
                  setError((e as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              Создать новый код
            </button>
            <button
              className="text-button"
              disabled={busy}
              onClick={() => setConfirm(false)}
            >
              Отмена
            </button>
          </div>
        </div>
      )}
      {message && (
        <p className="form-success" role="status">
          {message}
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

export function PasswordRecovery({ cancel }: { cancel: () => void }) {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <div>
      <h3>Восстановление пароля</h3>
      <p>
        Введите email своего аккаунта. Если он зарегистрирован, мы отправим
        ссылку для нового пароля.
      </p>
      <form
        className="stack-form"
        onSubmit={async (e) => {
          e.preventDefault();
          const email = new FormData(e.currentTarget).get("email");
          setBusy(true);
          setError("");
          try {
            await api("auth/password-reset", { email });
            setMessage(
              "Если аккаунт существует, письмо придёт на указанный адрес. Проверьте также папку «Спам».",
            );
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label>
          Email
          <input
            name="email"
            type="email"
            autoComplete="email"
            maxLength={150}
            required
            disabled={busy}
          />
        </label>
        {message && (
          <p className="form-success" role="status">
            {message}
          </p>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button className="button primary" disabled={busy}>
          Отправить ссылку
        </button>
        <button className="text-button" type="button" onClick={cancel}>
          Вернуться ко входу
        </button>
      </form>
    </div>
  );
}

export function ResetPassword({ uid, token }: { uid: string; token: string }) {
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <main className="account-page">
      <section className="panel stack-form">
        <span className="brand-mark">к</span>
        <h1>{done ? "Пароль обновлён" : "Новый пароль"}</h1>
        {done ? (
          <>
            <p>Теперь войдите с новым паролем. Предыдущие сеансы завершены.</p>
            <a
              className="button primary"
              href="#/overview"
              onClick={() => void loadDataset(true)}
            >
              Перейти ко входу
            </a>
          </>
        ) : (
          <form
            className="stack-form"
            onSubmit={async (e) => {
              e.preventDefault();
              const fields = new FormData(e.currentTarget);
              if (fields.get("password") !== fields.get("repeat")) {
                setError("Пароли не совпадают.");
                return;
              }
              setBusy(true);
              setError("");
              try {
                await api("auth/password-reset/confirm", {
                  uid,
                  token,
                  password: fields.get("password"),
                });
                await loadDataset(true);
                setDone(true);
              } catch (e) {
                setError((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <p>
              Используйте длинную фразу от 15 символов, которую не используете в
              других сервисах.
            </p>
            <label>
              Новый пароль
              <input
                type="password"
                name="password"
                autoComplete="new-password"
                minLength={15}
                maxLength={256}
                required
              />
            </label>
            <label>
              Повторите пароль
              <input
                type="password"
                name="repeat"
                autoComplete="new-password"
                minLength={15}
                maxLength={256}
                required
              />
            </label>
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            <button className="button primary" disabled={busy}>
              {busy ? "Сохраняем…" : "Сохранить новый пароль"}
            </button>
            <a href="#/overview">Вернуться ко входу</a>
          </form>
        )}
      </section>
    </main>
  );
}
