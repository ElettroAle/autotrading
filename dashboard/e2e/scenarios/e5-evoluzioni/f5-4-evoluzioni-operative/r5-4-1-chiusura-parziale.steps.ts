import { expect } from '@playwright/test';

import { configurationOf, fakePlatform } from '@/testing/mocks/platform';

import { Then, When } from '../../../support/fixtures';

// The option that lets the agent close a part of a position, in the form of the flow beside «porta al minimo» (R5.4.1,
// ADR chiusura-parziale-in-percentuale).

const SAVE = 'Salva le modifiche';

When(
  /^"([^"]+)" attiva "([^"]+)" nel modulo del flusso "([^"]+)" e salva$/,
  async ({ dashboard }, account: string, option: string, flow: string) => {
    // The scenario names no flow beforehand: the user edits one of hers.
    fakePlatform.ensureUser(account);
    fakePlatform.addFlow(account, flow);
    await dashboard.openFlowEditor(flow);
    await dashboard.signInAs(account);
    await dashboard.page.getByRole('checkbox', { name: option }).check();
    await dashboard.button(SAVE).click();
    await expect(dashboard.message('Modifiche salvate: versione 2')).toBeVisible();
  },
);

Then(/^"([^"]+)" ha la chiusura parziale attiva$/, async ({}, flow: string) => {
  expect(configurationOf(fakePlatform.flowNamed(flow)).partial_close).toBe(true);
});
