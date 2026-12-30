import { screen } from '@testing-library/react';

import { DEFAULT_ASSET_UNIVERSE } from '@/testing/mocks/asset-universe';
import { fakePlatform } from '@/testing/mocks/platform';
import { renderApp } from '@/testing/test-utils';

const follows = (first: Element, second: Element): boolean =>
  (first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;

/** The region of the page that comes after an element, in the order the page reads. */
const regionAfter = (element: Element): Element | undefined =>
  screen.getAllByRole('region').find((region) => follows(element, region));

// ADR grafico-prima-degli-asset-nella-panoramica (R6.5.7).
describe('FlowOverviewRoute', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
  });

  it('shows the equity curve right after the summary, before the sections of the assets', async () => {
    fakePlatform.addFlow('anna', 'alfa', {
      status: 'attivo',
      assets: ['BTC'],
      assetUniverse: DEFAULT_ASSET_UNIVERSE,
      universeUpdate: {
        updated_at: '2026-12-21T00:00:00Z',
        next_update: '2026-12-28T00:00:00Z',
        assets: ['BTC'],
        entered: [],
        exited: [],
      },
    });
    await renderApp({ account: 'anna', url: '/flows/flow-alfa' });

    const summary = await screen.findByRole('region', { name: 'Riepilogo dei risultati' });
    const curve = screen.getByRole('region', { name: 'Equity curve' });
    const coins = await screen.findByRole('region', { name: 'Universo automatico' });
    const decision = await screen.findByRole('region', { name: 'Ultima decisione' });

    const regions = screen.getAllByRole('region');
    expect(regions.indexOf(curve)).toBe(regions.indexOf(summary) + 1);
    expect(follows(curve, coins)).toBe(true);
    expect(follows(coins, decision)).toBe(true);
  });

  it('shows the equity curve right after what a draft lacks to start', async () => {
    fakePlatform.addFlow('anna', 'bozza', { status: 'bozza', allocatedCapital: null });
    await renderApp({ account: 'anna', url: '/flows/flow-bozza' });

    const curve = await screen.findByRole('region', { name: 'Equity curve' });
    const decision = await screen.findByRole('region', { name: 'Ultima decisione' });

    const readiness = screen.getByRole('note', { name: 'Da configurare' });
    expect(regionAfter(readiness)).toBe(curve);
    expect(follows(curve, decision)).toBe(true);
  });
});
