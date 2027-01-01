import { expect } from '@playwright/test';

import { Then, When } from './fixtures';
import { onFlowPage } from './flow-page';

// Shared by the requirements that make a draft, from a copy or from a file (R2.4.1, R2.5.2; ADR 0124): what the
// draft lacks, its assignment in its configuration (ADR assegnazione-della-bozza-nel-form-di-configurazione) and its
// start.

const NOT_ASSIGNED = 'da assegnare';

Then('non ha conto, capitale allocato né asset', async ({ dashboard }) => {
  await dashboard.openConfiguration();
  await expect(dashboard.detail('Conto')).toHaveText(NOT_ASSIGNED);
  await expect(dashboard.detail('Capitale allocato')).toHaveText(NOT_ASSIGNED);
  await expect(dashboard.detail('Asset')).toHaveText(NOT_ASSIGNED);
});

When(
  "{string} assegna al flusso {string} il conto {string}, {int} USDC e l'asset {string}",
  async (
    { dashboard, memory },
    account: string,
    flow: string,
    accountName: string,
    capital: number,
    asset: string,
  ) => {
    await onFlowPage(dashboard, memory, account, flow);
    await dashboard.configureDraft({
      account: accountName,
      capital: String(capital),
      assets: asset,
    });
    await onFlowPage(dashboard, memory, account, flow);
    await dashboard.openConfiguration();
    await expect(dashboard.detail('Conto')).toHaveText(accountName);
  },
);

When(
  '{string} avvia il flusso {string}',
  async ({ dashboard, memory }, account: string, flow: string) => {
    await onFlowPage(dashboard, memory, account, flow);
    await dashboard.command('Avvia');
  },
);
