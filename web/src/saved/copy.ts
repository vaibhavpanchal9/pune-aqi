// The saved copy: three real answers of the service for Pashan, kept for the moments when it cannot be
// reached (no internet in the room, for example). The page shows them only when someone asks for them, and
// says clearly that they are not live. They are loaded only then: a first visit does not carry them.
import type { Answers, Forecast, Stats, Status } from "../api/types";

export async function savedCopy(): Promise<Answers> {
  const [status, stats, forecast] = await Promise.all([
    import("../../fixtures/2026-12-24/pashan-status.json"),
    import("../../fixtures/2026-12-24/pashan-stats.json"),
    import("../../fixtures/2026-12-24/pashan-forecast.json"),
  ]);
  const taken: Forecast = forecast.default;
  return {
    status: status.default satisfies Status,
    stats: stats.default satisfies Stats,
    forecast: taken,
    tookMs: null,
    serverMs: null,
    saved: taken.generated_at, // the page says when the copy was taken
  };
}
