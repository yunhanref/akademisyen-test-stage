/** Belgeden Literatür sayfasına taşınan cümle. Adrese ve tarayıcı kaydına yazılmaz. */
let topic = "";

export function openLiterature(sentence: string, documentId: number) {
  topic = sentence.slice(0, 500);
  // Geri düğmesi belgenin İddialar sekmesine dönsün.
  window.history.replaceState(null, "", `#/belge/${documentId}/iddialar`);
  window.location.hash = "#/literatur";
}

export const carriedTopic = () => topic;

export function clearCarriedTopic() {
  topic = "";
}
