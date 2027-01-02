import { zodResolver } from '@hookform/resolvers/zod';
import { useForm, useWatch } from 'react-hook-form';
import { useNavigate, useSearchParams } from 'react-router';

import { Card } from '@/components/ui/card';
import { ErrorMessage } from '@/components/ui/error-message';
import { FORM_CONTROL, FormField } from '@/components/ui/form/form-field';
import { Loading } from '@/components/ui/loading';
import { paths } from '@/config/paths';
import { useClassicStrategies, type ClassicStrategy } from '@/hooks/use-classic-strategies';
import { useFixedHour } from '@/hooks/use-fixed-hour';
import type { StrategyChoice, TrialChanges } from '@/types/trial-changes';
import { changesBetween, changesInSearch } from '@/utils/trial-changes';

import { useTriableFlows, type TriableFlow } from '../api/get-flows';
import { useStartTrial, useTrialEstimate } from '../api/run-trial-commands';
import { formSchema, type TrialFormValues } from '../utils/trial-form';
import { trialRequestOf } from '../utils/trial-request';

import { PeriodFields } from './period-fields';
import { StartBar } from './start-bar';
import { StrategyChangesFields } from './strategy-changes-fields';

const DEFAULT_SLIPPAGE = '0.1';

const INFO = {
  capital: 'Il capitale finto da cui parte la prova; predefinito quello del flusso.',
  slippage:
    'Quanto il prezzo di ogni esecuzione si sposta a sfavore, in percentuale; predefinito 0.1.',
};

const textsOf = (parameters: Readonly<Record<string, string | null>>): Record<string, string> =>
  Object.fromEntries(Object.entries(parameters).map(([key, value]) => [key, value ?? '']));

const savedChoiceOf = (flow: TriableFlow): StrategyChoice => ({
  strategy: flow.classic_strategy?.strategy ?? '',
  preset: flow.classic_strategy?.preset ?? '',
  parameters: textsOf(flow.classic_strategy?.parameters ?? {}),
  assets: flow.assets,
});

// The saved version of the flow with the changes the address carries over it.
const defaultsOf = (flow: TriableFlow, changes: TrialChanges): TrialFormValues => {
  const saved = savedChoiceOf(flow);
  return {
    period: '3m',
    from: '',
    to: '',
    capital: flow.allocated_capital ?? '',
    slippage: DEFAULT_SLIPPAGE,
    strategy: changes.strategy ?? saved.strategy,
    preset: changes.preset ?? saved.preset,
    parameters: { ...saved.parameters, ...changes.parameters },
    assets: [...(changes.assets ?? saved.assets)],
  };
};

const choiceOf = (values: TrialFormValues): StrategyChoice => ({
  strategy: values.strategy,
  preset: values.preset,
  parameters: values.parameters,
  assets: values.assets,
});

type TrialFormProps = {
  readonly flow: TriableFlow;
  readonly strategies: readonly ClassicStrategy[];
  readonly changes: TrialChanges;
};

const TrialForm = ({ flow, strategies, changes }: TrialFormProps) => {
  const now = useFixedHour();
  const form = useForm<TrialFormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: defaultsOf(flow, changes),
  });
  const { register, control, handleSubmit } = form;
  // Every field has its default, so the watched values are whole.
  const values = useWatch({ control }) as TrialFormValues;
  const strategy = strategies.find((each) => each.key === values.strategy);
  const saved = savedChoiceOf(flow);
  // A flow without a classic strategy sends no change: the API says why it is not tried.
  const request = trialRequestOf(
    values,
    flow.classic_strategy === null ? { parameters: {} } : changesBetween(saved, choiceOf(values)),
    now,
  );
  const estimate = useTrialEstimate(flow.id, request);
  const start = useStartTrial(flow.id);
  const navigate = useNavigate();
  const submit = handleSubmit(async () => {
    if (request === undefined) {
      return;
    }
    const trial = await start.mutateAsync(request);
    await navigate(paths.trial.getHref(trial.id));
  });
  return (
    <form
      aria-label="Nuova prova"
      noValidate
      onSubmit={(event) => void submit(event).catch(() => undefined)}
      className="space-y-3"
    >
      <PeriodFields form={form} />
      <Card>
        <FormField
          id="trial-capital"
          label="Soldi finti di partenza (USDC)"
          info={INFO.capital}
          error={undefined}
        >
          {(field) => (
            <input
              {...field}
              inputMode="decimal"
              className={FORM_CONTROL}
              {...register('capital')}
            />
          )}
        </FormField>
      </Card>
      {strategy !== undefined && (
        <StrategyChangesFields form={form} strategy={strategy} strategies={strategies} />
      )}
      <Card>
        <details>
          <summary className="min-h-11 cursor-pointer">Avanzate</summary>
          <FormField
            id="trial-slippage"
            label="Slippage (%)"
            info={INFO.slippage}
            error={undefined}
          >
            {(field) => (
              <input
                {...field}
                inputMode="decimal"
                className={FORM_CONTROL}
                {...register('slippage')}
              />
            )}
          </FormField>
        </details>
      </Card>
      <StartBar estimate={estimate} start={start} />
    </form>
  );
};

const FLOW = 'flow';

/** A new trial in one screen: the flow, the period, the virtual money and what changes only for it (R4.2.4). */
export const NewTrial = () => {
  const flows = useTriableFlows();
  const strategies = useClassicStrategies();
  const [search, setSearch] = useSearchParams();
  const failed = flows.error ?? strategies.error;
  if (failed !== null) {
    return <ErrorMessage error={failed} />;
  }
  if (flows.data === undefined || strategies.data === undefined) {
    return <Loading />;
  }
  const flow = flows.data.find((each) => each.id === search.get(FLOW));
  return (
    <div className="space-y-3">
      <Card>
        <FormField
          id="trial-flow"
          label="Flusso"
          info="Il flusso di cui si prova la strategia: la prova non lo tocca."
          error={undefined}
        >
          {(field) => (
            <select
              {...field}
              className={FORM_CONTROL}
              value={flow?.id ?? ''}
              // Another flow starts from its own values: the changes of the previous one are left.
              onChange={(event) => setSearch({ [FLOW]: event.target.value }, { replace: true })}
            >
              <option value="">Scegli un flusso</option>
              {flows.data.map((each) => (
                <option key={each.id} value={each.id}>
                  {each.name}
                </option>
              ))}
            </select>
          )}
        </FormField>
      </Card>
      {flow !== undefined && (
        <TrialForm
          key={flow.id}
          flow={flow}
          strategies={strategies.data}
          changes={changesInSearch(search)}
        />
      )}
    </div>
  );
};
