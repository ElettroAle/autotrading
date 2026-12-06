import { expect } from '@playwright/test';

import { fakePlatform } from '@/testing/mocks/platform';

import { Then, When } from '../../../support/fixtures';

// R6.6.2 on the preferences of the notifications: the message of an agent is an event of the account (ADR
// messaggio-di-un-agente-come-tipo-di-evento-del-conto); pytest-bdd runs the scenarios of the MCP server.

const GENERAL = 'Canali per tipo di evento';
// A flow of the user, whose exceptions the scenario looks into.
const FLOW = 'alfa';
const AGENT_MESSAGE = 'messaggio di un agente';

// The scenario has no background: the user it names is a user with the Utente role and a flow.
When('{string} apre i canali delle notifiche', async ({ dashboard, memory }, account: string) => {
  fakePlatform.giveFlowTo(account, FLOW);
  memory.account = account;
  await dashboard.open('/notifications?tab=preferences');
  await dashboard.signInAs(account);
});

Then('vede il tipo di evento {string} con i suoi canali', async ({ dashboard }, event: string) => {
  const row = dashboard.page
    .getByRole('table', { name: GENERAL })
    .getByRole('row')
    .filter({ hasText: event });
  const channels = row.getByRole('group', { name: `Canali di ${event}` });

  await expect(channels).toBeVisible();
  await expect(channels.getByRole('button', { pressed: true })).toHaveText(['Telegram']);
});

Then("non può dargli un'eccezione per flusso", async ({ dashboard }) => {
  await dashboard.page.getByRole('combobox', { name: 'Flusso', exact: true }).selectOption(FLOW);
  const exceptions = dashboard.page.getByRole('table', { name: `Eccezioni di ${FLOW}` });

  await expect(exceptions).toBeVisible();
  await expect(exceptions.getByRole('row').filter({ hasText: AGENT_MESSAGE })).toHaveCount(0);
});
