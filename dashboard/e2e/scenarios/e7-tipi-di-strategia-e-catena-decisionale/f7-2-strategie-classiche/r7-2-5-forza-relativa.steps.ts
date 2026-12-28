import { expect } from '@playwright/test';

import {
  RELATIVE_STRENGTH_KEY,
  strategySummaryOf,
  strategyValuesOf,
} from '@/testing/mocks/classic-strategies';
import { aStrategyCycle, type FakeRankedAsset } from '@/testing/mocks/cycles';
import { fakePlatform } from '@/testing/mocks/platform';

import { Given, Then, type ScenarioMemory } from '../../../support/fixtures';

const PERIOD_HOURS = 336;
const LAST_CYCLE = new Date('2026-11-16T09:00:00Z');
const COLUMNS = ['Asset', 'Posto', 'Variazione 336h', 'Categoria', 'Posizione', 'Azione'];
// The ranking of the background: from the highest change, two strong and two weak.
const EXPECTED_ROWS = [
  ['A', '1', 'forte'],
  ['B', '2', 'forte'],
  ['C', '3', 'neutro'],
  ['D', '4', 'neutro'],
  ['E', '5', 'debole'],
  ['F', '6', 'debole'],
] as const;

const endingWith = (text: string): RegExp =>
  new RegExp(`${text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`);

type Ranking = { readonly strong: number; readonly weak: number };

const signedPercent = (value: number): string =>
  `${value > 0 ? '+' : ''}${value.toFixed(1).replace('.', ',')}%`;

const categoryOf = (place: number, assets: number, { strong, weak }: Ranking): string => {
  if (place <= strong) {
    return 'forte';
  }
  return place > assets - weak ? 'debole' : 'neutro';
};

const ACTIONS: Readonly<Record<string, string>> = {
  forte: 'apri',
  debole: 'apri',
  neutro: 'mantieni',
};

const MOTIVES: Readonly<Record<string, string>> = {
  forte: 'senza posizione, apre long',
  debole: 'senza posizione, apre short',
  neutro: 'senza posizione, mantiene',
};

/**
 * The ranking the worker records for a cycle of assets without positions, as the journal writes it: from the highest
 * change down, the first strong, the last weak (R7.2.5). The worker computes it in its own scenarios; here the page only
 * shows what the journal recorded.
 */
const rankingOf = (memory: ScenarioMemory, ranking: Ranking): FakeRankedAsset[] => {
  const ordered = [...memory.priceChanges].toSorted(
    ([first, one], [second, other]) => other - one || first.localeCompare(second),
  );
  return ordered.map(([asset, change], index) => {
    const place = index + 1;
    const category = categoryOf(place, ordered.length, ranking);
    return {
      asset,
      posto: place,
      valore: String(change),
      categoria: category,
      posizione: null,
      azione: ACTIONS[category] ?? 'mantieni',
      motivo: `posto ${place} su ${ordered.length}, variazione ${PERIOD_HOURS}h ${signedPercent(change)}: ${category}, ${MOTIVES[category] ?? ''}`,
    };
  });
};

Given(
  'che {string} ha il flusso {string} con la strategia {string}, capitale {int}, {int} forti, {int} deboli, quota {int}%, leva {int}, stop loss {int}%, senza take profit',
  (
    { memory },
    account: string,
    name: string,
    strategy: string,
    capital: number,
    strong: number,
    weak: number,
    quota: number,
    leverage: number,
    stopLoss: number,
  ) => {
    memory.account = account;
    memory.flow = name;
    fakePlatform.addUser(account, { hasUserRole: true });
    const values = strategyValuesOf({
      forti: String(strong),
      deboli: String(weak),
      quota: String(quota),
      leva: String(leverage),
      stop_loss: String(stopLoss),
      take_profit: null,
    });
    fakePlatform.addFlow(account, name, {
      allocatedCapital: capital,
      currentCapital: capital,
      strategyKind: 'classica',
      classicStrategy: {
        strategy: RELATIVE_STRENGTH_KEY,
        name: strategy,
        parameters: values,
        preset: null,
        modified: false,
        summary: strategySummaryOf(values, 0, 15),
        warnings: [],
      },
    });
  },
);

Given(
  'che {string} ha gli asset {string}, {string}, {string}, {string}, {string}, {string} senza posizioni',
  (
    { memory },
    name: string,
    first: string,
    second: string,
    third: string,
    fourth: string,
    fifth: string,
    sixth: string,
  ) => {
    const assets = [first, second, third, fourth, fifth, sixth];
    expect(name).toBe(memory.flow);
    fakePlatform.changeFlow(name, { assets });
    fakePlatform.holdPositions(name, []);
  },
);

// «"A" +20%, "B" +10%, "D" 0%»: every asset of the flow with the change of its price over the period.
Given(/^che le variazioni a (\d+) ore sono (.+)$/, ({ memory }, hours: string, changes: string) => {
  expect(Number(hours)).toBe(PERIOD_HOURS);
  for (const [, asset, change] of changes.matchAll(/"([^"]+)" ([+-]?\d+(?:,\d+)?)%/g)) {
    memory.priceChanges.set(asset ?? '', Number((change ?? '').replace(',', '.')));
  }
  expect(memory.priceChanges.size).toBe(fakePlatform.flowNamed(memory.flow).assets.length);
});

Given('che {string} ha eseguito un ciclo', ({ memory }, name: string) => {
  const flow = fakePlatform.flowNamed(name);
  const parameters = flow.classicStrategy?.parameters ?? {};
  fakePlatform.recordCycles(name, [
    aStrategyCycle(LAST_CYCLE, {
      strategia: flow.classicStrategy?.name ?? '',
      valore: `variazione ${PERIOD_HOURS}h`,
      nota: null,
      asset: rankingOf(memory, {
        strong: Number(parameters.forti),
        weak: Number(parameters.deboli),
      }),
    }),
  ]);
});

// «apre la Panoramica di» is the step of R1.1.9, shared.

Then(
  'la tabella mostra i {int} asset con posto, variazione, categoria, posizione attuale e azione',
  async ({ dashboard, memory }, assets: number) => {
    const table = dashboard.page.getByRole('table', { name: 'Classifica di Forza relativa' });
    await expect(table.getByRole('columnheader')).toHaveText(COLUMNS);
    const ranked = [...memory.priceChanges.keys()];
    expect(ranked).toHaveLength(assets);
    for (const [asset, place, category] of EXPECTED_ROWS) {
      const row = table
        .getByRole('row')
        .filter({ has: dashboard.page.getByRole('cell', { name: asset, exact: true }) });
      // Every cell repeats its header for a phone: the value closes the text of the cell.
      await expect(row.getByRole('cell')).toHaveText(
        [asset, place, '%', category, '—', ACTIONS[category] ?? ''].map(endingWith),
      );
    }
    await expect(table.getByRole('cell', { name: '+20,00%' })).toBeVisible();
  },
);
