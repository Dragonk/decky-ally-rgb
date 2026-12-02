import { useSyncExternalStore } from "react";
import type { LanguagePref } from "./types";

export type Lang = "en" | "pl";

let current: Lang = "en";
const listeners = new Set<() => void>();

export function lang(): Lang {
  return current;
}

export function setLang(next: Lang): void {
  if (next === current) return;
  current = next;
  listeners.forEach((fn) => fn());
}

export function subscribeLang(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function useLang(): Lang {
  return useSyncExternalStore(subscribeLang, lang);
}

export function pickLang(
  navigatorLanguage: string | undefined,
  steamLanguage: string | undefined,
  override: LanguagePref = "auto"
): Lang {
  if (override === "pl" || override === "en") {
    return override;
  }
  const steam = (steamLanguage ?? "").trim().toLowerCase();
  if (steam === "polish" || steam === "pl") {
    return "pl";
  }
  const nav = (navigatorLanguage ?? "").trim().toLowerCase();
  if (nav.startsWith("pl")) {
    return "pl";
  }
  return "en";
}

export function t(source: string, args?: unknown[]): string {
  let text = current === "pl" ? (PL[source] ?? source) : source;
  if (args) {
    args.forEach((a, i) => {
      text = text.split(`{${i}}`).join(String(a));
    });
  }
  return text;
}

const PL: Record<string, string> = {
  "LED Lighting": "Podświetlenie LED",
  "Enable thumbstick RGB rings": "Włącz podświetlenie pierścieni analogów",
  "Brightness": "Jasność",
  "Mode": "Tryb",
  "Off": "Wyłączone",
  "Static": "Stały",
  "Breathing": "Oddychanie",
  "Color Cycle": "Cykl kolorów",
  "Rainbow": "Tęcza",
  "Strobing": "Stroboskop / Puls",
  "4 Zones": "4 strefy",
  "Battery": "Bateria",
  "Speed": "Prędkość",
  "Slow": "Wolno",
  "Medium": "Średnio",
  "High": "Szybko",
  "Direction": "Kierunek",
  "Left": "W lewo",
  "Right": "W prawo",
  "Color Presets": "Szybkie kolory",
  "Primary Color": "Kolor główny",
  "Secondary Color": "Drugi kolor",
  "Red": "Czerwony",
  "Green": "Zielony",
  "Blue": "Niebieski",
  "Selected Zone": "Wybrana strefa",
  "Left Stick (Left Half)": "Lewy analog (lewa połówka)",
  "Left Stick (Right Half)": "Lewy analog (prawa połówka)",
  "Right Stick (Left Half)": "Prawy analog (lewa połówka)",
  "Right Stick (Right Half)": "Prawy analog (prawa połówka)",
  "Copy Left Stick to Right": "Kopiuj lewy analog na prawy",
  "Battery Status": "Stan baterii",
  "{0}% — {1}": "{0}% — {1}",
  "Charging": "Ładowanie",
  "Discharging": "Rozładowywanie",
  "Full": "Naładowana",
  "Not charging": "Nie ładuje",
  "Unknown": "Nieznany",
  "Pulse while charging": "Pulsuj podczas ładowania",
  "Smooth red → yellow → green gradient": "Płynny gradient czerwony → żółty → zielony",
  "Sleep & Power": "Uśpienie i zasilanie",
  "Sleep animation (sysfs)": "Animacja w uśpieniu (sysfs)",
  "Boot / shutdown animation": "Animacja przy starcie / wyłączaniu",
  "Charging animation while asleep": "Animacja ładowania w uśpieniu",
  "Device & Diagnostics": "Urządzenie i diagnostyka",
  "HID Controller": "Kontroler HID",
  "Connected": "Połączony",
  "Not found": "Nie wykryto",
  "Sysfs LED": "Węzeł sysfs LED",
  "Available": "Dostępny",
  "Unavailable": "Niedostępny",
  "Re-initialize HID Controller": "Re-inicjuj kontroler HID",
  "Re-initializing...": "Re-inicjowanie...",
  "Language": "Język",
  "Auto (Steam)": "Auto (Steam)",
  "Polish": "Polski",
  "English": "English",
  "Loading RGB controller...": "Ładowanie kontrolera RGB...",
  "ROG Cyan": "ROG Cyjan",
  "ROG Red": "ROG Czerwień",
  "Xbox Green": "Xbox Zieleń",
  "Purple": "Fioletowy",
  "Amber": "Bursztynowy",
  "White": "Biały",
  "Magenta": "Magenta",
  "Ice Blue": "Lodowy błękit",
};
