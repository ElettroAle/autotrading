import { type z } from 'zod';

import { type strategyKindSchema } from '@/types/classic-strategy';

/** How a flow decides, as the API names it (R7.1.1). */
export type StrategyKind = z.infer<typeof strategyKindSchema>;

const KIND_LABELS: Readonly<Record<StrategyKind, string>> = {
  discrezionale: 'Discrezionale',
  classica: 'Classica',
  a_regole: 'A regole',
};

const isKind = (kind: string): kind is StrategyKind => kind in KIND_LABELS;

/** The label of a kind; a kind the dashboard does not know yet is shown as the API names it. */
export const strategyKindLabel = (kind: string): string =>
  isKind(kind) ? KIND_LABELS[kind] : kind;

/** The kinds a list of flows filters by, in the order of the form. */
export const STRATEGY_KIND_CHOICES = (Object.keys(KIND_LABELS) as StrategyKind[]).map((kind) => ({
  value: kind,
  label: KIND_LABELS[kind],
}));

type Decider = {
  readonly kind: string;
  readonly strategy?: string | null;
  readonly preset?: string | null;
  readonly modified?: boolean;
};

/**
 * The label of how a flow decides: the kind and, for a classic flow, its strategy and the preset it started from, with
 * "modificata" when its values differ from it: «Classica · Forza relativa · 14 giorni, 34 asset, 5 contro 5» (R7.1.1).
 */
export const deciderLabel = ({ kind, strategy, preset, modified = false }: Decider): string =>
  [strategyKindLabel(kind), strategy ?? null, preset ?? null, modified ? 'modificata' : null]
    .filter((part): part is string => part !== null)
    .join(' · ');
