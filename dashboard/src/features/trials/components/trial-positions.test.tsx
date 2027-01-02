import { render, screen } from '@testing-library/react';

import { TrialPositions } from './trial-positions';

const POSITION = {
  asset: 'BTC',
  side: 'long',
  leverage: 2,
  opened_at: '2026-10-01T00:00:00Z',
  open_price: '60000',
  closed_at: '2026-10-02T00:00:00Z',
  close_price: '61000',
  net_pnl: '12',
  reason: 'take profit',
};

describe('TrialPositions', () => {
  it('lists the closed positions with their result and their reason', () => {
    render(<TrialPositions positions={[POSITION]} />);

    const table = screen.getByRole('table', { name: 'Posizioni chiuse della prova' });
    expect(table).toHaveTextContent('long 2x');
    expect(table).toHaveTextContent('+12 USDC');
    expect(table).toHaveTextContent('take profit');
  });

  it('says when none was closed', () => {
    render(<TrialPositions positions={[]} />);

    expect(screen.getByText('Nessuna posizione chiusa.')).toBeVisible();
  });
});
