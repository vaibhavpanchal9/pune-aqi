import { useEffect, useState } from "react";
import styles from "./App.module.css";
import { askStation, askStations } from "./api/client";
import type { Answers, Station, Stations } from "./api/types";
import { Answer } from "./parts/Answer/Answer";
import { Header } from "./parts/Header/Header";
import fixed from "./text/fixed.json";
import { titleOf } from "./text/sentences";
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

function writeAddress(sensorId: number, isDefault: boolean) {
  const address = new URL(window.location.href);
  if (isDefault) address.searchParams.delete("sensor_id");
  else address.searchParams.set("sensor_id", String(sensorId));
  window.history.replaceState(null, "", address);
}

export function App() {
  const [stations, setStations] = useState<Station[]>(KNOWN);
  const [wanted, setWanted] = useState<number | null>(stationInAddress);
  const [answers, setAnswers] = useState<Answers | null>(null);
  const [failed, setFailed] = useState(false);

  const first = stations[0] as Station;
  const station = stations.find((s) => s.sensor_id === wanted) ?? first;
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

  // The three answers for the chosen station. Nothing of the station before stays on the page.
  useEffect(() => {
    const stop = new AbortController();
    setAnswers(null);
    setFailed(false);
    askStation(station.sensor_id, isDefault, stop.signal)
      .then(setAnswers)
      .catch(() => {
        if (!stop.signal.aborted) setFailed(true);
      });
    return () => stop.abort();
  }, [station.sensor_id, isDefault]);

  useEffect(() => {
    document.title = titleOf(station.name);
  }, [station.name]);

  function choose(sensorId: number) {
    setWanted(sensorId);
    writeAddress(sensorId, sensorId === first.sensor_id);
  }

  const hours = answers?.forecast.forecasts.length ?? 0;
  return (
    <div className={styles.page}>
      <Header stations={stations} station={station} status={answers?.status ?? null} onChoose={choose} />
      <main>
        {failed ? (
          <p className={styles.failed}>{fixed.noAnswer}</p>
        ) : (
          <Answer answers={answers} sensorId={station.sensor_id} oneTier={oneTier} picked={hours - 1} />
        )}
      </main>
    </div>
  );
}
