import type { Trial, TrialDetail } from '../api/trial-schemas';

import {
  COMPARED_FIGURES,
  drawdownText,
  isModified,
  progressOf,
  resultFiguresOf,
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
  model_cost_usd: '0.096',
  model_calls_without_cost: 0,
};

const UNCHANGED = {
  classic_strategy: null,
  preset: null,
  parameters: {},
  assets: null,
  model: 'openrouter/deepseek-chat',
  changed_model: null,
  instructions: null,
} as unknown as Trial;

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
    const written = (figures: typeof COMPARED_FIGURES) =>
      figures.map((figure) => `${figure.name}: ${figure.of(STATISTICS)}`);

    expect(written(resultFiguresOf(false))).toEqual([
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

  it('add what the calls to the model cost for a trial that made them', () => {
    const cost = (calls: number) =>
      resultFiguresOf(true)
        .at(-1)
        ?.of({ ...STATISTICS, model_calls_without_cost: calls });

    expect(cost(0)).toBe('0,096 USD');
    expect(cost(2)).toBe('0,096 USD, 2 chiamate senza costo');
  });

  it('counts the cycles done over those of the trial, none over none', () => {
    expect(progressOf({ cycles_done: 31, cycles_total: 50 } as Trial)).toBe(62);
    expect(progressOf({ cycles_done: 0, cycles_total: 0 } as Trial)).toBe(0);
  });

  it('say whether the trial changed anything of the saved version', () => {
    expect(isModified(UNCHANGED)).toBe(false);
    expect(isModified({ ...UNCHANGED, preset: 'prudente' })).toBe(true);
    expect(isModified({ ...UNCHANGED, changed_model: 'anthropic/claude' })).toBe(true);
    expect(isModified({ ...UNCHANGED, instructions: '' })).toBe(true);
  });
});
