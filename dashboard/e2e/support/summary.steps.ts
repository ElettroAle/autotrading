import { expect } from '@playwright/test';

import { Then } from './fixtures';

// «prossimo ciclo 01:00 (00:00 UTC)»: the next cycle of the overview at that time of the browser, with its UTC (R1.1.9).
const NEXT_CYCLE = /^prossimo ciclo (\d\d:\d\d) \((\d\d:\d\d) UTC\)$/;

// Shared by the overview of the flow, where the scenario names a term of the summary (R6.4.8, ADR
// prossima-esecuzione-nel-riepilogo-del-flusso), and by the start time of the cycles, where it names the next cycle
// with its UTC (R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca).
Then('vede {string}', async ({ dashboard }, text: string) => {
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
