import { screen, within } from '@testing-library/react';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderApp } from '@/testing/test-utils';

const ALFA = { id: 'flow-alfa', name: 'alfa' };

describe('TrialComparison', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
  });

  it('draws the curves over each other with the figures side by side', async () => {
    const october = fakeTrials.add('anna', ALFA);
    const september = fakeTrials.add('anna', ALFA, {
      since: new Date('2026-09-01T00:00:00Z'),
      gain: -2,
    });
    await renderApp({
      account: 'anna',
      url: `/trials/comparison?trial=${october.id}&trial=${september.id}`,
    });

    const figures = await screen.findByRole('table', { name: 'Cifre a confronto' });
    expect(within(figures).getAllByRole('columnheader')).toHaveLength(2);
    expect(within(figures).getByRole('row', { name: /Rendimento/ })).toHaveTextContent(
      '+6,00%-2,00%',
    );
    expect(screen.getByRole('figure', { name: 'Equity curve sovrapposte' })).toBeInTheDocument();
  });

  it('asks to choose the trials when none is chosen', async () => {
    await renderApp({ account: 'anna', url: '/trials/comparison' });

    expect(await screen.findByText(/Scegli le prove da confrontare/)).toBeVisible();
  });

  it('says when a trial is not there', async () => {
    await renderApp({ account: 'anna', url: '/trials/comparison?trial=ghost' });

    expect(await screen.findByRole('alert')).toHaveTextContent('prova non trovata');
  });

  it('has no figures for a trial without results', async () => {
    const queued = fakeTrials.add('anna', ALFA, { status: 'in coda' });
    await renderApp({ account: 'anna', url: `/trials/comparison?trial=${queued.id}` });

    expect(await screen.findByRole('table', { name: 'Cifre a confronto' })).toHaveTextContent(
      'non disponibile',
    );
  });
});
