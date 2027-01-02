import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderApp } from '@/testing/test-utils';

const ALFA = { id: 'flow-alfa', name: 'alfa' };

const cards = async () => {
  const list = await screen.findByRole('list', { name: 'Prove' });
  await within(list).findAllByRole('listitem');
  return within(list).getAllByRole('listitem');
};

describe('TrialsList', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
  });

  it('says when there is no trial, and offers a new one', async () => {
    await renderApp({ account: 'anna', url: '/trials' });

    expect(await screen.findByText('Nessuna prova.')).toBeVisible();
    expect(screen.getByRole('link', { name: 'Nuova prova' })).toHaveAttribute(
      'href',
      '/dashboard/trials/new'.replace('/dashboard', ''),
    );
  });

  it('shows a card per trial with its return, its period and its deepest fall', async () => {
    fakeTrials.add('anna', ALFA, {
      request: {
        since: '2026-10-01T00:00:00Z',
        until: '2026-11-01T00:00:00Z',
        parameters: { forti: '4' },
      },
    });
    await renderApp({ account: 'anna', url: '/trials' });

    const [card] = await cards();
    expect(card).toHaveTextContent('+6,00%');
    expect(card).toHaveTextContent('1 ott – 31 ott · calo massimo 0,00%');
    expect(card).toHaveTextContent('con modifiche');
  });

  it('shows the progress of an open trial, which can be closed and cancelled', async () => {
    fakeTrials.add('anna', ALFA, { status: 'in esecuzione', cyclesDone: 30, cyclesTotal: 48 });
    await renderApp({ account: 'anna', url: '/trials' });

    const [card] = await cards();
    expect(within(card as HTMLElement).getByRole('progressbar')).toHaveAttribute('value', '62');
    expect(card).toHaveTextContent('puoi chiudere la pagina');
    await userEvent.click(screen.getByRole('button', { name: 'Annulla la prova' }));

    await waitFor(() => expect(screen.queryByRole('progressbar')).not.toBeInTheDocument());
    expect(card).toHaveTextContent('annullata');
  });

  it('tells why a trial failed', async () => {
    fakeTrials.add('anna', ALFA, { status: 'fallita', failure: 'mancano i prezzi' });
    await renderApp({ account: 'anna', url: '/trials' });

    expect((await cards())[0]).toHaveTextContent('fallita: mancano i prezzi');
  });

  it('offers the comparison once two completed trials are chosen', async () => {
    const first = fakeTrials.add('anna', ALFA);
    const second = fakeTrials.add('anna', ALFA);
    const { router } = await renderApp({ account: 'anna', url: '/trials' });
    await cards();
    const [recent, older] = screen.getAllByRole('checkbox', { name: /Confronta alfa/ });

    await userEvent.click(recent as HTMLElement);
    expect(screen.queryByRole('link', { name: 'Confronta' })).not.toBeInTheDocument();
    await userEvent.click(older as HTMLElement);
    expect(screen.getByText('2 prove selezionate')).toBeVisible();
    await userEvent.click(older as HTMLElement);
    await userEvent.click(older as HTMLElement);
    await userEvent.click(screen.getByRole('link', { name: 'Confronta' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/trials/comparison'));
    expect(router.state.location.search).toBe(`?trial=${second.id}&trial=${first.id}`);
  });
});

describe('TrialsList of a tainted trial', () => {
  it('says its result is tainted by the cutoff of the model', async () => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakeTrials.add(
      'anna',
      { id: 'flow-alfa', name: 'alfa' },
      { model: 'openai/gpt-4o', cutoff: '2026-12-01' },
    );

    await renderApp({ account: 'anna', url: '/trials' });

    expect(await screen.findByText(/^potenzialmente viziata:/)).toBeVisible();
  });
});
