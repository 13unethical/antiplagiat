"use client";

import { useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { Notice, PageHeader, Status } from "../../ui";
import { useT } from "@/lib/i18n";
import { BASE_URL } from "@/lib/public";

interface ApiKeyInfo {
  id: string;
  key_prefix: string;
  is_active: boolean;
  created_at: string;
  last_used_at: string | null;
}

interface ApiKeyCreated extends ApiKeyInfo {
  raw_key: string;
}

export default function ApiKeysPage() {
  const { t, L, date } = useT();
  const [apiKey, setApiKey] = useState<ApiKeyInfo | null>(null);
  const [newKey, setNewKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [rotating, setRotating] = useState(false);
  const [copied, setCopied] = useState(false);
  const [exampleCopied, setExampleCopied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<ApiKeyInfo | null>("/api/v1/org/api-key")
      .then(setApiKey)
      .catch(() => setApiKey(null))
      .finally(() => setLoading(false));
  }, []);

  async function rotateKey() {
    if (apiKey && !confirm(t("Выпустить новый ключ? Старый перестанет работать немедленно."))) return;
    setRotating(true);
    setError("");
    setNewKey(null);
    try {
      const created = await apiFetch<ApiKeyCreated>("/api/v1/org/api-key/rotate", { method: "POST" });
      setApiKey(created);
      setNewKey(created.raw_key);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("Ошибка"));
    } finally {
      setRotating(false);
    }
  }

  async function copyKey() {
    if (!newKey) return;
    await navigator.clipboard.writeText(newKey);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  async function copyExample() {
    await navigator.clipboard.writeText(example);
    setExampleCopied(true);
    setTimeout(() => setExampleCopied(false), 2000);
  }

  const example = `curl -X POST ${BASE_URL}/api/v1/checks \\
  -H "X-API-Key: ${apiKey?.key_prefix ?? "sk-antipla"}..." \\
  -F "file=@document.docx" \\
  -F "work_title=${t("Курсовая работа")}" \\
  -F "student_name=${t("Иванов Иван")}" \\
  -F "webhook_url=https://your-server.com/webhook"`;

  return (
    <>
      <PageHeader title={t("API-ключ")}>
        <a href={`${BASE_URL}/docs`} target="_blank" rel="noreferrer" className="btn btn-secondary">
          {L("Документация", "Hujjatlar", "Docs")}
        </a>
      </PageHeader>

      {error && <Notice kind="err" onClose={() => setError("")}>{error}</Notice>}

      <div className="px-4 md:px-6 py-5 max-w-4xl space-y-8">
        <section>
          <p className="mb-4 text-gray-600">
            {L(
              "Ключ нужен, чтобы отправлять работы на проверку из вашей системы, например из LMS.",
              "Kalit ishlarni oʻz tizimingizdan, masalan LMSdan tekshiruvga yuborish uchun kerak.",
              "Use this key to send papers for checking from your own system, such as an LMS.",
            )}
          </p>

          <div className="rounded-[20px] bg-gray-100 p-5">
            {loading ? (
              <p className="text-sm text-gray-500">{t("Загрузка...")}</p>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <h2 className="text-sm font-medium text-gray-600">{t("Ключ организации")}</h2>
                    {apiKey && (
                      <Status tone={apiKey.is_active ? "green" : "red"}>{apiKey.is_active ? t("Активен") : t("Отозван")}</Status>
                    )}
                  </div>
                  {apiKey ? (
                    <>
                      <p className="mt-2 font-mono text-xl text-gray-900 break-all">{apiKey.key_prefix}••••••••</p>
                      <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-600">
                        <span>{t("Выдан: {d}", { d: date(apiKey.created_at) })}</span>
                        {apiKey.last_used_at && <span>{t("Использован: {d}", { d: date(apiKey.last_used_at) })}</span>}
                      </p>
                    </>
                  ) : (
                    <p className="mt-1 text-sm text-gray-600">{t("Ключ ещё не выпущен")}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={rotateKey}
                  disabled={rotating}
                  className={`btn max-sm:w-full ${apiKey ? "bg-surface text-gray-900 hover:bg-gray-200" : "btn-primary"}`}
                >
                  {rotating ? t("Загрузка...") : apiKey ? t("Перевыпустить") : t("Выпустить ключ")}
                </button>
              </div>
            )}

            {newKey && (
              <div className="mt-5 rounded-[12px] bg-surface p-4" role="status">
                <p className="text-sm font-medium text-gray-900">{t("Скопируйте ключ, он показывается только один раз")}</p>
                <div className="mt-3 flex flex-wrap items-center gap-3">
                  <code className="flex-1 min-w-[200px] font-mono text-sm break-all">{newKey}</code>
                  <button type="button" onClick={copyKey} className="btn btn-primary max-sm:w-full">
                    {copied ? t("Скопировано") : t("Копировать")}
                  </button>
                </div>
                <p className="mt-3 text-xs text-gray-600">{t("После закрытия страницы ключ не восстановить.")}</p>
              </div>
            )}
          </div>
        </section>

        <section>
          <h2 className="mb-3 text-base font-semibold">{t("Пример запроса")}</h2>
          <div className="rounded-[20px] bg-[#17181b] text-gray-100 p-5">
            <div className="flex items-center justify-between gap-3 -mt-2 -mr-2">
              <p className="text-xs text-gray-400">cURL</p>
              <button type="button" onClick={copyExample} className="btn text-gray-300 hover:bg-white/10 hover:text-white">
                {exampleCopied ? t("Скопировано") : t("Копировать")}
              </button>
            </div>
            <pre className="mt-2 text-[13px] leading-6 font-mono whitespace-pre-wrap break-words">{example}</pre>
          </div>
        </section>

        <section>
          <h2 className="mb-3 text-base font-semibold">{L("Что умеет API", "API imkoniyatlari", "What the API can do")}</h2>
          <ul className="rounded-[20px] bg-gray-100 p-2">
            {[
              ["POST", "/api/v1/checks", "Загрузить файл и запустить проверку"],
              ["GET", "/api/v1/checks/{id}", "Статус и результат проверки"],
              ["GET", "/api/v1/checks/{id}/report?format=json", "Скачать отчёт (json / text / html)"],
              ["POST", "/api/v1/checks/{id}/dispute", "Оспорить результат"],
            ].map(([method, path, desc]) => (
              <li key={path} className="flex items-start gap-3 rounded-[12px] px-3 py-2.5">
                <span
                  className={`shrink-0 w-12 rounded-md py-1 text-center font-mono text-xs ${
                    method === "POST" ? "bg-blue-100 text-blue-800" : "bg-gray-200 text-gray-700"
                  }`}
                >
                  {method}
                </span>
                <div className="min-w-0">
                  <p className="text-sm font-medium text-gray-900">{t(desc)}</p>
                  <code className="block mt-0.5 font-mono text-xs text-gray-600 break-all">{path}</code>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}
