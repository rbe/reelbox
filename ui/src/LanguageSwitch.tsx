import { useState } from "react";
import {
  LANGUAGES,
  type Language,
  type Translate,
  initialLanguage,
  rememberLanguage,
} from "./language";

// The language of the pages: the stored choice, then the browser language.
export function useLanguage(): [Language, (next: Language) => void] {
  const [language, setLanguage] = useState<Language>(initialLanguage);
  function choose(next: Language) {
    rememberLanguage(next);
    setLanguage(next);
  }
  return [language, choose];
}

// The switch between German and English (ADR-0026 decision 10 of rbe/finanzdesk).
export function LanguageSwitch({
  language,
  choose,
  t,
}: {
  language: Language;
  choose: (next: Language) => void;
  t: Translate;
}) {
  return (
    <div className="ui-chips" role="group" aria-label={t("language")}>
      {LANGUAGES.map((code) => (
        <button
          key={code}
          type="button"
          className="ui-chip"
          lang={code}
          aria-pressed={code === language}
          onClick={() => choose(code)}
        >
          {code === "de" ? t("german") : t("english")}
        </button>
      ))}
    </div>
  );
}
