import type { Metadata } from "next";
import { ContactsView } from "../views";

export const metadata: Metadata = { title: "Контакты · Aloqa — Markly" };

export default function Page() {
  return <ContactsView />;
}
