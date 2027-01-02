import { useFormContext, useWatch } from 'react-hook-form';

import { InputField } from '@/components/ui/form/input-field';
import { SelectField } from '@/components/ui/form/select-field';
import type { ClassicStrategy, StrategyParameter } from '@/hooks/use-classic-strategies';
import { startingParametersOf } from '@/utils/starting-parameters';

import { useStrategyPreview, type StrategyPreview } from '../api/preview-classic-strategy';
import { FLOW_FIELD_INFO } from '../utils/field-info';
import { previewRequestOf, type FlowFormValues, type PreviewValues } from '../utils/flow-form';

const CHOICE = 'scelta';
const ACTIVATED = 'attivata dalla strategia';

const PREVIEW_FIELDS = [
  'classic_strategy',
  'strategy_parameters',
  'strategy_preset',
  'max_leverage',
  'max_margin_exposure_percent',
  'max_value_exposure_percent',
  'max_total_margin_exposure_percent',
  'max_total_value_exposure_percent',
  'assets',
  'cycle_minutes',
] as const;

// What the parameter starts from and what it admits, as the strategy declares them.
const hintOf = (parameter: StrategyParameter): string =>
  `predefinito ${parameter.default ?? 'vuoto'} · ${parameter.allowed}`;

const groupsOf = (strategy: ClassicStrategy): [string, StrategyParameter[]][] => {
  const groups = new Map<string, StrategyParameter[]>();
  for (const parameter of strategy.parameters) {
    groups.set(parameter.group, [...(groups.get(parameter.group) ?? []), parameter]);
  }
  return [...groups];
};

const ParameterField = ({
  parameter,
  refusal,
}: {
  parameter: StrategyParameter;
  refusal: string | undefined;
}) => {
  const {
    register,
    formState: { errors },
  } = useFormContext<FlowFormValues>();
  const name = `strategy_parameters.${parameter.key}` as const;
  // The refusal of the saving first; while the user types, the one the preview computes.
  const saved = errors.strategy_parameters?.[parameter.key]?.message;
  const error = saved ?? refusal;
  const reason = error === undefined ? undefined : { message: error };
  const id = `flow-strategy-${parameter.key}`;
  return parameter.kind === CHOICE ? (
    <SelectField
      id={id}
      label={parameter.label}
      info={parameter.info}
      placeholder="Scegli un valore"
      choices={parameter.choices.map((choice) => ({ value: choice, label: choice }))}
      error={reason}
      {...register(name)}
    />
  ) : (
    <InputField
      id={id}
      label={parameter.label}
      info={parameter.info}
      hint={hintOf(parameter)}
      error={reason}
      inputMode="decimal"
      {...register(name)}
    />
  );
};

const PreviewNotes = ({ preview }: { preview: StrategyPreview | undefined }) => (
  <>
    <p aria-label="Riepilogo della strategia" aria-live="polite" className="font-medium">
      {preview?.summary ?? ''}
    </p>
    {preview !== undefined && preview.warnings.length > 0 && (
      <ul aria-label="Avvisi della strategia" className="list-inside list-disc text-amber-900">
        {preview.warnings.map((warning) => (
          <li key={warning}>{warning}</li>
        ))}
      </ul>
    )}
  </>
);

// The sources of a classic flow are those of its strategy: read-only, with their adapters and parameters.
const ActivatedSources = ({ preview }: { preview: StrategyPreview | undefined }) =>
  preview === undefined || preview.sources.length === 0 ? null : (
    <fieldset className="min-w-0 space-y-1">
      <legend className="font-semibold">Fonti</legend>
      <ul aria-label="Fonti della strategia" className="space-y-1 text-sm">
        {preview.sources.flatMap((source) =>
          source.adapters.map((adapter) => (
            <li key={`${source.name}-${adapter.name}`}>
              <span className="font-medium">{source.name}</span> · {adapter.name} (peso{' '}
              {adapter.weight}) — {ACTIVATED}
            </li>
          )),
        )}
      </ul>
    </fieldset>
  );

/**
 * The panel of a classic strategy: its presets, the sentence that sums it up and the warnings of coherence with the
 * risk, both from the API at every change, its parameters in their groups with info, default, values admitted and the
 * refusal under the field, and the sources it activates, read-only (R7.1.1, R7.2.5).
 */
export const ClassicStrategyFields = ({ strategy }: { strategy: ClassicStrategy }) => {
  const { control, register, setValue } = useFormContext<FlowFormValues>();
  const watched = useWatch({ control, name: PREVIEW_FIELDS });
  const values = Object.fromEntries(
    PREVIEW_FIELDS.map((field, index) => [field, watched[index]]),
  ) as PreviewValues;
  const preview = useStrategyPreview(previewRequestOf(values));
  const refusalOf = (key: string) =>
    preview.data?.refusals.find((refusal) => refusal.parameter === key)?.reason;
  return (
    <section aria-label={`Parametri di ${strategy.name}`} className="space-y-3">
      <SelectField
        id="flow-strategy-preset"
        label="Configurazione predefinita"
        info={FLOW_FIELD_INFO.strategyPreset}
        placeholder="Valori predefiniti"
        choices={strategy.presets.map((preset) => ({ value: preset.name, label: preset.name }))}
        {...register('strategy_preset', {
          onChange: (event: { target: { value: string } }) =>
            setValue('strategy_parameters', startingParametersOf(strategy, event.target.value)),
        })}
      />
      <PreviewNotes preview={preview.data} />
      {groupsOf(strategy).map(([group, parameters]) => (
        <fieldset key={group} className="min-w-0 space-y-2">
          <legend className="font-semibold">{group}</legend>
          <div className="flex min-w-0 flex-wrap gap-4">
            {parameters.map((parameter) => (
              <ParameterField
                key={parameter.key}
                parameter={parameter}
                refusal={refusalOf(parameter.key)}
              />
            ))}
          </div>
        </fieldset>
      ))}
      <ActivatedSources preview={preview.data} />
    </section>
  );
};
