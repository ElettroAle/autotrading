import type { UseFormReturn } from 'react-hook-form';

import { FORM_CONTROL, FormField } from '@/components/ui/form/form-field';
import type { ClassicStrategy } from '@/hooks/use-classic-strategies';
import { startingParametersOf } from '@/utils/starting-parameters';

import type { TrialFormValues } from '../utils/trial-form';

import { TrialAssetsField, TrialChangesSection } from './trial-changes-section';

const INFO = {
  strategy: 'La strategia classica provata; il flusso vero resta com’è.',
  preset: 'Una configurazione predefinita della strategia, solo per la prova.',
};

type StrategyChangesFieldsProps = {
  readonly form: UseFormReturn<TrialFormValues>;
  readonly strategy: ClassicStrategy;
  readonly strategies: readonly ClassicStrategy[];
};

/** The closed section that changes the strategy only for the trial: the real flow is not touched. */
export const StrategyChangesFields = ({
  form: { register, control, setValue },
  strategy,
  strategies,
}: StrategyChangesFieldsProps) => (
  <TrialChangesSection title="Cambia la strategia solo per la prova">
    <FormField id="trial-strategy" label="Strategia" info={INFO.strategy} error={undefined}>
      {(field) => (
        <select
          {...field}
          className={FORM_CONTROL}
          {...register('strategy', {
            onChange: (event: { target: { value: string } }) => {
              const chosen = strategies.find((each) => each.key === event.target.value);
              setValue('preset', '');
              setValue('parameters', startingParametersOf(chosen ?? strategy, ''));
            },
          })}
        >
          {strategies.map((each) => (
            <option key={each.key} value={each.key}>
              {each.name}
            </option>
          ))}
        </select>
      )}
    </FormField>
    <FormField
      id="trial-preset"
      label="Configurazione predefinita"
      info={INFO.preset}
      error={undefined}
    >
      {(field) => (
        <select
          {...field}
          className={FORM_CONTROL}
          {...register('preset', {
            onChange: (event: { target: { value: string } }) =>
              setValue('parameters', startingParametersOf(strategy, event.target.value)),
          })}
        >
          <option value="">Nessuna</option>
          {strategy.presets.map((preset) => (
            <option key={preset.name} value={preset.name}>
              {preset.name}
            </option>
          ))}
        </select>
      )}
    </FormField>
    {strategy.parameters.map((parameter) => (
      <FormField
        key={parameter.key}
        id={`trial-parameter-${parameter.key}`}
        label={parameter.label}
        info={parameter.info}
        hint={parameter.allowed}
        error={undefined}
      >
        {(field) => (
          <input {...field} className={FORM_CONTROL} {...register(`parameters.${parameter.key}`)} />
        )}
      </FormField>
    ))}
    <TrialAssetsField control={control} />
  </TrialChangesSection>
);
