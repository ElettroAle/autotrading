import { useState } from 'react';
import { useFormContext, useWatch } from 'react-hook-form';

import { CommandButton } from '@/components/ui/command-button';
import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { ErrorMessage } from '@/components/ui/error-message';
import { InputField } from '@/components/ui/form/input-field';
import { SelectField, type SelectOption } from '@/components/ui/form/select-field';
import { formatRoundedAmount } from '@/utils/format-amount';

import {
  useAssetUniversePreview,
  type UniverseEntry,
  type UniversePreviewRequest,
} from '../api/get-asset-universe-preview';
import { FLOW_FIELD_INFO } from '../utils/field-info';
import type { AssetUniverseValues, FlowFormValues } from '../utils/flow-form';

// The assets of the flow: the list chosen by the user, as today, or the automatic universe by volume (R7.2.4).
const ASSET_CHOICES: readonly SelectOption[] = [
  { value: 'list', label: 'Lista' },
  { value: 'universe', label: 'Universo automatico' },
];

const COLUMNS: DataTableColumn<UniverseEntry>[] = [
  { header: 'Posto', cell: (entry) => entry.rank },
  { header: 'Asset', cell: (entry) => entry.asset },
  { header: 'Volume', cell: (entry) => formatRoundedAmount(entry.volume) },
  { header: 'Età (giorni)', cell: (entry) => entry.age_days },
];

const wholeOrNothing = (text: string): number | undefined =>
  text.trim() === '' ? undefined : Number(text.trim());

const previewOf = (
  accountId: string,
  universe: AssetUniverseValues,
  flowId: string | undefined,
): UniversePreviewRequest => ({
  accountId,
  size: wholeOrNothing(universe.size),
  volumeDays: wholeOrNothing(universe.volume_days),
  minimumAgeDays: wholeOrNothing(universe.minimum_age_days),
  flowId,
});

/** The list of today of the parameters typed, read when the user asks for it, with place, asset, volume and age. */
const UniverseToday = ({ flowId }: { flowId: string | undefined }) => {
  const { control } = useFormContext<FlowFormValues>();
  const [accountId, universe] = useWatch({ control, name: ['account_id', 'asset_universe'] });
  const [asked, setAsked] = useState<UniversePreviewRequest | undefined>();
  const preview = useAssetUniversePreview(asked);
  return (
    <div className="space-y-2">
      <CommandButton
        tone="secondary"
        disabled={accountId === ''}
        onClick={() => {
          setAsked(previewOf(accountId, universe, flowId));
        }}
      >
        Mostra la lista di oggi
      </CommandButton>
      {preview.error !== null && <ErrorMessage error={preview.error} />}
      {preview.data !== undefined && (
        <DataTable
          label="Lista di oggi"
          columns={COLUMNS}
          rows={preview.data}
          rowKey={(entry) => entry.asset}
          empty="Nessun asset con questi parametri"
        />
      )}
    </div>
  );
};

/**
 * The choice of the assets between the list and the automatic universe and, only with the universe, its three
 * parameters and the list of today, with the reason of a refusal of the API beside each (R7.2.4, ADR
 * universo-automatico-degli-asset-per-volume).
 */
export const AssetUniverseFields = ({ flowId }: { flowId?: string }) => {
  const {
    register,
    control,
    formState: { errors },
  } = useFormContext<FlowFormValues>();
  const mode = useWatch({ control, name: 'asset_universe.mode' });
  return (
    <>
      <SelectField
        id="flow-asset-choice"
        label="Scelta degli asset"
        info={FLOW_FIELD_INFO.assetChoice}
        placeholder="Scegli come scegliere gli asset"
        choices={ASSET_CHOICES}
        error={errors.asset_universe?.mode}
        {...register('asset_universe.mode')}
      />
      {mode === 'universe' && (
        <>
          <InputField
            id="flow-universe-size"
            label="Numero di asset"
            info={FLOW_FIELD_INFO.universeSize}
            error={errors.asset_universe?.size}
            inputMode="numeric"
            {...register('asset_universe.size')}
          />
          <InputField
            id="flow-universe-volume-days"
            label="Giorni di volume"
            info={FLOW_FIELD_INFO.universeVolumeDays}
            error={errors.asset_universe?.volume_days}
            inputMode="numeric"
            {...register('asset_universe.volume_days')}
          />
          <InputField
            id="flow-universe-minimum-age"
            label="Età minima (giorni)"
            info={FLOW_FIELD_INFO.universeMinimumAge}
            error={errors.asset_universe?.minimum_age_days}
            inputMode="numeric"
            {...register('asset_universe.minimum_age_days')}
          />
          <UniverseToday flowId={flowId} />
        </>
      )}
    </>
  );
};
