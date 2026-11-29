"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { PageHeader, Similarity } from "../../ui";
import { useT } from "@/lib/i18n";

interface RepoDoc {
  id: string;
  check_id: string;
  work_title: string | null;
  student_name: string | null;
  group_name: string | null;
  word_count: number | null;
  language: string | null;
  similarity_percent: number | null;
  created_at: string;
  teacher_email: string | null;
}

export default function RepositoryPage() {
  const { t, num, date } = useT();
  const [docs, setDocs] = useState<RepoDoc[]>([]);
  const [loading, setLoading] = useState(true);

  async function fetchDocs() {
    try {
      const data = await apiFetch<RepoDoc[]>("/api/v1/org/repository");
      setDocs(data);
    } catch {}
    finally { setLoading(false); }
  }

  useEffect(() => {
    fetchDocs();
  }, []);

  async function handleDelete(id: string) {
    if (!confirm(t("Удалить работу из репозитория? Она перестанет использоваться для сравнения.")))
      return;
    try {
      await apiFetch(`/api/v1/org/repository/${id}`, { method: "DELETE" });
      setDocs((prev) => prev.filter((d) => d.id !== id));
    } catch {}
  }

  return (
    <>
      <PageHeader title={t("Репозиторий работ")} />
      <p className="px-4 md:px-6 py-3 border-b text-gray-600">
        {!loading && `${t("Сохранено работ: {n}.", { n: docs.length })} `}
        {t("Сюда попадают работы, отмеченные «Сохранить в репозиторий», с согласия студента и школы. По запросу работу можно удалить.")}
      </p>

      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{t("Работа")}</th>
              <th>{t("Студент")}</th>
              <th>{t("Группа")}</th>
              <th>{t("Учитель")}</th>
              <th>{t("Слов")}</th>
              <th>{t("Совпадения")}</th>
              <th>{t("Сохранено")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {docs.length === 0 ? (
              <tr>
                <td
                  colSpan={8}
                  className="table-empty"
                >
                  {loading ? t("Загрузка...") : t("Репозиторий пуст")}
                </td>
              </tr>
            ) : (
              docs.map((w) => (
                <tr key={w.id}>
                  <td className="font-medium text-gray-900 max-w-[220px] truncate">
                    {w.work_title || "—"}
                  </td>
                  <td className="text-gray-700">{w.student_name || "—"}</td>
                  <td className="text-gray-500">{w.group_name || "—"}</td>
                  <td className="text-gray-500 text-xs">
                    {w.teacher_email || "—"}
                  </td>
                  <td className="text-gray-500">
                    {w.word_count != null ? num(w.word_count) : "—"}
                  </td>
                  <td>
                    <Similarity value={w.similarity_percent} />
                  </td>
                  <td className="text-gray-500 text-xs whitespace-nowrap">
                    {date(w.created_at)}
                  </td>
                  <td>
                    <button
                      onClick={() => handleDelete(w.id)}
                      className="link-danger"
                    >
                      {t("Удалить")}
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
