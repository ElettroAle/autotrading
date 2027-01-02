import type { Trial, TrialDetail } from '../api/trial-schemas';

import {
  COMPARED_FIGURES,
  drawdownText,
  isModified,
  progressOf,
  RESULT_FIGURES,
  usdcText,
  winRateText,
} from './trial-figures';

const STATISTICS: NonNullable<TrialDetail['statistics']> = {
  return_percent: '6.00',
  max_drawdown_percent: '9.1',
  operations: 3,
  win_rate_percent: '50.00',
  total_fees: '4',
  funding: '-1',
  btc_return_percent: null,
};

const UNCHANGED = { classic_strategy: null, preset: null, parameters: {}, assets: null } as Trial;

describe('the figures of a trial', () => {
  it('tell what is missing', () => {
    expect(drawdownText(null)).toBe('non disponibile');
    expect(winRateText(null)).toBe('non disponibile');
  });

  it('write the deepest fall with its minus, and no fall without', () => {
    expect(drawdownText('9.1')).toBe('-9,10%');
    expect(drawdownText('0.00')).toBe('0,00%');
    expect(usdcText('4')).toBe('4 USDC');
  });

  it('are listed with their names for the result and for the comparison', () => {
    const written = (figures: typeof RESULT_FIGURES) =>
      figures.map((figure) => `${figure.name}: ${figure.of(STATISTICS)}`);

    expect(written(RESULT_FIGURES)).toEqual([
      'Calo massimo: -9,10%',
      'Operazioni vinte: 50,00%',
      'Operazioni: 3',
      'Commissioni: 4 USDC',
    ]);
    expect(written(COMPARED_FIGURES)).toEqual([
      'Rendimento: +6,00%',
      'Solo tenere BTC: non disponibile',
      'Calo massimo: -9,10%',
      'Operazioni: 3',
      'Operazioni vinte: 50,00%',
      'Commissioni: 4 USDC',
      'Funding: -1 USDC',
    ]);
  });

  it('counts the cycles done over those of the trial, none over none', () => {
    expect(progressOf({ cycles_done: 31, cycles_total: 50 } as Trial)).toBe(62);
    expect(progressOf({ cycles_done: 0, cycles_total: 0 } as Trial)).toBe(0);
  });

  it('say whether the trial changed anything of the saved version', () => {
    expect(isModified(UNCHANGED)).toBe(false);
    expect(isModified({ ...UNCHANGED, preset: 'prudente' })).toBe(true);
  });
});
