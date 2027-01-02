import type { ReactNode } from 'react';
import { useFormContext, useWatch } from 'react-hook-form';

import { Card } from '@/components/ui/card';
import type { ClassicStrategy } from '@/hooks/use-classic-strategies';
import { startingParametersOf } from '@/utils/starting-parameters';

import { CLASSIC, DISCRETIONARY, type FlowFormValues } from '../utils/flow-form';

const CHOICE = 'strategy-choice';

type ChoiceCardProps = {
  readonly value: string;
  readonly title: string;
  readonly description: string;
  readonly chosen: boolean;
  readonly disabled?: boolean;
  readonly onChoose?: () => void;
  readonly children?: ReactNode;
};

// A card the user picks as a whole: the radio names itself by the title of the card, and a press anywhere on the card
// chooses it.
const ChoiceCard = ({
  value,
  title,
  description,
  chosen,
  disabled = false,
  onChoose,
  children,
}: ChoiceCardProps) => {
  const id = `${CHOICE}-${value}`;
  const choose = disabled || chosen ? undefined : onChoose;
  return (
    <Card
      onClick={choose}
      className={[
        chosen ? 'ring-2 ring-blue-700' : '',
        disabled ? 'text-slate-500' : 'cursor-pointer',
      ].join(' ')}
    >
      <div className="flex items-start gap-2">
        <input
          id={id}
          type="radio"
          name={CHOICE}
          value={value}
          checked={chosen}
          disabled={disabled}
          onChange={choose}
          aria-labelledby={`${id}-title`}
          aria-describedby={`${id}-description`}
          className="mt-1"
        />
        <div className="space-y-1">
          <p id={`${id}-title`} className="font-semibold">
            {title}
          </p>
          <p id={`${id}-description`} className="text-sm text-slate-600">
            {description}
          </p>
          {children}
        </div>
      </div>
    </Card>
  );
};

const Labels = ({ labels }: { labels: readonly string[] }) => (
  <ul aria-label="Etichette" className="flex flex-wrap gap-1">
    {labels.map((label) => (
      <li key={label} className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
        {label}
      </li>
    ))}
  </ul>
);

// A group of cards: one under the other on a phone, side by side on a wider screen.
const ChoiceGroup = ({ legend, children }: { legend: string; children: ReactNode }) => (
  <fieldset className="min-w-0 space-y-2">
    <legend className="font-medium">{legend}</legend>
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{children}</div>
  </fieldset>
);

/**
 * The section "Come decide" at the top of the form: the cards of the kinds in their groups, none chosen at creation, the
 * classic strategies from the catalog with name, sentence and labels; the rules of the user are not choosable yet
 * (R7.1.1). Choosing a classic strategy starts its parameters from their defaults.
 */
export const StrategyKindFields = ({ strategies }: { strategies: ClassicStrategy[] }) => {
  const { control, setValue } = useFormContext<FlowFormValues>();
  const [kind, chosenStrategy] = useWatch({ control, name: ['strategy_kind', 'classic_strategy'] });
  const chooseDiscretionary = () => {
    setValue('strategy_kind', DISCRETIONARY, { shouldDirty: true });
  };
  const chooseStrategy = (strategy: ClassicStrategy) => {
    setValue('strategy_kind', CLASSIC, { shouldDirty: true });
    setValue('classic_strategy', strategy.key, { shouldDirty: true });
    setValue('strategy_preset', '', { shouldDirty: true });
    setValue('strategy_parameters', startingParametersOf(strategy, ''), { shouldDirty: true });
  };
  return (
    <fieldset className="min-w-0 space-y-3">
      <legend className="text-lg font-semibold">Come decide</legend>
      <ChoiceGroup legend="Con l'IA">
        <ChoiceCard
          value={DISCRETIONARY}
          title="Discrezionale"
          description="Un modello IA legge le fonti e decide a ogni ciclo, con le tue istruzioni."
          chosen={kind === DISCRETIONARY}
          onChoose={chooseDiscretionary}
        />
      </ChoiceGroup>
      <ChoiceGroup legend="Strategie classiche">
        {strategies.map((strategy) => (
          <ChoiceCard
            key={strategy.key}
            value={strategy.key}
            title={strategy.name}
            description={strategy.description}
            chosen={kind === CLASSIC && chosenStrategy === strategy.key}
            onChoose={() => chooseStrategy(strategy)}
          >
            <Labels labels={strategy.labels} />
          </ChoiceCard>
        ))}
      </ChoiceGroup>
      <ChoiceGroup legend="Regole tue">
        <ChoiceCard
          value="a_regole"
          title="A regole"
          description="Regole scritte da te: non ancora disponibile."
          chosen={false}
          disabled
        />
      </ChoiceGroup>
    </fieldset>
  );
};
