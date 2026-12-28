import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';

import { RELATIVE_STRENGTH_PRESET } from '@/testing/mocks/classic-strategies';
import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { renderInApp } from '@/testing/test-utils';

import { StrategyOverview } from './strategy-overview';

const SUMMARY =
  'Ogni 24 ore mette in classifica i 6 asset per variazione a 336 ore, va long sui 2 più forti e short sui 2 più deboli, 6% del capitale per posizione con leva 2';

const classic = {
  strategyKind: 'classica' as const,
  classicStrategy: {
    strategy: 'forza_relativa',
    name: 'Forza relativa',
    parameters: { forti: '2', deboli: '2', take_profit: null },
    preset: RELATIVE_STRENGTH_PRESET,
    modified: true,
    summary: SUMMARY,
    warnings: [],
  },
};

const values = (card: HTMLElement) =>
  Object.fromEntries(
    within(card)
      .getAllByRole('term')
      .map((term) => [term.textContent, term.nextElementSibling?.textContent]),
  );

// R7.1.1: the card "Strategia" of the Panoramica of a classic flow.
describe('StrategyOverview', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
  });

  it('sums the strategy up with its parameters, by the labels of the catalog', async () => {
    fakePlatform.addFlow('anna', 'beta', classic);
    await renderInApp(<StrategyOverview flowId="flow-beta" />, { account: 'anna' });

    const card = await screen.findByRole('region', { name: 'Strategia' });
    expect(card).toHaveTextContent(SUMMARY);
    await within(card).findByText('Forti');
    expect(values(card)).toMatchObject({ Forti: '2', Deboli: '2', 'Take profit': '—' });
  });

  it('names the parameters by their keys while the catalog cannot be read', async () => {
    server.use(
      http.get('*/classic-strategies', () =>
        HttpResponse.json({ detail: 'non disponibile' }, { status: 503 }),
      ),
    );
    fakePlatform.addFlow('anna', 'beta', classic);
    await renderInApp(<StrategyOverview flowId="flow-beta" />, { account: 'anna' });

    const card = await screen.findByRole('region', { name: 'Strategia' });
    expect(values(card)).toEqual({ forti: '2', deboli: '2', take_profit: '—' });
  });

  it('shows nothing for a flow that decides with the agent', async () => {
    fakePlatform.addFlow('anna', 'alfa');
    await renderInApp(
      <>
        <p>pagina</p>
        <StrategyOverview flowId="flow-alfa" />
      </>,
      { account: 'anna' },
    );

    await screen.findByText('pagina');
    expect(screen.queryByRole('region', { name: 'Strategia' })).not.toBeInTheDocument();
  });
});
