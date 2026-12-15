"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { ArchivePanel } from "../../archive-panel";
import { PageHeader } from "../../ui";

interface Org {
  id: string;
  name: string;
}

export default function SuperArchivePage() {
  const { t, L } = useT();
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [orgId, setOrgId] = useState("");

  useEffect(() => {
    apiFetch<Org[]>("/api/v1/admin/organizations")
      .then((list) => {
        setOrgs(list);
        if (list[0]) setOrgId(list[0].id);
      })
      .catch(() => {});
  }, []);

  return (
    <>
      <PageHeader title={L("Работы вузов", "OTM ishlari", "University papers")} />
      <div className="px-4 md:px-6 pt-5">
        <label className="block max-w-sm">
          <span className="field-label">{t("Организация")}</span>
          <select className="field" value={orgId} onChange={(e) => setOrgId(e.target.value)}>
            {orgs.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ArchivePanel key={orgId} base="/api/v1/admin/archive" query={`?org_id=${orgId}`} disabled={!orgId} />
    </>
  );
}
