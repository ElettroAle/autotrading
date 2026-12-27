import { render, screen, within } from '@testing-library/react';

import { RELATIVE_STRENGTH_DECISION } from '@/testing/mocks/classic-strategies';

import { StrategyRankingTable } from './strategy-ranking-table';

// The value of a cell without the header the table repeats in it for a phone.
const valuesOf = (row: HTMLElement): string[] =>
  within(row)
    .getAllByRole('cell')
    .map((cell) =>
      [...cell.childNodes]
        .slice(1)
        .map((node) => node.textContent)
        .join(''),
    );

const rowOf = (asset: string) =>
  screen
    .getAllByRole('row')
    .slice(1)
    .find((row) => valuesOf(row)[0] === asset) as HTMLElement;

// R7.2.5: the ranking of a cycle of a classic strategy, one row per asset.
describe('StrategyRankingTable', () => {
  it('shows place, value, category, position and action of every asset, the asset first', () => {
    render(<StrategyRankingTable decision={RELATIVE_STRENGTH_DECISION} />);

    const table = screen.getByRole('table', { name: 'Classifica di Forza relativa' });
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((header) => header.textContent),
    ).toEqual(['Asset', 'Posto', 'Variazione 336h', 'Categoria', 'Posizione', 'Azione']);
    expect(valuesOf(rowOf('BTC'))).toEqual(['BTC', '1', '+12,40%', 'forte', '—', 'apri']);
    expect(valuesOf(rowOf('SOL'))).toEqual(['SOL', '—', '—', 'fuori classifica', '—', 'mantieni']);
  });

  it('gives the reason of every asset under its row', () => {
    render(<StrategyRankingTable decision={RELATIVE_STRENGTH_DECISION} />);

    expect(
      screen.getByText('posto 2 su 2, variazione 336h -3,0%: debole, in long, inverte'),
    ).toBeInTheDocument();
  });

  it('says why a cycle kept everything above the table', () => {
    render(
      <StrategyRankingTable
        decision={{ ...RELATIVE_STRENGTH_DECISION, nota: 'dato insufficiente: mantiene tutto' }}
      />,
    );

    expect(screen.getByRole('note')).toHaveTextContent('dato insufficiente: mantiene tutto');
  });
});
