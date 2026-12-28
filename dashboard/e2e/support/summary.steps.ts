import { expect } from '@playwright/test';

import { Then } from './fixtures';

// «prossimo ciclo 01:00 (00:00 UTC)»: the next cycle of the overview at that time of the browser, with its UTC (R1.1.9).
const NEXT_CYCLE = /^prossimo ciclo (\d\d:\d\d) \((\d\d:\d\d) UTC\)$/;
// «34 asset, aggiornato lunedì 15/12 alle 00:00, prossimo 22/12»: the automatic universe of the overview (R7.2.4).
const UNIVERSE = /^\d+ asset, aggiornato /;

// Shared by the overview of the flow, where the scenario names a term of the summary (R6.4.8, ADR
// prossima-esecuzione-nel-riepilogo-del-flusso), and by the start time of the cycles, where it names the next cycle
// with its UTC (R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca), and by the automatic universe, where it
// names the line of its update (R7.2.4, ADR universo-automatico-degli-asset-per-volume).
Then('vede {string}', async ({ dashboard }, text: string) => {
  if (UNIVERSE.test(text)) {
    await expect(
      dashboard.page
        .getByRole('region', { name: 'Universo automatico' })
        .getByText(text, { exact: true }),
    ).toBeVisible();
    return;
  }
  const nextCycle = NEXT_CYCLE.exec(text);
  if (nextCycle === null) {
    await expect(dashboard.result(text)).toBeVisible();
    return;
  }
  const [, local, utc] = nextCycle;
  await expect(dashboard.result('Prossima esecuzione prevista')).toContainText(
    `, ${local}:00 (${utc} UTC)`,
  );
});
