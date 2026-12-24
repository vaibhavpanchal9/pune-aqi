import approved from "../../text/approved.json";
import drafts from "../../text/drafts.json";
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
        {drafts.typefaces} <a href="./licences/OFL-Hind.txt">{drafts.licenceHind}</a>{" "}
        <a href="./licences/OFL-Newsreader.txt">{drafts.licenceNewsreader}</a>
      </p>
    </footer>
  );
}
