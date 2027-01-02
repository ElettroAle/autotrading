import {
  formatAmount,
  formatRate,
  formatReturn,
  formatUsd,
  NOT_AVAILABLE,
} from '@/utils/format-amount';
import { changesOfTrial, hasChanges } from '@/utils/trial-changes';

import type { Trial, TrialDetail } from '../api/trial-schemas';

// The deepest fall reads as a fall, with its minus.
export const drawdownText = (percent: string | null): string => {
  if (percent === null) {
    return NOT_AVAILABLE;
  }
  return Number(percent) === 0 ? formatRate(percent) : `-${formatRate(percent)}`;
};

export const winRateText = (percent: string | null): string =>
  percent === null ? NOT_AVAILABLE : formatRate(percent);

export const usdcText = (amount: string): string => `${formatAmount(amount)} USDC`;

export type TrialFigure = {
  readonly name: string;
  readonly of: (statistics: NonNullable<TrialDetail['statistics']>) => string;
};

const DRAWDOWN: TrialFigure = {
  name: 'Calo massimo',
  of: (figures) => drawdownText(figures.max_drawdown_percent),
};
const WIN_RATE: TrialFigure = {
  name: 'Operazioni vinte',
  of: (figures) => winRateText(figures.win_rate_percent),
};
const OPERATIONS: TrialFigure = {
  name: 'Operazioni',
  of: (figures) => String(figures.operations),
};
const FEES: TrialFigure = { name: 'Commissioni', of: (figures) => usdcText(figures.total_fees) };

// The real cost of the calls of the trial, and how many the provider did not price.
const MODEL_COST: TrialFigure = {
  name: 'Costo IA',
  of: ({ model_cost_usd, model_calls_without_cost }) =>
    `${formatUsd(model_cost_usd)} USD${
      model_calls_without_cost === 0 ? '' : `, ${model_calls_without_cost} chiamate senza costo`
    }`,
};

const RESULT_FIGURES: readonly TrialFigure[] = [DRAWDOWN, WIN_RATE, OPERATIONS, FEES];

/** The figures under the return of a trial; one that calls a model adds what the calls cost. */
export const resultFiguresOf = (paid: boolean): readonly TrialFigure[] =>
  paid ? [...RESULT_FIGURES, MODEL_COST] : RESULT_FIGURES;

/** The figures of the trials side by side, the returns too. */
export const COMPARED_FIGURES: readonly TrialFigure[] = [
  { name: 'Rendimento', of: (figures) => formatReturn(figures.return_percent) },
  { name: 'Solo tenere BTC', of: (figures) => formatReturn(figures.btc_return_percent) },
  DRAWDOWN,
  OPERATIONS,
  WIN_RATE,
  FEES,
  { name: 'Funding', of: (figures) => usdcText(figures.funding) },
];

export const progressOf = ({ cycles_done: done, cycles_total: total }: Trial): number =>
  total === 0 ? 0 : Math.floor((done / total) * 100);

export const isModified = (trial: Trial): boolean => hasChanges(changesOfTrial(trial));
