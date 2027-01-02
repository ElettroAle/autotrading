import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { fakeTrials, type FakeTrialOptions } from '@/testing/mocks/trials';
import { renderApp } from '@/testing/test-utils';

const ALFA = { id: 'flow-alfa', name: 'alfa' };

const open = async (options: FakeTrialOptions = {}) => {
  const trial = fakeTrials.add('anna', ALFA, options);
  const view = await renderApp({ account: 'anna', url: `/trials/${trial.id}` });
  await screen.findByRole('heading', { name: 'alfa' });
  return { ...view, trial };
};

describe('TrialResult', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
  });

  it('shows the label, the return, holding BTC and the figures of a completed trial', async () => {
    await open();

    expect(screen.getByText('PROVA')).toBeVisible();
    const headline = screen.getByRole('region', { name: 'Rendimento della prova' });
    expect(headline).toHaveTextContent('+6,00%');
    expect(headline).toHaveTextContent('da 1000 USDC a 1060 USDC, commissioni e funding compresi');
    expect(headline).toHaveTextContent('Solo tenere BTC: +3,00%');
    expect(screen.getByLabelText('Statistiche')).toHaveTextContent('Operazioni vinte100,00%');
    expect(screen.getByRole('figure', { name: /contro BTC/ })).toBeInTheDocument();
  });

  it('shows the closed positions and the cycles with their reasons on their views', async () => {
    await open();

    await userEvent.click(screen.getByRole('tab', { name: 'Posizioni' }));
    expect(screen.getByRole('table', { name: 'Posizioni chiuse della prova' })).toHaveTextContent(
      'take profit',
    );
    await userEvent.click(screen.getByRole('tab', { name: 'Cicli' }));

    const cycles = await screen.findByRole('list', { name: 'Cicli della prova' });
    expect(cycles).toHaveTextContent('posto 1 in classifica');
    expect(screen.getByRole('button', { name: 'Pagina precedente' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Pagina successiva' })).toBeDisabled();
  });

  it('turns the pages of the cycles', async () => {
    await open({ cyclesTotal: 120 });
    await userEvent.click(screen.getByRole('tab', { name: 'Cicli' }));

    await userEvent.click(await screen.findByRole('button', { name: 'Pagina successiva' }));
    expect(await screen.findByText('Pagina 2')).toBeVisible();
    await userEvent.click(await screen.findByRole('button', { name: 'Pagina precedente' }));

    expect(await screen.findByText('Pagina 1')).toBeVisible();
  });

  it('starts again from the changes of the trial, and leads to the comparison', async () => {
    const { trial } = await open({
      request: {
        since: '2026-10-01T00:00:00Z',
        until: '2026-11-01T00:00:00Z',
        classic_strategy: 'momentum',
        preset: 'prudente',
        parameters: { forti: '4', deboli: null },
        assets: ['BTC'],
      },
    });

    expect(screen.getByRole('link', { name: 'Riprova con modifiche' })).toHaveAttribute(
      'href',
      '/trials/new?strategy=momentum&preset=prudente&p.forti=4&p.deboli=&asset=BTC&flow=flow-alfa',
    );
    expect(screen.getByRole('link', { name: 'Confronta' })).toHaveAttribute(
      'href',
      `/trials?trial=${trial.id}`,
    );
  });

  it('shows the cost of the model and that its result is tainted', async () => {
    const request = {
      since: '2026-10-01T00:00:00Z',
      until: '2026-11-01T00:00:00Z',
      model: 'openai/gpt-4o',
    };
    await open({ request, model: 'openai/gpt-4o', cutoff: '2026-12-01', cyclesTotal: 48 });

    expect(screen.getByLabelText('Statistiche')).toHaveTextContent('Costo IA0,096 USD');
    expect(screen.getByText(/^potenzialmente viziata:/)).toBeVisible();
    await userEvent.click(screen.getByRole('tab', { name: 'Cicli' }));
    const cycles = await screen.findByRole('list', { name: 'Cicli della prova' });
    expect(cycles).toHaveTextContent('costo IA 0,002 USD');
    expect(screen.getByRole('link', { name: 'Riprova con modifiche' })).toHaveAttribute(
      'href',
      expect.stringContaining('model=openai%2Fgpt-4o'),
    );
  });

  it('shows no cost of a model nor warning for a classic strategy', async () => {
    await open();

    expect(screen.getByLabelText('Statistiche')).not.toHaveTextContent('Costo IA');
    expect(screen.queryByText(/cutoff/)).toBeNull();
  });

  it('shows the progress and no figures while it runs', async () => {
    await open({ status: 'in coda' });

    expect(screen.getByRole('progressbar')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Rendimento della prova' })).toBeNull();
    expect(screen.queryByRole('tablist')).toBeNull();
  });

  it('tells why it failed', async () => {
    await open({ status: 'fallita', failure: 'mancano i prezzi' });

    expect(screen.getByRole('alert')).toHaveTextContent('mancano i prezzi');
  });

  it('cancels the trial only after the confirmation, and goes back to the list', async () => {
    const { router, trial } = await open();

    await userEvent.click(screen.getByRole('button', { name: 'Cancella' }));
    const dialog = screen.getByRole('alertdialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Annulla' }));
    expect(fakeTrials.find('anna', trial.id)).toBeDefined();
    await userEvent.click(screen.getByRole('button', { name: 'Cancella' }));
    await userEvent.click(screen.getByRole('button', { name: 'Conferma la cancellazione' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/trials'));
    expect(fakeTrials.find('anna', trial.id)).toBeUndefined();
    expect(await screen.findByText('Nessuna prova.')).toBeVisible();
  });

  it('keeps the confirmation open with the reason of a refused deletion', async () => {
    server.use(
      http.delete('*/trials/:trialId', () =>
        HttpResponse.json({ detail: 'prova in uso' }, { status: 409 }),
      ),
    );
    const { router, trial } = await open();
    await userEvent.click(screen.getByRole('button', { name: 'Cancella' }));

    await userEvent.click(screen.getByRole('button', { name: 'Conferma la cancellazione' }));

    const dialog = screen.getByRole('alertdialog');
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('prova in uso');
    expect(router.state.location.pathname).toBe(`/trials/${trial.id}`);
  });

  it('says when the trial is not there', async () => {
    await renderApp({ account: 'anna', url: '/trials/ghost' });

    expect(await screen.findByRole('alert')).toHaveTextContent('prova non trovata');
  });
});
