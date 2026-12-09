import type { Metadata } from "next";
import { UniversitiesView } from "../views";

export const metadata: Metadata = { title: "Вузам и школам · OTM va maktablarga — Markly" };

export default function Page() {
  return <UniversitiesView />;
}
