// The sentences that are about one station alone. Today's page marks them with the station's number; here
// they are found by it. A station the page does not know yet has none of them.
import fixed from "./fixed.json";

const PASHAN = 12238693;
const NIGDI = 12236457;

/** Under the record: why the live miss differs from the test's. */
export const recordNoteOf = (sensorId: number): string | null =>
  sensorId === PASHAN ? fixed.recordNotePashan : sensorId === NIGDI ? fixed.recordNoteNigdi : null;

/** Where this station's model lost in the test. Pashan's sentence ends in a link to the README. */
export const losesOf = (sensorId: number): { words: string; link: string | null } | null =>
  sensorId === PASHAN
    ? { words: fixed.losesPashan, link: fixed.losesPashanLink }
    : sensorId === NIGDI
      ? { words: fixed.losesNigdi, link: null }
      : null;

/** "This station's forecast" is written for Transport Nagar-Nigdi, whose model has one size alone. */
export const hasOwnPart = (sensorId: number): boolean => sensorId === NIGDI;
