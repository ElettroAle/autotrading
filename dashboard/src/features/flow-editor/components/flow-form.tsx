import { zodResolver } from '@hookform/resolvers/zod';
import { Controller, FormProvider, useForm, useFormContext, useWatch } from 'react-hook-form';

import { Card } from '@/components/ui/card';
import { CommandButton } from '@/components/ui/command-button';
import { AssetPicker } from '@/components/ui/form/asset-picker';
import { CheckboxField } from '@/components/ui/form/checkbox-field';
import { FORM_CONTROL, FORM_TEXT_AREA, FormField } from '@/components/ui/form/form-field';
import { InputField } from '@/components/ui/form/input-field';
import { SelectField, type SelectOption } from '@/components/ui/form/select-field';
import type { ClassicStrategy } from '@/hooks/use-classic-strategies';
import type { Model, Provider } from '@/hooks/use-model-catalog';
import { useTradableAssets } from '@/hooks/use-tradable-assets';
import { showRefusal } from '@/lib/form-errors';

import type { Account } from '../api/get-accounts';
import type { Source } from '../api/get-sources';
import type { DefaultSystemPrompt } from '../api/get-system-prompt';
import { FLOW_FIELD_INFO } from '../utils/field-info';
import {
  decidesWithStrategy,
  flowFormSchema,
  formFieldOf,
  type FlowFormValues,
} from '../utils/flow-form';

import { AccountExposureField } from './account-exposure-field';
import { AssetUniverseFields } from './asset-universe-fields';
import { ClassicStrategyFields } from './classic-strategy-fields';
import { ConsecutiveLossFields } from './consecutive-loss-fields';
import { ExecutionFields } from './execution-fields';
import { FeesField } from './fees-field';
import { MemoryFields } from './memory-fields';
import { ModelFields } from './model-fields';
import { SourceFields } from './source-fields';
import { StrategyKindFields } from './strategy-kind-fields';
import { SystemPromptField } from './system-prompt-field';
import { TrailingStopFields } from './trailing-stop-fields';

// How suspended openings resume: by the user, or on their own at the next midnight UTC (R3.2.2).
const OPENINGS_RESUME_CHOICES: readonly SelectOption[] = [
  { value: 'manual', label: 'manuale' },
  { value: 'next_day', label: 'il giorno dopo' },
];

type FlowFormProps = {
  readonly values: FlowFormValues;
  readonly accounts: Account[];
  readonly models: Model[];
  readonly providers: Provider[];
  readonly sources: Source[];
  readonly systemPrompt: DefaultSystemPrompt;
  readonly classicStrategies: ClassicStrategy[];
  readonly submitLabel: string;
  /** Whether the account is chosen: at creation and on a draft; any other flow keeps its own (ADR
   * assegnazione-della-bozza-nel-form-di-configurazione). */
  readonly accountChosen?: boolean;
  /** The flow being modified, which keeps its own assets in the list of today of its universe (R7.2.4). */
  readonly flowId?: string;
  readonly onSave: (values: FlowFormValues) => Promise<unknown>;
  /** Tries the classic strategy as the form holds it, saved or not, on the past (R4.2.4). */
  readonly onTry?: (values: FlowFormValues) => void;
};

/** The account of the flow, read and not chosen, by its name when the accounts are read (R1.1.1). */
const FixedAccount = ({ accountId, accounts }: { accountId: string; accounts: Account[] }) => (
  <FormField id="flow-account" label="Conto" info={FLOW_FIELD_INFO.account} error={undefined}>
    {(control) => (
      <input
        {...control}
        readOnly
        value={accounts.find((account) => account.id === accountId)?.name ?? accountId}
        className={FORM_CONTROL}
      />
    )}
  </FormField>
);

type AgentFieldsProps = Pick<FlowFormProps, 'models' | 'providers' | 'sources' | 'systemPrompt'> & {
  readonly currentModel: string;
};

/**
 * What only a flow that decides with the agent has: its sources chosen, its model, its memory, what its context adds,
 * its instructions and its system prompt (R7.1.1).
 */
const AgentFields = ({
  models,
  providers,
  sources,
  systemPrompt,
  currentModel,
}: AgentFieldsProps) => {
  const {
    register,
    formState: { errors },
  } = useFormContext<FlowFormValues>();
  return (
    <>
      <SourceFields sources={sources} />
      <ModelFields models={models} providers={providers} currentModel={currentModel} />
      <MemoryFields />
      <AccountExposureField />
      <FeesField />
      <FormField
        id="flow-instructions"
        label="Istruzioni"
        info={FLOW_FIELD_INFO.instructions}
        error={errors.instructions?.message}
      >
        {(control) => (
          <textarea
            {...control}
            {...register('instructions')}
            rows={4}
            className={FORM_TEXT_AREA}
          />
        )}
      </FormField>
      <SystemPromptField systemPrompt={systemPrompt} />
    </>
  );
};

/**
 * The whole configuration of a flow in one form (ADR 0131): the choices of sources and models come from the catalogs,
 * and every reason of a refusal shows beside the field it concerns (R2.3.3). How the flow decides comes first: until it
 * is chosen the form shows nothing else, and a classic strategy takes the place of the fields of the agent (R7.1.1).
 */
export const FlowForm = ({
  values,
  accounts,
  models,
  providers,
  sources,
  systemPrompt,
  classicStrategies,
  submitLabel,
  accountChosen = true,
  flowId,
  onSave,
  onTry,
}: FlowFormProps) => {
  const form = useForm<FlowFormValues>({ resolver: zodResolver(flowFormSchema), values });
  // Without the list of the tradable assets the user cannot choose them: the form waits for it (ADR 0147).
  const tradable = useTradableAssets();
  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = form;
  const [kind, strategyKey] = useWatch({ control, name: ['strategy_kind', 'classic_strategy'] });
  const strategy = decidesWithStrategy({ strategy_kind: kind })
    ? classicStrategies.find((candidate) => candidate.key === strategyKey)
    : undefined;
  const assetChoice = useWatch({ control, name: 'asset_universe.mode' });

  const save = handleSubmit(async (submitted) => {
    try {
      await onSave(submitted);
    } catch (error) {
      showRefusal(error, setError, formFieldOf);
    }
  });

  return (
    <FormProvider {...form}>
      <Card className="min-w-0">
        <form
          aria-label="Configurazione del flusso"
          noValidate
          onSubmit={(event) => void save(event)}
          className="space-y-4"
        >
          {errors.root?.server?.message !== undefined && (
            <p role="alert" className="text-red-700">
              {errors.root.server.message}
            </p>
          )}
          <StrategyKindFields strategies={classicStrategies} />
          {kind !== '' && (
            <>
              {strategy !== undefined && <ClassicStrategyFields strategy={strategy} />}
              <FormField
                id="flow-name"
                label="Nome"
                info={FLOW_FIELD_INFO.name}
                error={errors.name?.message}
              >
                {(control) => <input {...control} {...register('name')} className={FORM_CONTROL} />}
              </FormField>
              {accountChosen ? (
                <FormField
                  id="flow-account"
                  label="Conto"
                  info={FLOW_FIELD_INFO.account}
                  error={errors.account_id?.message}
                >
                  {(control) => (
                    <select {...control} {...register('account_id')} className={FORM_CONTROL}>
                      <option value="">Scegli un conto</option>
                      {accounts.map((account) => (
                        <option key={account.id} value={account.id}>
                          {account.name}
                        </option>
                      ))}
                    </select>
                  )}
                </FormField>
              ) : (
                <FixedAccount accountId={values.account_id} accounts={accounts} />
              )}
              <AssetUniverseFields flowId={flowId} />
              {assetChoice === 'list' && (
                <Controller
                  control={control}
                  name="assets"
                  render={({ field }) => (
                    <AssetPicker
                      id="flow-assets"
                      info={FLOW_FIELD_INFO.assets}
                      chosen={field.value}
                      onChange={field.onChange}
                      onBlur={field.onBlur}
                      inputRef={field.ref}
                      error={errors.assets?.message}
                    />
                  )}
                />
              )}
              <FormField
                id="flow-cycle-minutes"
                label="Intervallo del ciclo in minuti"
                info={FLOW_FIELD_INFO.cycleMinutes}
                error={errors.cycle_minutes?.message}
              >
                {(control) => (
                  <input
                    {...control}
                    {...register('cycle_minutes')}
                    inputMode="numeric"
                    className={FORM_CONTROL}
                  />
                )}
              </FormField>
              <FormField
                id="flow-cycle-start-time"
                label="Orario di partenza"
                info={FLOW_FIELD_INFO.cycleStartTime}
                error={errors.cycle_start_time?.message}
              >
                {(control) => (
                  <input {...control} {...register('cycle_start_time')} className={FORM_CONTROL} />
                )}
              </FormField>
              {strategy === undefined && (
                <AgentFields
                  models={models}
                  providers={providers}
                  sources={sources}
                  systemPrompt={systemPrompt}
                  currentModel={values.model}
                />
              )}
              <fieldset className="min-w-0 space-y-2">
                <legend className="font-semibold">Rischio</legend>
                <FormField
                  id="flow-max-leverage"
                  label="Leva massima"
                  info={FLOW_FIELD_INFO.maxLeverage}
                  error={errors.max_leverage?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('max_leverage')}
                      inputMode="numeric"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <FormField
                  id="flow-max-margin-exposure"
                  label="Esposizione massima del margine (%)"
                  info={FLOW_FIELD_INFO.maxMarginExposure}
                  error={errors.max_margin_exposure_percent?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('max_margin_exposure_percent')}
                      inputMode="decimal"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <FormField
                  id="flow-max-value-exposure"
                  label="Esposizione massima del valore (%)"
                  info={FLOW_FIELD_INFO.maxValueExposure}
                  error={errors.max_value_exposure_percent?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('max_value_exposure_percent')}
                      inputMode="decimal"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <FormField
                  id="flow-max-total-margin-exposure"
                  label="Esposizione complessiva massima del margine (%)"
                  info={FLOW_FIELD_INFO.maxTotalMarginExposure}
                  error={errors.max_total_margin_exposure_percent?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('max_total_margin_exposure_percent')}
                      inputMode="decimal"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <FormField
                  id="flow-max-total-value-exposure"
                  label="Esposizione complessiva massima del valore (%)"
                  info={FLOW_FIELD_INFO.maxTotalValueExposure}
                  error={errors.max_total_value_exposure_percent?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('max_total_value_exposure_percent')}
                      inputMode="decimal"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <FormField
                  id="flow-max-consecutive-failures"
                  label="Massimo di cicli falliti consecutivi"
                  info={FLOW_FIELD_INFO.maxConsecutiveFailures}
                  error={errors.max_consecutive_failures?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('max_consecutive_failures')}
                      inputMode="numeric"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <InputField
                  id="flow-max-daily-loss"
                  label="Perdita giornaliera massima (%)"
                  info={FLOW_FIELD_INFO.maxDailyLoss}
                  error={errors.max_daily_loss_percent}
                  inputMode="decimal"
                  {...register('max_daily_loss_percent')}
                />
                <InputField
                  id="flow-max-drawdown"
                  label="Perdita massima dal picco (%)"
                  info={FLOW_FIELD_INFO.maxDrawdown}
                  error={errors.max_drawdown_percent}
                  inputMode="decimal"
                  {...register('max_drawdown_percent')}
                />
                <SelectField
                  id="flow-openings-resume"
                  label="Ripresa delle aperture"
                  info={FLOW_FIELD_INFO.openingsResume}
                  placeholder="Scegli la ripresa"
                  choices={OPENINGS_RESUME_CHOICES}
                  error={errors.openings_resume}
                  {...register('openings_resume')}
                />
                <ConsecutiveLossFields />
                <FormField
                  id="flow-default-stop-loss"
                  label="Stop loss predefinito (%)"
                  info={FLOW_FIELD_INFO.defaultStopLoss}
                  error={errors.default_stop_loss_percent?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('default_stop_loss_percent')}
                      inputMode="decimal"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <FormField
                  id="flow-default-take-profit"
                  label="Take profit predefinito (%)"
                  info={FLOW_FIELD_INFO.defaultTakeProfit}
                  error={errors.default_take_profit_percent?.message}
                >
                  {(control) => (
                    <input
                      {...control}
                      {...register('default_take_profit_percent')}
                      inputMode="decimal"
                      className={FORM_CONTROL}
                    />
                  )}
                </FormField>
                <TrailingStopFields />
                {strategy === undefined && (
                  <FormField
                    id="flow-minimum-confidence"
                    label="Confidenza minima (0-100)"
                    info={FLOW_FIELD_INFO.minimumConfidence}
                    error={errors.minimum_confidence?.message}
                  >
                    {(control) => (
                      <input
                        {...control}
                        {...register('minimum_confidence')}
                        inputMode="numeric"
                        className={FORM_CONTROL}
                      />
                    )}
                  </FormField>
                )}
                <ExecutionFields />
              </fieldset>
              <FormField
                id="flow-allocated-capital"
                label="Capitale allocato"
                info={FLOW_FIELD_INFO.allocatedCapital}
                error={errors.allocated_capital?.message}
              >
                {(control) => (
                  <input
                    {...control}
                    {...register('allocated_capital')}
                    inputMode="decimal"
                    className={FORM_CONTROL}
                  />
                )}
              </FormField>
              <CheckboxField
                label="Porta le aperture al minimo dell'exchange"
                info={FLOW_FIELD_INFO.bringToMinimum}
                {...register('bring_to_minimum')}
              />
              <CheckboxField
                label="Chiusura parziale"
                info={FLOW_FIELD_INFO.partialClose}
                {...register('partial_close')}
              />
              <button
                type="submit"
                disabled={isSubmitting || !tradable.isSuccess}
                className="rounded bg-blue-700 px-3 py-1.5 text-white disabled:opacity-50"
              >
                {submitLabel}
              </button>
              {strategy !== undefined && onTry !== undefined && (
                <div className="space-y-1">
                  <CommandButton tone="secondary" onClick={() => onTry(form.getValues())}>
                    Prova sullo storico
                  </CommandButton>
                  <p className="text-sm text-slate-600">
                    La prova usa strategia, parametri e asset del form, anche non salvati; il resto
                    è quello del flusso salvato.
                  </p>
                </div>
              )}
            </>
          )}
        </form>
      </Card>
    </FormProvider>
  );
};
