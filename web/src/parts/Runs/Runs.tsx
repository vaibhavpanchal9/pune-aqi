import { ASK, forStation, SERVICE } from "../../api/client";
import type { Answers } from "../../api/types";
import approved from "../../text/approved.json";
import drafts from "../../text/drafts.json";
import fixed from "../../text/fixed.json";
import links from "../../text/links.json";
import { askedSentence, factsOf } from "../../text/sentences";
import shared from "../parts.module.css";
import styles from "./Runs.module.css";

interface Props {
  answers: Answers;
  sensorId: number;
  isDefault: boolean;
  /** asked again, and no answer came: the page keeps what it shows and says so */
  stale: boolean;
  onAgain: () => void;
}

/** How it runs: the five steps, a few facts from the answers, the links, when the answers are from, and the
    button that asks again. Every link leads to the service or to the repository on GitHub: none to a file
    beside the page. */
export function Runs({ answers, sensorId, isDefault, stale, onAgain }: Props) {
  const at = (path: string) => SERVICE + forStation(path, sensorId, isDefault);
  return (
    <section className={shared.part} aria-labelledby="runs-title">
      <h2 className={shared.heading} id="runs-title">
        {fixed.howTitle}
      </h2>
      <ol className={styles.steps}>
        <li>{fixed.step1}</li>
        <li>{fixed.step2}</li>
        <li>{fixed.step3}</li>
        <li>{approved.step4}</li>
        <li>{fixed.step5}</li>
      </ol>
      <p className={shared.note}>{factsOf(answers, sensorId).join(" ")}</p>
      <p className={shared.links}>
        <a href={links.code}>{fixed.linkCode}</a>
        <a href={`${SERVICE}/docs`}>{fixed.linkDocs}</a>
        <a href={at(ASK.forecast)}>{fixed.linkForecast}</a>
        <a href={at(ASK.stats)}>{fixed.linkStats}</a>
        <a href={at(ASK.status)}>{fixed.linkStatus}</a>
      </p>
      <p className={shared.links}>
        <a href={links.decisions}>{drafts.linkDecisions}</a>
        <a href={links.api}>{drafts.linkApi}</a>
        <a href={links.runbook}>{drafts.linkRunbook}</a>
      </p>
      <p className={styles.asked}>
        <span role="status">{stale ? fixed.noAnswerThisTime : askedSentence(answers)}</span>
        <button type="button" className={`${shared.button} ${shared.quiet}`} onClick={onAgain}>
          {answers.saved ? fixed.tryLive : fixed.askAgain}
        </button>
      </p>
    </section>
  );
}
