import { screen, waitFor, within } from '@testing-library/react';

import { fakePlatform } from '@/testing/mocks/platform';
import { renderApp, untilEveryRequestIsAnswered } from '@/testing/test-utils';

const ACCOUNT_PAGE = '/accounts/account-principale';

const quota = (flow: string, side: string, size: string, entry: string) => ({
  flow_id: `flow-${flow}`,
  flow_name: flow,
  side,
  size,
  entry_price: entry,
  leverage: 2,
});

describe('SharedPositions', () => {
  let account: ReturnType<typeof fakePlatform.giveAccountTo>;

  beforeEach(() => {
    account = fakePlatform.giveAccountTo('anna', 'principale', 1000);
  });

  const share = (side: string | null, size: string) => {
    fakePlatform.shareAssets(account, [
      {
        asset: 'SOL',
        side,
        size,
        quotas: [quota('alfa', 'long', '10', '100'), quota('beta', 'short', '4', '110')],
      },
    ]);
  };

  it('shows the net position of a shared asset and the quota of each flow (R1.1.10)', async () => {
    share('long', '6');
    await renderApp({ account: 'anna', url: ACCOUNT_PAGE });

    const section = await screen.findByRole('region', { name: 'Asset condivisi fra flussi' });
    expect(within(section).getByRole('heading', { name: 'SOL' })).toBeInTheDocument();
    expect(section).toHaveTextContent('Posizione complessiva: long 6');
    const table = within(section).getByRole('table', { name: 'Quote su SOL' });
    const [, first, second] = within(table).getAllByRole('row');
    const cells = (row: HTMLElement | undefined) =>
      within(row as HTMLElement)
        .getAllByRole('cell')
        .map((cell) => cell.textContent);
    expect(cells(first)).toEqual([
      'Flussoalfa',
      'Direzionelong',
      'Dimensione10',
      'Prezzo di ingresso100',
      'Leva2',
    ]);
    expect(cells(second)?.[0]).toBe('Flussobeta');
    expect(within(first as HTMLElement).getByRole('link', { name: 'alfa' })).toHaveAttribute(
      'href',
      '/flows/flow-alfa/positions?asset=SOL',
    );
  });

  it('says there is no net position when the quotas cancel each other out', async () => {
    share(null, '0');
    await renderApp({ account: 'anna', url: ACCOUNT_PAGE });

    const section = await screen.findByRole('region', { name: 'Asset condivisi fra flussi' });
    expect(section).toHaveTextContent('Nessuna posizione complessiva: le quote si annullano');
  });

  it('adds nothing to the page of an account without shared assets', async () => {
    await renderApp({ account: 'anna', url: ACCOUNT_PAGE });

    await waitFor(() =>
      expect(
        screen.getByLabelText('Saldo (con risultato aperto)', { selector: 'dd' }),
      ).toHaveTextContent('1000'),
    );
    await untilEveryRequestIsAnswered();
    expect(
      screen.queryByRole('region', { name: 'Asset condivisi fra flussi' }),
    ).not.toBeInTheDocument();
  });
});
