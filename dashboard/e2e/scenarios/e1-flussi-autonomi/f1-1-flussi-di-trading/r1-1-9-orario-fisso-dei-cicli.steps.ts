import { expect } from '@playwright/test';

import { aCompletedCycle } from '@/testing/mocks/cycles';
import { fakePlatform } from '@/testing/mocks/platform';

import { Given, When } from '../../../support/fixtures';

// R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca: the overview shows the next cycle the API plans in the
// time of the browser, with its UTC between brackets. The browser of the scenarios is in Rome; a day of December is
// winter time there, one hour ahead of UTC.
const WINTER_DAY = '2026-12-15';
const DAILY = 1440;

Given(
  'che il prossimo ciclo di {string} è alle {word} UTC e {string} è a Roma in inverno',
  async ({ memory }, flow: string, time: string, account: string) => {
    fakePlatform.addUser(account, { hasUserRole: true });
    fakePlatform.addFlow(account, flow);
    fakePlatform.changeFlow(flow, { status: 'attivo', cycleMinutes: DAILY, cycleStartTime: time });
    // The last planned cycle a day before: the next one falls at the same time UTC the day after.
    fakePlatform.recordCycles(flow, [aCompletedCycle(new Date(`${WINTER_DAY}T${time}:00Z`))]);
    memory.flow = flow;
  },
);

When(
  '{string} apre la Panoramica di {string}',
  async ({ dashboard, memory }, account: string, flow: string) => {
    memory.account = account;
    await dashboard.openFlowAs(account, flow);
    await expect(dashboard.flowTab('Panoramica')).toHaveAttribute('aria-current', 'page');
  },
);
