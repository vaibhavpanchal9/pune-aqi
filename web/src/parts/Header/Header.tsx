import type { Station, Status } from "../../api/types";
import fixed from "../../text/fixed.json";
import { pulseOf, titleOf } from "../../text/sentences";
import styles from "./Header.module.css";

interface Props {
  stations: Station[];
  station: Station;
  status: Status | null;
  onChoose: (sensorId: number) => void;
}

/** The top of the page: its title, the stations to choose from, the opening sentence, and the status line. */
export function Header({ stations, station, status, onChoose }: Props) {
  const pulse = pulseOf(status, station.sensor_id);
  return (
    <header className={styles.top}>
      <h1 className={styles.title}>{titleOf(station.name)}</h1>
      {stations.length > 1 && (
        <fieldset className={styles.stations}>
          <legend className={styles.legend}>{fixed.station}</legend>
          {stations.map((choice) => (
            <label key={choice.sensor_id} className={styles.choice}>
              <input
                type="radio"
                name="station"
                value={choice.sensor_id}
                checked={choice.sensor_id === station.sensor_id}
                onChange={() => onChoose(choice.sensor_id)}
              />
              <span>{choice.name}</span>
            </label>
          ))}
        </fieldset>
      )}
      <p className={styles.lede}>{fixed.lede}</p>
      {pulse && (
        <p className={`${styles.pulse} ${styles[pulse.kind]}`} role="status">
          <i aria-hidden="true" />
          <span>{pulse.words}</span>
        </p>
      )}
    </header>
  );
}
