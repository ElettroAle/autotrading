import { useQueries, useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient, type ApiClient } from '@/lib/api-client';
import { pageDataQuery, REFRESH_INTERVAL_MS } from '@/lib/react-query';

import {
  isOpen,
  listedTrialSchema,
  trialCycleSchema,
  trialDetailSchema,
  type Trial,
} from './trial-schemas';

export const TRIALS_QUERY_KEY = 'trials';

// A trial running moves in seconds: its progress is reread sooner than the rest of the dashboard.
const PROGRESS_INTERVAL_MS = 3000;
export const CYCLES_PER_PAGE = 50;

const intervalFor = (trials: readonly Trial[]): number =>
  trials.some(isOpen) ? PROGRESS_INTERVAL_MS : REFRESH_INTERVAL_MS;

export const useTrials = () => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery(TRIALS_QUERY_KEY),
    queryFn: async () => readData(await api.GET('/trials'), z.array(listedTrialSchema)),
    refetchInterval: (query) => intervalFor(query.state.data ?? []),
  });
};

const detailQuery = (api: ApiClient, trialId: string) => ({
  ...pageDataQuery(TRIALS_QUERY_KEY, trialId),
  queryFn: async () =>
    readData(
      await api.GET('/trials/{trial_id}', { params: { path: { trial_id: trialId } } }),
      trialDetailSchema,
    ),
});

export const useTrial = (trialId: string) => {
  const api = useApiClient();
  return useQuery({
    ...detailQuery(api, trialId),
    refetchInterval: (query) =>
      intervalFor(query.state.data === undefined ? [] : [query.state.data.trial]),
  });
};

export const useTrialDetails = (trialIds: readonly string[]) => {
  const api = useApiClient();
  return useQueries({ queries: trialIds.map((trialId) => detailQuery(api, trialId)) });
};

export const useTrialCycles = (trialId: string, page: number) => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery(TRIALS_QUERY_KEY, trialId, 'cycles', page),
    queryFn: async () =>
      readData(
        await api.GET('/trials/{trial_id}/cycles', {
          params: { path: { trial_id: trialId }, query: { page } },
        }),
        z.array(trialCycleSchema),
      ),
  });
};
