import styles from "./App.module.css";

// Stage 1, the skeleton: the page's frame with its title and its opening sentence, in the real colours
// and typefaces. The parts of the page come in the next stages.
export function App() {
  return (
    <div className={styles.page}>
      <header>
        <h1 className={styles.title}>Pashan, Pune: the air a day ahead</h1>
        <p className={styles.lede}>
          A forecast of PM2.5, the fine dust in the air, a day ahead and hour by hour, for two measuring stations in the
          Pune area: Pashan and Transport Nagar-Nigdi. Each forecast is written down a day early and checked against the
          real reading afterwards.
        </p>
      </header>
    </div>
  );
}
