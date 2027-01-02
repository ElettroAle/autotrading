import type { TrialChanges } from '@/types/trial-changes';
import { decimalOf, isBlank } from '@/utils/decimal-text';
import { DAY_MS } from '@/utils/durations';

/** The lengths of the period a button chooses, in days; «dates» takes the two days the user writes. */
export const PERIOD_CHOICES = [
  { key: '1m', label: '1 mese', days: 30 },
  { key: '3m', label: '3 mesi', days: 90 },
  { key: '6m', label: '6 mesi', days: 180 },
  { key: 'dates', label: 'Date…', days: undefined },
] as const;

export type PeriodKey = (typeof PERIOD_CHOICES)[number]['key'];

export type PeriodValues = {
  readonly period: PeriodKey;
  /** Days as a date field writes them, «2026-10-01», both included. */
  readonly from: string;
  readonly to: string;
};

export type TrialRequest = {
  readonly since: string;
  readonly until: string;
  readonly capital?: string;
  readonly slippage_percent?: string;
  readonly classic_strategy?: string;
  readonly preset?: string;
  readonly parameters?: Record<string, string | null>;
  readonly assets?: string[];
  readonly model?: string;
  readonly instructions?: string;
};

const isoOf = (instant: number): string => new Date(instant).toISOString();

/** The period in the instants the API takes, in UTC; undefined while the days are not written. */
export const periodOf = (
  { period, from, to }: PeriodValues,
  now: number,
): { since: string; until: string } | undefined => {
  const days = PERIOD_CHOICES.find((choice) => choice.key === period)?.days;
  if (days !== undefined) {
    return { since: isoOf(now - days * DAY_MS), until: isoOf(now) };
  }
  if (from === '' || to === '') {
    return undefined;
  }
  // The last day is included: the period ends with it, never after now.
  const until = Math.min(Date.parse(`${to}T00:00:00Z`) + DAY_MS, now);
  return { since: isoOf(Date.parse(`${from}T00:00:00Z`)), until: isoOf(until) };
};

/** The changes as the API takes them: a blank parameter is empty, and nothing unchanged is sent. */
export const changesRequestOf = ({
  strategy,
  preset,
  parameters,
  assets,
  model,
  instructions,
}: TrialChanges) => ({
  ...(strategy === undefined ? {} : { classic_strategy: strategy }),
  ...(preset === undefined ? {} : { preset }),
  ...(Object.keys(parameters).length === 0
    ? {}
    : {
        parameters: Object.fromEntries(
          Object.entries(parameters).map(([key, value]) => [
            key,
            isBlank(value) ? null : decimalOf(value),
          ]),
        ),
      }),
  ...(assets === undefined ? {} : { assets: [...assets] }),
  ...(model === undefined ? {} : { model }),
  ...(instructions === undefined ? {} : { instructions }),
});

export const trialRequestOf = (
  values: PeriodValues & { readonly capital: string; readonly slippage: string },
  changes: TrialChanges,
  now: number,
): TrialRequest | undefined => {
  const period = periodOf(values, now);
  if (period === undefined) {
    return undefined;
  }
  return {
    ...period,
    ...(isBlank(values.capital) ? {} : { capital: decimalOf(values.capital) }),
    ...(isBlank(values.slippage) ? {} : { slippage_percent: decimalOf(values.slippage) }),
    ...changesRequestOf(changes),
  };
};
