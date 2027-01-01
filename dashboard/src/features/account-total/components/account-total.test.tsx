import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { fakePlatform } from '@/testing/mocks/platform';
import { anOpenPosition } from '@/testing/mocks/positions';
import { renderApp, untilEveryRequestIsAnswered } from '@/testing/test-utils';

// ADR scheda-totale-nella-pagina-del-conto, ADR vista-complessiva-del-conto-come-lettura-dalle-letture-registrate.
const ACCOUNT_ID = 'account-principale';
const ACCOUNT_PAGE = `/accounts/${ACCOUNT_ID}`;
const TOTAL_PAGE = `${ACCOUNT_PAGE}/total`;
const DAY_MS = 24 * 60 * 60 * 1000;

// One start for every instant: two flows recording the same days ago record the same instant.
const STARTED = Date.now();
const daysAgo = (days: number) => new Date(STARTED - days * DAY_MS);

const giveFlow = (name: string, current: number, equity: readonly [number, number][]) => {
  fakePlatform.addFlow('anna', name, { currentCapital: current });
  equity.forEach(([days, value]) => fakePlatform.recordEquity(name, daysAgo(days), value));
};

const region = (name: string) => screen.findByRole('region', { name });

const tabs = () => screen.findByRole('navigation', { name: 'Schede del conto' });

const chart = () => screen.findByRole('figure', { name: 'Valore del conto nel tempo' });

const detail = (within_: HTMLElement, term: string) =>
  within(within_).getByLabelText(term, { selector: 'dd' });

describe('AccountTotal', () => {
  beforeEach(() => {
    fakePlatform.giveAccountTo('anna', 'principale', 1000);
  });

  it('adds no tab to the page of an account with one flow', async () => {
    giveFlow('alfa', 100, []);
    await renderApp({ account: 'anna', url: ACCOUNT_PAGE });

    await tabs();
    await untilEveryRequestIsAnswered();
    expect(within(await tabs()).queryByRole('link', { name: 'Totale' })).not.toBeInTheDocument();
  });

  it('adds no tab for a draft or an archived flow beside a single one', async () => {
    giveFlow('alfa', 100, []);
    fakePlatform.addFlow('anna', 'bozza', { status: 'bozza' });
    fakePlatform.addFlow('anna', 'vecchio', { status: 'archiviato' });
    await renderApp({ account: 'anna', url: ACCOUNT_PAGE });

    await tabs();
    await untilEveryRequestIsAnswered();
    expect(within(await tabs()).queryByRole('link', { name: 'Totale' })).not.toBeInTheDocument();
  });

  it('adds the tab Totale after the overview to an account with two flows, and opens it', async () => {
    giveFlow('alfa', 1120, [[2, 1000]]);
    giveFlow('beta', 960, [[2, 1000]]);
    await renderApp({ account: 'anna', url: ACCOUNT_PAGE });

    await userEvent.click(await within(await tabs()).findByRole('link', { name: 'Totale' }));

    const names = within(await tabs())
      .getAllByRole('link')
      .map((link) => link.textContent);
    expect(names.slice(0, 2)).toEqual(['Panoramica', 'Totale']);
    const total = await region('Totale del conto');
    expect(detail(total, 'Valore')).toHaveTextContent('2080 USDC');
    expect(detail(total, 'Guadagno nel periodo')).toHaveTextContent('+80 USDC');
    expect(detail(total, 'Guadagno sul capitale dei flussi')).toHaveTextContent('+40,00%');
  });

  it('shows the gain of each flow and its weight, with the link to its page', async () => {
    giveFlow('alfa', 1120, [[2, 1000]]);
    giveFlow('beta', 960, [[2, 1000]]);
    await renderApp({ account: 'anna', url: TOTAL_PAGE });

    const table = within(await region('Flussi del conto')).getByRole('table');
    const [, alfa, beta] = within(table).getAllByRole('row');
    expect(alfa).toHaveTextContent('+120 USDC');
    expect(alfa).toHaveTextContent('53,85%');
    expect(beta).toHaveTextContent('-40 USDC');
    expect(within(alfa as HTMLElement).getByRole('link', { name: 'alfa' })).toHaveAttribute(
      'href',
      '/flows/flow-alfa',
    );
  });

  it('draws the line of the total and adds and removes the line of each flow', async () => {
    giveFlow('alfa', 1120, [[2, 1000]]);
    giveFlow('beta', 960, [[2, 1000]]);
    await renderApp({ account: 'anna', url: TOTAL_PAGE });

    const figure = await chart();
    expect(within(figure).getAllByRole('img', { name: /^Totale / })).toHaveLength(2);
    expect(within(figure).queryByRole('img', { name: /^alfa / })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('checkbox', { name: 'alfa' }));
    expect(within(await chart()).getAllByRole('img', { name: /^alfa / })).toHaveLength(2);

    await userEvent.click(screen.getByRole('checkbox', { name: 'alfa' }));
    expect(within(await chart()).queryByRole('img', { name: /^alfa / })).not.toBeInTheDocument();
  });

  it('says the period has no cycle when no flow recorded a value', async () => {
    giveFlow('alfa', 100, []);
    giveFlow('beta', 100, []);
    await renderApp({ account: 'anna', url: TOTAL_PAGE });

    expect(await region('Valore nel tempo')).toHaveTextContent('Nessun ciclo nel periodo');
    expect(await region('Posizioni per asset')).toHaveTextContent('Nessuna posizione aperta.');
  });

  it('narrows the total, the line and the gains to the period chosen', async () => {
    giveFlow('alfa', 1120, [
      [20, 900],
      [3, 1100],
    ]);
    giveFlow('beta', 960, [
      [20, 1000],
      [3, 970],
    ]);
    await renderApp({ account: 'anna', url: TOTAL_PAGE });
    expect(detail(await region('Totale del conto'), 'Guadagno nel periodo')).toHaveTextContent(
      '+180 USDC',
    );

    await userEvent.selectOptions(screen.getByLabelText('Periodo'), '7d');

    await waitFor(async () =>
      expect(detail(await region('Totale del conto'), 'Guadagno nel periodo')).toHaveTextContent(
        '+10 USDC',
      ),
    );
    expect(within(await chart()).getAllByRole('img', { name: /^Totale / })).toHaveLength(2);
    const table = within(await region('Flussi del conto')).getByRole('table');
    expect(within(table).getAllByRole('row')[1]).toHaveTextContent('+20 USDC');
  });

  it('asks nothing for a range that still lacks its ends', async () => {
    giveFlow('alfa', 100, []);
    giveFlow('beta', 100, []);
    await renderApp({ account: 'anna', url: `${TOTAL_PAGE}?period=range` });

    expect(await screen.findByText('Scegli l’inizio e la fine dell’intervallo.')).toBeVisible();
  });

  it('shows why the total cannot be read', async () => {
    giveFlow('alfa', 100, []);
    giveFlow('beta', 100, []);
    fakePlatform.stopExchange();
    await renderApp({ account: 'anna', url: TOTAL_PAGE });

    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  const shareSol = () => {
    giveFlow('alfa', 1000, []);
    giveFlow('beta', 1000, []);
    fakePlatform.holdPositions('alfa', [
      anOpenPosition({
        asset: 'SOL',
        size: '10',
        entryPrice: '100',
        stop: '90',
        pnl: '7',
        shared: true,
      }),
      anOpenPosition({ asset: 'BTC', size: '0.5', pnl: '1' }),
    ]);
    fakePlatform.holdPositions('beta', [
      anOpenPosition({
        asset: 'SOL',
        side: 'short',
        size: '4',
        entryPrice: '110',
        pnl: '-2',
        shared: true,
      }),
    ]);
  };

  const assetRows = async () =>
    within(
      within(await region('Posizioni per asset')).getByRole('table', {
        name: 'Posizioni del conto per asset',
      }),
    ).getAllByRole('row');

  it('shows one row for each asset with both exposures and their sum, and the quotas in it', async () => {
    shareSol();
    await renderApp({ account: 'anna', url: TOTAL_PAGE });

    await region('Posizioni per asset');
    const quotas = screen.getByRole('table', { name: 'Quote su SOL' });
    expect(quotas).not.toBeVisible();
    const sol = (await assetRows()).find((row) => row.textContent?.startsWith('AssetSOL'));
    expect(sol).toHaveTextContent('Direzionelong');
    expect(sol).toHaveTextContent('Quantità6');
    expect(sol).toHaveTextContent('Al rialzo10');
    expect(sol).toHaveTextContent('Al ribasso4');
    expect(sol).toHaveTextContent('+5 USDC');

    await userEvent.click(screen.getByText('Quote dei flussi su SOL'));

    expect(quotas).toBeVisible();
    const [, alfa, beta] = within(quotas).getAllByRole('row');
    expect(alfa).toHaveTextContent('Flussoalfa');
    expect(alfa).toHaveTextContent('Prezzo di ingresso100');
    expect(alfa).toHaveTextContent('Stop90');
    expect(alfa).toHaveTextContent('+7 USDC');
    expect(beta).toHaveTextContent('Stop—');
    expect(beta).toHaveTextContent('-2 USDC');
  });

  it('shows the position of the only flow of an asset in its row', async () => {
    shareSol();
    await renderApp({ account: 'anna', url: TOTAL_PAGE });

    await region('Posizioni per asset');
    const btc = (await assetRows()).find((row) => row.textContent?.startsWith('AssetBTC'));
    expect(btc).toHaveTextContent('Flussialfa');
    expect(btc).toHaveTextContent('Quantità0,5');
  });

  it('says an asset whose quotas cancel each other out has no direction', async () => {
    giveFlow('alfa', 1000, []);
    giveFlow('beta', 1000, []);
    fakePlatform.holdPositions('alfa', [anOpenPosition({ asset: 'SOL', size: '2' })]);
    fakePlatform.holdPositions('beta', [
      anOpenPosition({ asset: 'SOL', side: 'short', size: '2' }),
    ]);
    await renderApp({ account: 'anna', url: TOTAL_PAGE });

    await region('Posizioni per asset');
    expect((await assetRows())[1]).toHaveTextContent('Direzione—');
  });

  it('leads from a shared position of a flow to the row of its asset', async () => {
    shareSol();
    const { router } = await renderApp({ account: 'anna', url: '/flows/flow-alfa' });

    await userEvent.click(await screen.findByRole('link', { name: 'condiviso' }));

    expect(router.state.location.pathname).toBe(TOTAL_PAGE);
    expect(router.state.location.search).toBe('?asset=SOL');
    await region('Posizioni per asset');
    const current = (await assetRows()).find((row) => row.getAttribute('aria-current') === 'true');
    expect(current).toHaveTextContent('SOL');
    expect(current).toHaveTextContent('Asset scelto');
    expect(screen.getByRole('table', { name: 'Quote su SOL' })).toBeVisible();
  });
});
