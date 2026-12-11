import { useFormContext, useWatch } from 'react-hook-form';

import { InputField } from '@/components/ui/form/input-field';
import { SelectField, type SelectOption } from '@/components/ui/form/select-field';

import { FLOW_FIELD_INFO } from '../utils/field-info';
import type { FlowFormValues } from '../utils/flow-form';

// How the orders the agent decides go to the exchange (R1.5.6).
const EXECUTION_CHOICES: readonly SelectOption[] = [
  { value: 'market', label: 'A mercato' },
  { value: 'limit', label: 'A limite' },
];

/**
 * The execution of the flow and, only at limit, the wait of its orders, with the reason of a refusal of the API beside
 * each (R1.5.7, ADR esecuzione-a-limite-nella-dashboard).
 */
export const ExecutionFields = () => {
  const {
    register,
    control,
    formState: { errors },
  } = useFormContext<FlowFormValues>();
  const mode = useWatch({ control, name: 'execution.mode' });
  return (
    <>
      <SelectField
        id="flow-execution"
        label="Esecuzione"
        info={FLOW_FIELD_INFO.execution}
        placeholder="Scegli l'esecuzione"
        choices={EXECUTION_CHOICES}
        error={errors.execution?.mode}
        {...register('execution.mode')}
      />
      {mode === 'limit' && (
        <InputField
          id="flow-limit-wait"
          label="Tempo di attesa (minuti)"
          info={FLOW_FIELD_INFO.limitWait}
          error={errors.execution?.limit_wait_minutes}
          inputMode="numeric"
          {...register('execution.limit_wait_minutes')}
        />
      )}
    </>
  );
};
