import { useRef, useState } from "react";
import { ASK, forStation, SERVICE } from "../../api/client";
import type { Answers } from "../../api/types";
import approved from "../../text/approved.json";
import fixed from "../../text/fixed.json";
import links from "../../text/links.json";
import { askedSentence, factsOf } from "../../text/sentences";
import shared from "../parts.module.css";
import styles from "./Runs.module.css";

interface Props {
  answers: Answers;
  sensorId: number;
  isDefault: boolean;
  /** asking again, with these answers still on the page: the line beside the button says so until an answer comes */
  asking?: boolean;
  /** asked again, and no answer came: the page keeps what it shows and says so */
  stale: boolean;
  onAgain: () => void;
}

/** How it runs: the five steps, a few facts from the answers, the links, when the answers are from, and the
    button that asks again. Every link leads to the service or to the repository on GitHub: none to a file
    beside the page. */
export function Runs({ answers, sensorId, isDefault, asking = false, stale, onAgain }: Props) {
  const at = (path: string) => SERVICE + forStation(path, sensorId, isDefault);
  // While the page asks again, the line beside the button says so, and that is a short line where a long
  // one stood. It keeps the room the long one had: the button stays where it was pressed, beside the line
  // on a wide screen and under it on a phone, and nothing under it moves.
  const line = useRef<HTMLSpanElement>(null);
  const [room, setRoom] = useState<React.CSSProperties>();
  function again() {
    const box = line.current?.getBoundingClientRect();
    if (box) setRoom({ minWidth: `min(${box.width}px, 100%)`, minHeight: `${box.height}px` });
    onAgain();
  }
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
        <a href={links.decisions}>{approved.linkDecisions}</a>
        <a href={links.api}>{approved.linkApi}</a>
        <a href={links.runbook}>{approved.linkRunbook}</a>
      </p>
      <p className={styles.asked}>
        {/* One line of status. While the page asks again it says so, in the words of the first asking. Then
            it says when the answers are from, or that none came. A screen reader is told each line once. */}
        <span role="status" ref={line} style={asking ? room : undefined}>
          {asking ? fixed.asking : stale ? fixed.noAnswerThisTime : askedSentence(answers)}
        </span>
        <button type="button" className={`${shared.button} ${shared.quiet}`} onClick={again}>
          {answers.saved ? fixed.tryLive : fixed.askAgain}
        </button>
      </p>
    </section>
  );
}
