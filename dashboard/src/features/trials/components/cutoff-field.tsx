import { useState } from 'react';

import { Card } from '@/components/ui/card';
import { CommandButton } from '@/components/ui/command-button';
import { ErrorMessage } from '@/components/ui/error-message';
import { FORM_CONTROL, FormField } from '@/components/ui/form/form-field';

import { useSetModelCutoff, type TrialEstimate } from '../api/run-trial-commands';

const INFO =
  'La data fino a cui il modello ha imparato. Il catalogo non la dichiara: se la conosci, indicala e le prove di periodi precedenti saranno marcate.';

const DeclaredCutoff = ({ model, cutoff }: { readonly model: string; readonly cutoff: string }) => {
  const [day, setDay] = useState(cutoff);
  const declare = useSetModelCutoff();
  return (
    <Card>
      <FormField id="trial-cutoff" label="Data di cutoff del modello" info={INFO} error={undefined}>
        {(field) => (
          <input
            {...field}
            type="date"
            className={FORM_CONTROL}
            value={day}
            onChange={(event) => setDay(event.target.value)}
          />
        )}
      </FormField>
      <CommandButton
        tone="secondary"
        disabled={day === cutoff || declare.isPending}
        onClick={() => declare.mutate({ model, cutoff: day === '' ? null : day })}
      >
        Salva la data
      </CommandButton>
      {declare.error !== null && <ErrorMessage error={declare.error} prefix="Data non salvata" />}
    </Card>
  );
};

/** The cutoff the user declares for the model of the trial, where the catalog does not declare it (R4.2.5). */
export const CutoffField = ({ estimate }: { readonly estimate: TrialEstimate }) =>
  estimate.model === null || estimate.cutoff_origin === 'catalogo' ? null : (
    // Another model, or the date just saved, starts the field again.
    <DeclaredCutoff
      key={`${estimate.model}:${estimate.model_cutoff ?? ''}`}
      model={estimate.model}
      cutoff={estimate.model_cutoff ?? ''}
    />
  );
