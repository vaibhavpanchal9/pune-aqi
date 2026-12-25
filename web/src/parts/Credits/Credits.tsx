import approved from "../../text/approved.json";
import fixed from "../../text/fixed.json";
import styles from "./Credits.module.css";

/** The credits: where the readings come from, who built the page, and the typefaces with their licences.
    The licences are files of the page itself, packed in with it. The sentences about India's scale are not
    here: they stand once on the page, under the scale. */
export function Credits() {
  return (
    <footer className={styles.credits}>
      <p>{fixed.credits}</p>
      <p>
        {fixed.builtBy} {approved.builtWith}
      </p>
      <p>
        {approved.typefaces} <a href="./licences/OFL-Hind.txt">{approved.licenceHind}</a>{" "}
        <a href="./licences/OFL-Newsreader.txt">{approved.licenceNewsreader}</a>
      </p>
    </footer>
  );
}
