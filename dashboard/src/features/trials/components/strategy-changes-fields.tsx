import { Controller, type UseFormReturn } from 'react-hook-form';

import { Card } from '@/components/ui/card';
import { AssetPicker } from '@/components/ui/form/asset-picker';
import { FORM_CONTROL, FormField } from '@/components/ui/form/form-field';
import type { ClassicStrategy } from '@/hooks/use-classic-strategies';

import type { TrialFormValues } from '../utils/trial-form';

const INFO = {
  strategy: 'La strategia classica provata; il flusso vero resta com’è.',
  preset: 'Una configurazione predefinita della strategia, solo per la prova.',
  assets: 'Gli asset della prova; senza modifiche quelli del flusso.',
};

const startingParametersOf = (
  strategy: ClassicStrategy | undefined,
  preset: string,
): Record<string, string> => {
  const chosen = strategy?.presets.find((each) => each.name === preset);
  return Object.fromEntries(
    (strategy?.parameters ?? []).map((parameter) => [
      parameter.key,
      chosen?.parameters[parameter.key] ?? parameter.default ?? '',
    ]),
  );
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
  <Card>
    <details>
      <summary className="min-h-11 cursor-pointer font-semibold">
        Cambia la strategia solo per la prova
      </summary>
      <div className="space-y-2 pt-2">
        <FormField id="trial-strategy" label="Strategia" info={INFO.strategy} error={undefined}>
          {(field) => (
            <select
              {...field}
              className={FORM_CONTROL}
              {...register('strategy', {
                onChange: (event: { target: { value: string } }) => {
                  const chosen = strategies.find((each) => each.key === event.target.value);
                  setValue('preset', '');
                  setValue('parameters', startingParametersOf(chosen, ''));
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
              <input
                {...field}
                className={FORM_CONTROL}
                {...register(`parameters.${parameter.key}`)}
              />
            )}
          </FormField>
        ))}
        <Controller
          control={control}
          name="assets"
          render={({ field }) => (
            <AssetPicker
              id="trial-assets"
              info={INFO.assets}
              chosen={field.value}
              onChange={field.onChange}
              error={undefined}
            />
          )}
        />
      </div>
    </details>
    <p className="text-sm text-slate-600">Il flusso vero non viene toccato</p>
  </Card>
);
