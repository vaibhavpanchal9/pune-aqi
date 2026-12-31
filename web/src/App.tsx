import { useEffect, useRef, useState } from "react";
import styles from "./App.module.css";
import { askStation, askStations, PATIENCE, Refused } from "./api/client";
import type { Answers, Station, Stations } from "./api/types";
import { Answer, type Waiting } from "./parts/Answer/Answer";
import { Credits } from "./parts/Credits/Credits";
import { Header } from "./parts/Header/Header";
import { Hours } from "./parts/Hours/Hours";
import { Loses } from "./parts/Loses/Loses";
import shared from "./parts/parts.module.css";
import { Record } from "./parts/Record/Record";
import { Runs } from "./parts/Runs/Runs";
import { savedCopy } from "./saved/copy";
import fixed from "./text/fixed.json";
import { savedSentence, titleOf } from "./text/sentences";
import known from "./text/stations.json";

// The stations the page knows before it asks, the default one first: their short names, and how many sizes
// each model has (written from models/live.json). The service's /stations says which of them it serves.
const KNOWN: Station[] = known;

/** The served stations in the service's order, each with the page's short name where it has one. */
function listed(served: Stations): Station[] {
  const ids = [served.default, ...served.stations.map((s) => s.sensor_id).filter((id) => id !== served.default)];
  return ids.map((id) => {
    const mine = KNOWN.find((station) => station.sensor_id === id);
    const theirs = served.stations.find((s) => s.sensor_id === id);
    return mine ?? { sensor_id: id, name: theirs?.station ?? String(id), tiers: 0 };
  });
}

/** The station named in the address (?sensor_id=...), or null. So a link can open Nigdi. */
function stationInAddress(): number | null {
  const named = Number(new URLSearchParams(window.location.search).get("sensor_id"));
  return Number.isInteger(named) && named > 0 ? named : null;
}

/** Adding ?saved to the address opens the saved copy straight away. */
const savedInAddress = (): boolean => new URLSearchParams(window.location.search).has("saved");

function writeAddress(sensorId: number, isDefault: boolean) {
  const address = new URL(window.location.href);
  if (isDefault) address.searchParams.delete("sensor_id");
  else address.searchParams.set("sensor_id", String(sensorId));
  window.history.replaceState(null, "", address);
}

/** The address says ?saved only while the saved copy is what the page shows. When the page asks the live
    service again, the word leaves the address: a reload, or a link that is passed on, opens the live page. */
function forgetSaved() {
  const address = new URL(window.location.href);
  if (!address.searchParams.has("saved")) return;
  address.searchParams.delete("saved");
  window.history.replaceState(null, "", address);
}

export function App() {
  const [stations, setStations] = useState<Station[]>(KNOWN);
  const [wanted, setWanted] = useState<number | null>(stationInAddress);
  const [answers, setAnswers] = useState<Answers | null>(null);
  const [waiting, setWaiting] = useState<Waiting>({ kind: "asking" });
  const [saved, setSaved] = useState(savedInAddress); // show the saved copy, not the live service
  const [round, setRound] = useState(0); // "Ask again" and "Try again" ask once more
  const [asking, setAsking] = useState(false); // asking again, with the last answers still on the page
  const [stale, setStale] = useState(false); // asked again, and no answer came
  const [pickedTime, setPickedTime] = useState<string | null>(null); // the picked hour, kept when asking again
  const onThePage = useRef<Answers | null>(null);
  onThePage.current = answers;
  const sheet = useRef<HTMLElement>(null); // the answer's sheet

  const first = stations[0] as Station;
  const station = saved ? first : (stations.find((s) => s.sensor_id === wanted) ?? first); // the saved copy is Pashan's
  const isDefault = station.sensor_id === first.sensor_id;
  const oneTier = station.tiers === 1 || (station.tiers === 0 && answers?.stats?.tiers.length === 1);

  // Which stations are served: asked once. If no answer comes, the page keeps the list it knows.
  useEffect(() => {
    const stop = new AbortController();
    askStations(stop.signal)
      .then((served) => setStations(listed(served)))
      .catch(() => {});
    return () => stop.abort();
  }, []);

  // The answers for the chosen station: the saved copy if that is asked for, the live service otherwise.
  // biome-ignore lint/correctness/useExhaustiveDependencies: `round` is here on purpose, it means "ask once more"
  useEffect(() => {
    let left = false; // the station was changed, or the page was left: whatever comes back is not shown
    if (saved) {
      savedCopy()
        .then((copy) => {
          if (left) return;
          setAnswers(copy);
          setStale(false);
        })
        .catch(() => {
          // its files could not be fetched: the page asks the service once more, and the button is there again
          if (!left) setSaved(false);
        });
      return () => {
        left = true;
      };
    }
    // The first asking shows that it is asking. Asking again keeps the answers on the page until new ones come.
    const firstAsking = onThePage.current === null || Boolean(onThePage.current.saved);
    if (firstAsking) {
      setAnswers(null);
      setWaiting({ kind: "asking" });
    }
    setAsking(!firstAsking);
    const stop = new AbortController();
    const began = Date.now();
    // The free server sleeps when nobody has asked for a while. Say so if the answer is slow.
    const ticker = setInterval(() => {
      const seconds = Math.round((Date.now() - began) / 1000);
      if (firstAsking && seconds >= 3) setWaiting({ kind: "waking", seconds });
    }, 1000);
    const alarm = setTimeout(() => stop.abort(), PATIENCE);
    const done = () => {
      clearInterval(ticker);
      clearTimeout(alarm);
    };
    askStation(station.sensor_id, isDefault, stop.signal)
      .then((arrived) => {
        done();
        if (left) return;
        setAnswers(arrived);
        setStale(false);
        setAsking(false);
      })
      .catch((problem: unknown) => {
        done();
        if (left) return;
        setAsking(false);
        if (firstAsking) setWaiting({ kind: problem instanceof Refused ? "refused" : "failed" });
        else setStale(true); // the page still shows the last answers, and says so
      });
    return () => {
      left = true;
      done();
      stop.abort();
    };
  }, [station.sensor_id, isDefault, saved, round]);

  useEffect(() => {
    document.title = titleOf(station.name);
  }, [station.name]);

  // The saved copy's three files are fetched as soon as its button is on the page, and not at the press:
  // the button must also work when the connection has gone in between. A visit that gets its answers in
  // time never fetches them. If this fetch fails, the press tries again.
  const offersSaved = !answers && !saved && isDefault && (waiting.kind === "waking" || waiting.kind === "failed");
  useEffect(() => {
    if (offersSaved) savedCopy().catch(() => {});
  }, [offersSaved]);

  function choose(sensorId: number) {
    setAnswers(null); // nothing of the station before stays on the page
    setWaiting({ kind: "asking" });
    setPickedTime(null);
    setStale(false);
    setSaved(false);
    setWanted(sensorId);
    writeAddress(sensorId, sensorId === first.sensor_id);
  }

  function askAgain() {
    forgetSaved();
    setSaved(false);
    setRound((n) => n + 1);
  }

  // "Try again", "Show a saved copy" and "Try the live service" leave the page when they are pressed, and
  // the keyboard's place would go with them. It goes to the answer's sheet instead, where the change is.
  // "Ask again" stays on the page, and so does the focus on it.
  const toSheet = () => sheet.current?.focus();
  function liveAgain() {
    askAgain();
    toSheet();
  }
  function showSaved() {
    setSaved(true);
    toSheet();
  }

  const hours = answers?.forecast.forecasts ?? [];
  const kept = hours.findIndex((row) => row.target_time === pickedTime);
  const picked = kept >= 0 ? kept : hours.length - 1; // the hour that was picked, or the one furthest ahead
  const row = hours[picked] ?? null;
  return (
    <div className={styles.page}>
      {answers?.saved && (
        <p className={styles.saved} role="status">
          <span>{savedSentence(answers.saved)}</span>
          <button type="button" className={`${shared.button} ${shared.quiet}`} onClick={liveAgain}>
            {fixed.tryLive}
          </button>
        </p>
      )}
      <Header stations={stations} station={station} status={answers?.status ?? null} onChoose={choose} />
      <main>
        {/* While the page asks again, the parts that the new answers will replace are marked as busy for a
            screen reader. The line that says “Asking the service.” is in the last part, which is not marked:
            a screen reader may hold back what a busy part says until that part is no longer busy. */}
        <div aria-busy={asking}>
          <Answer
            answers={answers}
            waiting={waiting}
            sensorId={station.sensor_id}
            oneTier={oneTier}
            picked={picked}
            isDefault={isDefault}
            sheet={sheet}
            onRetry={liveAgain}
            onShowSaved={showSaved}
          />
          {answers && (
            <>
              <Hours
                forecast={answers.forecast}
                oneTier={oneTier}
                picked={picked}
                chosen={kept >= 0}
                onPick={(place) => setPickedTime(place === null ? null : (hours[place]?.target_time ?? null))}
              />
              <Record
                stats={answers.stats}
                sensorId={station.sensor_id}
                row={row}
                horizonHours={answers.forecast.horizon_hours}
              />
              <Loses sensorId={station.sensor_id} stationName={station.name} stats={answers.stats} row={row} />
            </>
          )}
        </div>
        {answers && (
          <Runs
            answers={answers}
            sensorId={station.sensor_id}
            isDefault={isDefault}
            asking={asking}
            stale={stale}
            onAgain={answers.saved ? liveAgain : askAgain}
          />
        )}
      </main>
      <Credits />
    </div>
  );
}
