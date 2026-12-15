"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { ArchivePanel } from "../../archive-panel";
import { PageHeader, Similarity, Tabs } from "../../ui";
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

interface ArchiveDoc {
  id: string;
  title: string;
  student_name: string | null;
  group_name: string | null;
  year: number | null;
  work_type: string | null;
  word_count: number;
  language: string;
  created_at: string;
}

export default function RepositoryPage() {
  const { t, L, num, date } = useT();
  const [tab, setTab] = useState<"checks" | "archives">("checks");
  const [docs, setDocs] = useState<RepoDoc[]>([]);
  const [archiveDocs, setArchiveDocs] = useState<ArchiveDoc[]>([]);
  const [loading, setLoading] = useState(true);
  const [archiveLoading, setArchiveLoading] = useState(true);

  async function fetchDocs() {
    try {
      const data = await apiFetch<RepoDoc[]>("/api/v1/org/repository");
      setDocs(data);
    } catch {}
    finally { setLoading(false); }
  }

  async function fetchArchiveDocs() {
    try {
      setArchiveDocs(await apiFetch<ArchiveDoc[]>("/api/v1/org/archive/documents"));
    } catch {
      /* ignore */
    } finally {
      setArchiveLoading(false);
    }
  }

  useEffect(() => {
    fetchDocs();
    fetchArchiveDocs();
    if (new URLSearchParams(window.location.search).get("tab") === "archives") setTab("archives");
  }, []);

  async function handleDelete(id: string) {
    if (!confirm(t("Удалить работу из базы? Она перестанет использоваться для сравнения.")))
      return;
    try {
      await apiFetch(`/api/v1/org/repository/${id}`, { method: "DELETE" });
      setDocs((prev) => prev.filter((d) => d.id !== id));
    } catch {}
  }

  async function handleDeleteArchive(id: string) {
    if (!confirm(t("Удалить работу из базы? Она перестанет использоваться для сравнения.")))
      return;
    try {
      await apiFetch(`/api/v1/org/archive/documents/${id}`, { method: "DELETE" });
      setArchiveDocs((prev) => prev.filter((d) => d.id !== id));
    } catch {}
  }

  return (
    <>
      <PageHeader title={t("База работ")} />
      <p className="px-4 md:px-6 pt-4 pb-2 text-gray-600 max-w-3xl">
        {L(
          "Новые проверки сравниваются с работами из этой базы. Так видно, если студент сдал чужую или старую работу.",
          "Yangi tekshiruvlar shu bazadagi ishlar bilan solishtiriladi. Talaba birovning yoki eski ishini topshirsa, bu koʻrinadi.",
          "New checks are compared with the papers in this database, so you can spot a reused or borrowed paper.",
        )}
      </p>
      <Tabs
        value={tab}
        onChange={setTab}
        options={[
          ["checks", L("Из проверок", "Tekshiruvlardan", "From checks")],
          ["archives", L("Из архивов", "Arxivlardan", "From archives")],
        ]}
      />

      {/* Панель не размонтируется, чтобы выбранный файл и идущая загрузка не терялись при смене вкладки */}
      <div className={tab === "archives" ? "" : "hidden"}>
        <ArchivePanel base="/api/v1/org/archive" onDone={fetchArchiveDocs} />
        <p className="px-4 md:px-6 py-3 border-b text-sm text-gray-600">
          {L(
            "Работы из загруженных ZIP. Удаление убирает их из базы сравнения.",
            "Yuklangan ZIP dagi ishlar. Oʻchirish ularni solishtirish bazasidan olib tashlaydi.",
            "Papers from uploaded ZIPs. Deleting removes them from the comparison database.",
          )}
        </p>
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>{t("Работа")}</th>
                <th>{t("Студент")}</th>
                <th>{t("Группа")}</th>
                <th>{L("Год", "Yil", "Year")}</th>
                <th>{t("Слов")}</th>
                <th>{t("Сохранено")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {archiveDocs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="table-empty">
                    {archiveLoading
                      ? t("Загрузка...")
                      : L("Работ из архивов пока нет", "Arxivdan ishlar hali yoʻq", "No archive papers yet")}
                  </td>
                </tr>
              ) : (
                archiveDocs.map((w) => (
                  <tr key={w.id}>
                    <td className="font-medium text-gray-900 max-w-[220px] truncate">{w.title || "—"}</td>
                    <td className="text-gray-700">{w.student_name || "—"}</td>
                    <td className="text-gray-500">{w.group_name || "—"}</td>
                    <td className="text-gray-500">{w.year ?? "—"}</td>
                    <td className="text-gray-500">{num(w.word_count)}</td>
                    <td className="text-gray-500 text-xs whitespace-nowrap">{date(w.created_at)}</td>
                    <td>
                      <button type="button" onClick={() => handleDeleteArchive(w.id)} className="link-danger">
                        {t("Удалить")}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className={tab === "checks" ? "" : "hidden"}>
      <p className="px-4 md:px-6 py-3 border-b text-sm text-gray-600">
        {L(
          "Работы, которые сохранили при проверке с согласия студента. По запросу работу можно удалить.",
          "Tekshiruv paytida talaba roziligi bilan saqlangan ishlar. Soʻrov boʻyicha ishni oʻchirish mumkin.",
          "Papers saved during checks with the student’s consent. A paper can be deleted on request.",
        )}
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
                  {loading ? t("Загрузка...") : L("Сохранённых работ пока нет", "Hali saqlangan ishlar yoʻq", "No saved papers yet")}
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
      </div>
    </>
  );
}
