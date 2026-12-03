import type { Translate } from "../app/localization";

export type Section =
  | "Resumen"
  | "Campañas"
  | "Contenido"
  | "Equipo IA"
  | "Aprobaciones"
  | "Analíticas"
  | "Facturación"
  | "Configuración";

const sectionMessage: Record<Section, Parameters<Translate>[0]> = {
  Resumen: "nav.home",
  Campañas: "nav.campaigns",
  Contenido: "nav.content",
  "Equipo IA": "nav.aiTeam",
  Aprobaciones: "nav.approvals",
  Analíticas: "nav.analytics",
  Facturación: "nav.billing",
  Configuración: "nav.settings",
};

export function getSectionLabel(section: Section, t: Translate) {
  return t(sectionMessage[section]);
}
