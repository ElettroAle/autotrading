import { formatAmount, formatPercent, formatRate } from '@/utils/format-amount';

import type { Trial } from '../api/trial-schemas';

const NOT_AVAILABLE = 'non disponibile';

export const returnText = (percent: string | null): string =>
  percent === null ? NOT_AVAILABLE : formatPercent(percent);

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

export const progressOf = ({ cycles_done: done, cycles_total: total }: Trial): number =>
  total === 0 ? 0 : Math.floor((done / total) * 100);

export const isModified = (trial: Trial): boolean =>
  trial.classic_strategy !== null ||
  trial.preset !== null ||
  trial.assets !== null ||
  Object.keys(trial.parameters).length > 0;
