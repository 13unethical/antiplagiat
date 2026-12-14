"use client";

import { useEffect, useState, useCallback } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { Icon, Notice, PageHeader, Status, type Tone } from "../../ui";
import { useT } from "@/lib/i18n";

interface Teacher {
  id: string;
  email: string;
  full_name: string;
  status: string;
  personal_quota: number | null;
}

interface TeacherStats {
  active: number;
  pending_invitations: number;
  used: number;
  seats_limit: number;
  available: number;
}

const STATUS_LABEL: Record<string, string> = {
  active: "Активен",
  inactive: "Отключён",
  pending: "Приглашён",
};

const STATUS_TONE: Record<string, Tone> = { active: "green", inactive: "gray", pending: "amber" };

export default function TeachersPage() {
  const { t } = useT();
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [stats, setStats] = useState<TeacherStats | null>(null);
  const [checksStats, setChecksStats] = useState<Record<string, number>>({});
  const [showInvite, setShowInvite] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [editQuotaId, setEditQuotaId] = useState<string | null>(null);
  const [quotaInput, setQuotaInput] = useState("");
  const [msg, setMsg] = useState<{ text: string; kind: "ok" | "err" } | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchData = useCallback(async () => {
    try {
      const [t, s, cs] = await Promise.all([
        apiFetch<Teacher[]>("/api/v1/org/teachers"),
        apiFetch<TeacherStats>("/api/v1/org/teachers/stats"),
        apiFetch<Record<string, number>>("/api/v1/org/teachers/checks-stats"),
      ]);
      setTeachers(t);
      setStats(s);
      setChecksStats(cs);
    } catch {}
    finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  async function invite(e: React.FormEvent) {
    e.preventDefault();
    try {
      const inv = await apiFetch<{ token: string }>("/api/v1/org/invitations", {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail, role: "teacher" }),
      });
      setMsg({
        text: t("Приглашение создано. Токен: {token}", { token: inv.token }),
        kind: "ok",
      });
      setInviteEmail("");
      setShowInvite(false);
      fetchData();
    } catch (err) {
      setMsg({
        text: err instanceof ApiError ? err.message : t("Ошибка"),
        kind: "err",
      });
    }
  }

  async function saveQuota(teacher: Teacher) {
    const val = quotaInput.trim() === "" ? null : parseInt(quotaInput);
    if (quotaInput.trim() !== "" && (isNaN(val!) || val! < 0)) {
      setMsg({ text: t("Лимит должен быть целым числом ≥ 0"), kind: "err" });
      return;
    }
    try {
      await apiFetch(`/api/v1/org/teachers/${teacher.id}/quota?personal_quota=${val ?? ""}`, {
        method: "PATCH",
      });
      setEditQuotaId(null);
      fetchData();
    } catch (err) {
      setMsg({ text: err instanceof ApiError ? err.message : t("Ошибка"), kind: "err" });
    }
  }

  async function toggleStatus(teacher: Teacher) {
    const newStatus = teacher.status === "active" ? "inactive" : "active";
    try {
      await apiFetch(`/api/v1/org/teachers/${teacher.id}/status?status=${newStatus}`, {
        method: "PATCH",
      });
      fetchData();
    } catch (err) {
      setMsg({
        text: err instanceof ApiError ? err.message : t("Ошибка"),
        kind: "err",
      });
    }
  }

  const canInvite = stats ? stats.available > 0 : false;

  return (
    <>
      <PageHeader title={t("Преподаватели")}>
        {stats && (
          <span className="hidden sm:block text-xs text-gray-500 mr-2">
            {t("Занято {n} из {total} мест", { n: stats.used, total: stats.seats_limit })}
          </span>
        )}
        <button onClick={() => setShowInvite(!showInvite)} disabled={!canInvite} className="btn btn-primary">
          <Icon name="plus" />
          {t("Пригласить учителя")}
        </button>
      </PageHeader>

      {/* Invite form */}
      {showInvite && (
        <form
          onSubmit={invite}
          className="px-4 md:px-6 py-4 border-b bg-gray-50 flex flex-wrap gap-3 items-end"
        >
          <div className="flex-1 min-w-[220px] max-w-sm">
            <label className="field-label">
              {t("Email учителя")}
            </label>
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="teacher@school.uz"
              className="field"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              className="btn btn-primary"
            >
              {t("Отправить")}
            </button>
            <button
              type="button"
              onClick={() => setShowInvite(false)}
              className="btn btn-secondary"
            >
              {t("Отмена")}
            </button>
          </div>
        </form>
      )}

      {/* Message */}
      {msg && <Notice kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Notice>}

      {/* Teachers table */}
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{t("Имя")}</th>
              <th>Email</th>
              <th>
                {t("Проверок за месяц")}
              </th>
              <th>
                {t("Личный лимит")}
              </th>
              <th>{t("Статус")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={6} className="table-empty">
                  {t("Загрузка...")}
                </td>
              </tr>
            ) : teachers.length === 0 ? (
              <tr>
                <td colSpan={6} className="table-empty">
                  {t("Нет учителей. Нажмите «Пригласить учителя».")}
                </td>
              </tr>
            ) : (
              teachers.map((tc) => (
                <tr key={tc.id}>
                  <td className="font-medium text-gray-900">{tc.full_name || "—"}</td>
                  <td className="text-gray-500">{tc.email}</td>
                  <td className="text-gray-700">
                    {checksStats[tc.id] ?? 0}
                  </td>
                  <td>
                    {editQuotaId === tc.id ? (
                      <div className="flex items-center gap-1">
                        <input
                          type="number"
                          min={0}
                          className="field !w-28 !min-h-8"
                          placeholder={t("Без лимита")}
                          aria-label={t("Личный лимит")}
                          value={quotaInput}
                          onChange={(e) => setQuotaInput(e.target.value)}
                          autoFocus
                        />
                        <button onClick={() => saveQuota(tc)} className="link ml-2">{t("Сохранить")}</button>
                        <button onClick={() => setEditQuotaId(null)} className="link-danger ml-2">{t("Отмена")}</button>
                      </div>
                    ) : (
                      <button
                        onClick={() => { setEditQuotaId(tc.id); setQuotaInput(tc.personal_quota?.toString() ?? ""); }}
                        className="text-sm text-gray-700 hover:text-blue-700 hover:underline"
                      >
                        {tc.personal_quota != null ? t("{n} в месяц", { n: tc.personal_quota }) : t("Без лимита")}
                      </button>
                    )}
                  </td>
                  <td>
                    <Status tone={STATUS_TONE[tc.status]}>{STATUS_LABEL[tc.status] ? t(STATUS_LABEL[tc.status]) : tc.status}</Status>
                  </td>
                  <td>
                    {tc.status !== "pending" && (
                      <button
                        onClick={() => toggleStatus(tc)}
                        className={tc.status === "active" ? "link-danger" : "link"}
                      >
                        {tc.status === "active" ? t("Отключить") : t("Включить")}
                      </button>
                    )}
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
