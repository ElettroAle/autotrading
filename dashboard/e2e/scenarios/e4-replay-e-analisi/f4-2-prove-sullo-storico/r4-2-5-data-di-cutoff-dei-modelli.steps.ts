import { expect } from '@playwright/test';

import { fakeTrials } from '@/testing/mocks/trials';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When } from '../../../support/fixtures';
import { dayOf } from '../../../support/italian-day';

const MODEL = 'openrouter/deepseek-chat';
const MARK = 'potenzialmente viziata';

const estimate = (dashboard: DashboardPages) =>
  dashboard.page.getByRole('group', { name: 'Stima' });

const cutoffDay = (dashboard: DashboardPages) => dashboard.page.locator('input#trial-cutoff');

Given(
  'che il catalogo della pagina dichiara per il modello il cutoff {int} {word} {int}',
  async ({}, day: number, month: string, year: number) => {
    fakeTrials.declareInCatalog(MODEL, dayOf(day, month, year));
  },
);

When(
  '{string} indica nella pagina il cutoff {int} {word} {int}',
  async ({ dashboard }, _: string, day: number, month: string, year: number) => {
    await cutoffDay(dashboard).fill(dayOf(day, month, year));
    await dashboard.page.getByRole('button', { name: 'Salva la data' }).click();
  },
);

When(
  '{string} ha una prova di {string} da giugno {int} conclusa',
  async ({}, account: string, flow: string, year: number) => {
    fakeTrials.add(
      account,
      { id: `flow-${flow}`, name: flow },
      {
        model: MODEL,
        cutoff: fakeTrials.cutoffOf(account, MODEL).cutoff,
        since: new Date(`${year}-06-01T00:00:00Z`),
      },
    );
  },
);

Then('la pagina avvisa {string}', async ({ dashboard }, warning: string) => {
  await expect(estimate(dashboard)).toContainText(warning);
});

Then('non chiede la data di cutoff', async ({ dashboard }) => {
  await expect(cutoffDay(dashboard)).toHaveCount(0);
});

Then(
  'le prove, il risultato e la classifica la marcano {string}',
  async ({ dashboard, memory }, mark: string) => {
    expect(mark).toBe(MARK);
    const [trial] = fakeTrials.of(memory.account);
    await dashboard.open('/trials');
    await expect(dashboard.page.getByRole('list', { name: 'Prove' })).toContainText(mark);
    await dashboard.open(`/trials/${trial?.id ?? ''}`);
    await expect(dashboard.page.getByText(`${mark}:`)).toBeVisible();
    await dashboard.open('/ranking?trials=1');
    await expect(
      dashboard.page.getByRole('table', { name: 'Classifica dei flussi' }),
    ).toContainText(mark);
  },
);

Then('la pagina non mostra avvisi di cutoff', async ({ dashboard }) => {
  await expect(estimate(dashboard)).toContainText('chiamate al modello');
  await expect(estimate(dashboard)).not.toContainText('cutoff');
});

Then('la pagina non mostra costi di modello né avvisi di cutoff', async ({ dashboard }) => {
  await expect(estimate(dashboard)).toContainText('nessun costo IA');
  await expect(estimate(dashboard)).not.toContainText('cutoff');
  await expect(cutoffDay(dashboard)).toHaveCount(0);
});
