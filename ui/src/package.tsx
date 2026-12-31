// The UI package of reelbox (docs/adr/ADR-2026-12-14-vyu.md, rule 9 of the
// contract of rbe/orgme-contract). OrgMe imports "reelbox/ui". The consumer
// provides react, react-dom, @rbe/orgme-contract, and @rbe/orgme-ui, and
// loads "@rbe/orgme-ui/styles.css".
import type {
  SubsystemNavGroup,
  SubsystemPageProps,
  SubsystemRoute,
  SubsystemUiPackage,
} from "@rbe/orgme-contract";
import { type ComponentType, useMemo } from "react";
import "@rbe/orgme-ui/tokens.css";
import { ApiBase } from "./apiBase";
import { DownloadPage } from "./download/DownloadPage";
import { DownloadedPage } from "./downloaded/DownloadedPage";
import { JobsPage } from "./jobs/JobsPage";
import { type Language, type Translate, translator } from "./language";
import { LanguageSwitch, useLanguage } from "./LanguageSwitch";
import { SendTo } from "./sendTo";
import { TranscriptsPage } from "./transcripts/TranscriptsPage";
import "./styles.css";

// One page of the package: the API of the shell, the targets to send to, and
// the page. The shell owns the navigation, the body, and the language. Without
// a language of the shell, the page has its own switch.
function packagePage(
  Page: ComponentType<{ t: Translate }>,
): ComponentType<SubsystemPageProps> {
  function PackagePage({
    apiBase,
    sendTo,
    language: ofShell,
  }: SubsystemPageProps) {
    const [chosen, choose] = useLanguage();
    const language = ofShell ?? chosen;
    const t = useMemo(() => translator(language), [language]);
    return (
      <ApiBase.Provider value={apiBase}>
        <SendTo.Provider value={sendTo}>
          <div className="reelbox-ui" lang={language}>
            {!ofShell && (
              <LanguageSwitch language={language} choose={choose} t={t} />
            )}
            <Page t={t} />
          </div>
        </SendTo.Provider>
      </ApiBase.Provider>
    );
  }
  return PackagePage;
}

export const DownloadPackagePage = packagePage(DownloadPage);
export const DownloadedPackagePage = packagePage(DownloadedPage);
export const JobsPackagePage = packagePage(JobsPage);
export const TranscriptsPackagePage = packagePage(TranscriptsPage);

/** The pages of reelbox. Each path is relative to the mount place. */
export const routes: SubsystemRoute[] = [
  { path: "", Page: DownloadPackagePage },
  { path: "downloads", Page: DownloadedPackagePage },
  { path: "jobs", Page: JobsPackagePage },
  { path: "transcripts", Page: TranscriptsPackagePage },
];

/** The group of reelbox in the sidebar. Each href is relative to the mount place. */
function navGroupIn(language: Language): SubsystemNavGroup {
  const t = translator(language);
  return {
    id: "reelbox",
    title: "Reelbox",
    items: [
      { id: "reelbox-download", label: t("downloadTitle"), href: "" },
      {
        id: "reelbox-downloads",
        label: t("downloadsTitle"),
        href: "downloads",
      },
      { id: "reelbox-jobs", label: t("jobsTitle"), href: "jobs" },
      {
        id: "reelbox-transcripts",
        label: t("transcriptsTitle"),
        href: "transcripts",
      },
    ],
  };
}

export const navGroups = { de: navGroupIn("de"), en: navGroupIn("en") };

/** The group for a shell without languages. */
export const navGroup = navGroups.de;

/** The whole package, for a shell that takes the exports as one value. */
export const reelboxUi: SubsystemUiPackage = { navGroup, navGroups, routes };
