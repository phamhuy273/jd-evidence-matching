const TABS = ["overview", "jd", "skills", "candidates", "results"];

/** The tab and JD the recruiter last had open in this browser tab. */
export function readPlace(key, storage = globalThis.sessionStorage) {
  try {
    const place = JSON.parse(storage.getItem(key));
    return place && TABS.includes(place.tab) ? place : null;
  } catch { return null; }
}

export function startTab(hash, place) {
  if (hash === "#review") return "results";
  if (hash === "#jd") return "jd";
  return place?.tab ?? "overview";
}
