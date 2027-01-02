import type { UseFormReturn } from 'react-hook-form';

import { FORM_CONTROL, FormField } from '@/components/ui/form/form-field';
import { useModelCatalog } from '@/hooks/use-model-catalog';

import type { TrialFormValues } from '../utils/trial-form';

import { TrialAssetsField, TrialChangesSection } from './trial-changes-section';

const INFO = {
  model: 'Il modello IA che decide nella prova; il flusso vero resta col suo.',
  instructions: 'Le istruzioni date al modello, solo per la prova.',
};

type AgentChangesFieldsProps = { readonly form: UseFormReturn<TrialFormValues> };

/** The closed section that changes, only for the trial, how a flow decides with the agent. */
export const AgentChangesFields = ({ form: { register, control } }: AgentChangesFieldsProps) => {
  const catalog = useModelCatalog();
  return (
    <TrialChangesSection title="Cambia modello, istruzioni o asset solo per la prova">
      {catalog.data !== undefined && (
        <FormField id="trial-model" label="Modello" info={INFO.model} error={undefined}>
          {(field) => (
            <select {...field} className={FORM_CONTROL} {...register('model')}>
              {catalog.data.models.map((model) => (
                <option key={model.name} value={model.name}>
                  {model.name}
                </option>
              ))}
            </select>
          )}
        </FormField>
      )}
      <FormField
        id="trial-instructions"
        label="Istruzioni"
        info={INFO.instructions}
        error={undefined}
      >
        {(field) => (
          <textarea {...field} rows={4} className={FORM_CONTROL} {...register('instructions')} />
        )}
      </FormField>
      <TrialAssetsField control={control} />
    </TrialChangesSection>
  );
};
