// The pages have German and English (ADR-0026 decision 10 of rbe/finanzdesk).
// The reader switches the language, and the browser keeps the choice.

export type Language = "de" | "en";

export const LANGUAGES: readonly Language[] = ["de", "en"];

const STORAGE_KEY = "reelbox.language";

const TEXTS = {
  en: {
    language: "Language",
    german: "Deutsch",
    english: "English",
    reload: "Load again",
    noAnswer:
      "The reelbox API did not answer. Start the reelbox container of the pod.",
    errorStatus: "The reelbox API answered with status {status}.",
    downloadTitle: "Download",
    downloadIntro:
      "reelbox downloads a video from an address with yt-dlp into its downloads folder. A download goes to a host outside this machine, so the host must be in the list of allowed hosts.",
    address: "Address of the video",
    addressHint: "https://…",
    downloadFrom: "Download from {host}",
    downloadNoHost: "Download",
    notAnAddress: "Enter an address that starts with http:// or https://.",
    hostNotAllowed:
      "{host} is not in the list of allowed hosts. Add it below first.",
    downloadQueued: "The download is in the jobs list.",
    openJobs: "Open the jobs",
    syncTitle: "Sync saved posts",
    syncIntro:
      "reelbox downloads the new posts of one of your saved lists. It skips each post that is already downloaded. It needs your login in the data folder of reelbox.",
    syncSource: "Source",
    source_instagram: "Instagram",
    source_youtube: "YouTube",
    instagramUsername: "Your Instagram username",
    collection: "Collection (optional)",
    include: "Posts",
    include_all: "Videos and photos",
    include_videos: "Only videos",
    include_reels: "Only reels",
    playlist: "Playlist",
    "playlist_watch-later": "Watch Later",
    playlist_liked: "Liked videos",
    playlist_address: "Another playlist",
    playlistAddress: "Address of the playlist",
    syncLimit: "Most new files",
    syncFrom: "Sync from {host}",
    syncQueued: "The sync is in the jobs list.",
    syncCounts: "New files: {new}. Skipped: {skipped}. Failed: {failed}.",
    syncLimitReached:
      "The sync stopped at its limit. Start it again to get more.",
    loginMissing:
      "reelbox has no usable login for {host}. Export the cookies of {host} from your browser and save them as {file} in the data folder of reelbox, with mode 600.",
    hostsTitle: "Allowed hosts",
    hostsIntro:
      "reelbox downloads only from these hosts, and only when you press the button. A subdomain of a host is allowed too.",
    noHosts:
      "The list is empty. reelbox downloads nothing until you add a host.",
    newHost: "New host, such as youtube.com",
    addHost: "Add host",
    removeHost: "Remove {host}",
    hostsSaved: "The list is saved.",
    loadingHosts: "Loading the allowed hosts.",
    jobsTitle: "Jobs",
    jobsIntro:
      "One job runs at a time, in the order of the requests. reelbox forgets the list when its container restarts. The files stay.",
    loadingJobs: "Loading the jobs.",
    noJobs:
      "No job since the start of reelbox. Start a download or a transcript.",
    kind_download: "Download",
    kind_sync: "Sync",
    kind_transcribe: "Transcript",
    kind_model: "Model",
    state_queued: "queued",
    state_running: "running",
    state_done: "done",
    state_failed: "failed",
    progress: "{percent} %",
    showLog: "Output",
    transcriptsTitle: "Transcripts",
    transcriptsIntro:
      "A transcript is a text file next to the video. reelbox writes it with Whisper on this machine and sends nothing out.",
    loadingMedia: "Loading the files.",
    noMedia:
      "The downloads folder has no video or audio file. Download a video first.",
    hasTranscript: "transcript",
    noTranscript: "no transcript",
    openTranscript: "Open the transcript of {title}",
    transcribe: "Transcribe",
    transcribeAgain: "Transcribe again",
    transcribeQueued: "The transcript of {title} is in the jobs list.",
    model: "Whisper model",
    modelMissing:
      "The model {model} is not on this machine. Download it first.",
    modelsTitle: "Whisper models",
    modelsIntro:
      "A model is downloaded only when you press its button. The button names the host.",
    modelPresent: "on this machine",
    modelAbsent: "not downloaded",
    downloadModel: "Download {model} from {host}",
    modelQueued: "The download of {model} is in the jobs list.",
    searchLabel: "Search titles and transcripts",
    searchButton: "Search",
    searching: "Searching.",
    noHits: "No title and no transcript holds these words.",
    hitCount: "{count} files",
    locale: "en-GB",
    back: "Back to the list",
    loadingTranscript: "Loading the transcript.",
    noTranscriptFile: "This file has no transcript yet.",
    emptyTranscript: "The transcript is empty: Whisper found no speech.",
    downloadsTitle: "Downloaded",
    downloadsIntro:
      "The files in the downloads folder of reelbox, newest first. Open a file to play it or to read its transcript.",
    noDownloads:
      "The downloads folder has no video, audio, or image file. Download a video first.",
    loadingDownloads: "Loading the files.",
    typeFilter: "Type",
    everyType: "All",
    kindFilter_video: "Videos",
    kindFilter_audio: "Audio",
    kindFilter_image: "Images",
    nameFilter: "Search by title, creator, or file name",
    partSize: "Files at once",
    noMatch: "No file matches the search and the type.",
    creatorUnknown: "Creator not known",
    namesUnread:
      "reelbox still reads some titles and creators. The search finds more files as it goes on.",
    listUpdating: "reelbox checks the downloads folder for changes.",
    shownFiles: "{shown} of {total} files",
    showMoreFiles: "Show more files",
    openDownload: "Open {title}",
    kindLabel_video: "video",
    kindLabel_audio: "audio",
    kindLabel_image: "image",
    downloadedOn: "{date}, {size} MB",
    transcriptTitle: "Transcript",
    openTranscriptsPage: "Make a transcript on the Transcripts page.",
    fileGone: "This file is not in the downloads folder.",
    selectDownload: "Select {title}",
    selectedCount: "Selected files: {count}",
    sendTo: "Send to {title}",
    sending: "Sending the selected files.",
    sentCount: "Sent files: {count}",
    sendProblem: "{path} was not sent: {detail}",
    sendFailed: "OrgMe did not send the files: {detail}",
  },
  de: {
    language: "Sprache",
    german: "Deutsch",
    english: "English",
    reload: "Neu laden",
    noAnswer:
      "Die reelbox-API antwortet nicht. Starten Sie den reelbox-Container des Pods.",
    errorStatus: "Die reelbox-API antwortet mit Status {status}.",
    downloadTitle: "Download",
    downloadIntro:
      "reelbox lädt ein Video von einer Adresse mit yt-dlp in seinen Download-Ordner. Ein Download geht an einen Host außerhalb dieses Rechners. Deshalb muss der Host in der Liste der erlaubten Hosts stehen.",
    address: "Adresse des Videos",
    addressHint: "https://…",
    downloadFrom: "Von {host} laden",
    downloadNoHost: "Laden",
    notAnAddress:
      "Geben Sie eine Adresse ein, die mit http:// oder https:// beginnt.",
    hostNotAllowed:
      "{host} steht nicht in der Liste der erlaubten Hosts. Fügen Sie den Host zuerst unten hinzu.",
    downloadQueued: "Der Download steht in der Liste der Aufträge.",
    openJobs: "Aufträge öffnen",
    syncTitle: "Gespeicherte Beiträge abgleichen",
    syncIntro:
      "reelbox lädt die neuen Beiträge aus einer Ihrer gespeicherten Listen. Schon geladene Beiträge überspringt es. Dafür braucht es Ihre Anmeldung im Datenordner von reelbox.",
    syncSource: "Quelle",
    source_instagram: "Instagram",
    source_youtube: "YouTube",
    instagramUsername: "Ihr Instagram-Benutzername",
    collection: "Sammlung (optional)",
    include: "Beiträge",
    include_all: "Videos und Fotos",
    include_videos: "Nur Videos",
    include_reels: "Nur Reels",
    playlist: "Playlist",
    "playlist_watch-later": "Später ansehen",
    playlist_liked: "Videos, die ich mag",
    playlist_address: "Andere Playlist",
    playlistAddress: "Adresse der Playlist",
    syncLimit: "Höchstzahl neuer Dateien",
    syncFrom: "Mit {host} abgleichen",
    syncQueued: "Der Abgleich steht in der Liste der Aufträge.",
    syncCounts:
      "Neue Dateien: {new}. Übersprungen: {skipped}. Fehlgeschlagen: {failed}.",
    syncLimitReached:
      "Der Abgleich hat die Höchstzahl erreicht. Starten Sie ihn erneut, um mehr zu laden.",
    loginMissing:
      "reelbox hat keine gültige Anmeldung für {host}. Exportieren Sie die Cookies von {host} aus Ihrem Browser und speichern Sie sie als {file} im Datenordner von reelbox, mit den Rechten 600.",
    hostsTitle: "Erlaubte Hosts",
    hostsIntro:
      "reelbox lädt nur von diesen Hosts und nur, wenn Sie den Knopf drücken. Eine Subdomain eines Hosts ist auch erlaubt.",
    noHosts:
      "Die Liste ist leer. reelbox lädt nichts, bis Sie einen Host hinzufügen.",
    newHost: "Neuer Host, zum Beispiel youtube.com",
    addHost: "Host hinzufügen",
    removeHost: "{host} entfernen",
    hostsSaved: "Die Liste ist gespeichert.",
    loadingHosts: "Die erlaubten Hosts werden geladen.",
    jobsTitle: "Aufträge",
    jobsIntro:
      "Es läuft immer ein Auftrag, in der Reihenfolge der Anfragen. reelbox vergisst die Liste, wenn sein Container neu startet. Die Dateien bleiben.",
    loadingJobs: "Die Aufträge werden geladen.",
    noJobs:
      "Seit dem Start von reelbox gibt es keinen Auftrag. Starten Sie einen Download oder ein Transkript.",
    kind_download: "Download",
    kind_sync: "Abgleich",
    kind_transcribe: "Transkript",
    kind_model: "Modell",
    state_queued: "wartet",
    state_running: "läuft",
    state_done: "fertig",
    state_failed: "fehlgeschlagen",
    progress: "{percent} %",
    showLog: "Ausgabe",
    transcriptsTitle: "Transkripte",
    transcriptsIntro:
      "Ein Transkript ist eine Textdatei neben dem Video. reelbox schreibt es mit Whisper auf diesem Rechner und sendet nichts nach außen.",
    loadingMedia: "Die Dateien werden geladen.",
    noMedia:
      "Der Download-Ordner hat keine Video- oder Audiodatei. Laden Sie zuerst ein Video.",
    hasTranscript: "Transkript",
    noTranscript: "kein Transkript",
    openTranscript: "Transkript von {title} öffnen",
    transcribe: "Transkribieren",
    transcribeAgain: "Neu transkribieren",
    transcribeQueued:
      "Das Transkript von {title} steht in der Liste der Aufträge.",
    model: "Whisper-Modell",
    modelMissing:
      "Das Modell {model} ist nicht auf diesem Rechner. Laden Sie es zuerst.",
    modelsTitle: "Whisper-Modelle",
    modelsIntro:
      "Ein Modell wird nur geladen, wenn Sie seinen Knopf drücken. Der Knopf nennt den Host.",
    modelPresent: "auf diesem Rechner",
    modelAbsent: "nicht geladen",
    downloadModel: "{model} von {host} laden",
    modelQueued: "Der Download von {model} steht in der Liste der Aufträge.",
    searchLabel: "Titel und Transkripte durchsuchen",
    searchButton: "Suchen",
    searching: "Die Suche läuft.",
    noHits: "Kein Titel und kein Transkript enthält diese Wörter.",
    hitCount: "{count} Dateien",
    locale: "de-DE",
    back: "Zurück zur Liste",
    loadingTranscript: "Das Transkript wird geladen.",
    noTranscriptFile: "Diese Datei hat noch kein Transkript.",
    emptyTranscript:
      "Das Transkript ist leer: Whisper hat keine Sprache gefunden.",
    downloadsTitle: "Heruntergeladen",
    downloadsIntro:
      "Die Dateien im Download-Ordner von reelbox, die neuesten zuerst. Öffnen Sie eine Datei, um sie abzuspielen oder ihr Transkript zu lesen.",
    noDownloads:
      "Der Download-Ordner hat keine Video-, Audio- oder Bilddatei. Laden Sie zuerst ein Video.",
    loadingDownloads: "Die Dateien werden geladen.",
    typeFilter: "Typ",
    everyType: "Alle",
    kindFilter_video: "Videos",
    kindFilter_audio: "Audio",
    kindFilter_image: "Bilder",
    nameFilter: "Nach Titel, Ersteller oder Dateiname suchen",
    partSize: "Dateien auf einmal",
    noMatch: "Keine Datei passt zur Suche und zum Typ.",
    creatorUnknown: "Ersteller nicht bekannt",
    namesUnread:
      "reelbox liest noch einige Titel und Ersteller. Die Suche findet dabei weitere Dateien.",
    listUpdating: "reelbox prüft den Download-Ordner auf Änderungen.",
    shownFiles: "{shown} von {total} Dateien",
    showMoreFiles: "Weitere Dateien zeigen",
    openDownload: "{title} öffnen",
    kindLabel_video: "Video",
    kindLabel_audio: "Audio",
    kindLabel_image: "Bild",
    downloadedOn: "{date}, {size} MB",
    transcriptTitle: "Transkript",
    openTranscriptsPage:
      "Erstellen Sie ein Transkript auf der Seite Transkripte.",
    fileGone: "Diese Datei ist nicht im Download-Ordner.",
    selectDownload: "{title} auswählen",
    selectedCount: "Ausgewählte Dateien: {count}",
    sendTo: "An {title} senden",
    sending: "Die ausgewählten Dateien werden gesendet.",
    sentCount: "Gesendete Dateien: {count}",
    sendProblem: "{path} wurde nicht gesendet: {detail}",
    sendFailed: "OrgMe hat die Dateien nicht gesendet: {detail}",
  },
} as const;

export type TextKey = keyof (typeof TEXTS)["en"];
export type Translate = (
  key: TextKey,
  values?: Record<string, string | number>,
) => string;

export function translator(language: Language): Translate {
  const texts = TEXTS[language];
  return (key, values = {}) =>
    texts[key].replace(/\{(\w+)\}/g, (match, name: string) =>
      name in values ? String(values[name]) : match,
    );
}

export function isLanguage(value: unknown): value is Language {
  return value === "de" || value === "en";
}

export function initialLanguage(): Language {
  const stored = window.localStorage.getItem(STORAGE_KEY);
  if (isLanguage(stored)) return stored;
  return window.navigator.language.toLowerCase().startsWith("de") ? "de" : "en";
}

export function rememberLanguage(language: Language): void {
  window.localStorage.setItem(STORAGE_KEY, language);
}

/** Every key of one language is in the other. A test checks it. */
export function missingKeys(): string[] {
  const en = Object.keys(TEXTS.en);
  const de = new Set(Object.keys(TEXTS.de));
  return en.filter((key) => !de.has(key));
}
