import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { loadDataset } from "./data";
import "./styles.css";

function Bootstrap() {
  const [state, setState] = React.useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [retry, setRetry] = React.useState(0);
  React.useEffect(() => {
    let active = true;
    loadDataset()
      .then(() => {
        if (active) setState("ready");
      })
      .catch(() => {
        if (active) setState("error");
      });
    return () => {
      active = false;
    };
  }, [retry]);
  if (state === "ready") return <App />;
  return (
    <div className="bootstrap" role="status">
      <span className="brand-mark">к</span>
      <h1>
        {state === "loading"
          ? "Готовим ваше пространство…"
          : "Не удалось загрузить данные"}
      </h1>
      <p>
        {state === "loading"
          ? "Классы, работы и маленькие победы."
          : "Проверьте соединение и попробуйте ещё раз."}
      </p>
      {state === "error" && (
        <button
          className="button primary"
          onClick={() => {
            setState("loading");
            setRetry((n) => n + 1);
          }}
        >
          Повторить загрузку
        </button>
      )}
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Bootstrap />
  </React.StrictMode>,
);
