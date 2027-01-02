import { skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, readDone, useApiClient } from '@/lib/api-client';

import type { TrialRequest } from '../utils/trial-request';

import { TRIALS_QUERY_KEY } from './get-trials';
import { trialSchema } from './trial-schemas';

const estimateSchema = z.object({ cycles: z.number(), model_cost_usd: z.string() });

/** What a trial would cost, asked at every change of the request; it starts nothing (R4.2.1). */
export const useTrialEstimate = (flowId: string, request: TrialRequest | undefined) => {
  const api = useApiClient();
  return useQuery({
    queryKey: ['trial-estimate', flowId, request],
    queryFn:
      request === undefined
        ? skipToken
        : async () =>
            readData(
              await api.POST('/flows/{flow_id}/trials/estimate', {
                params: { path: { flow_id: flowId } },
                body: request,
              }),
              estimateSchema,
            ),
  });
};

const useTrialsReread = () => {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: [TRIALS_QUERY_KEY] });
};

export const useStartTrial = (flowId: string) => {
  const api = useApiClient();
  const reread = useTrialsReread();
  return useMutation({
    mutationFn: async (request: TrialRequest) =>
      readData(
        await api.POST('/flows/{flow_id}/trials', {
          params: { path: { flow_id: flowId } },
          body: { ...request, confirmed: true },
        }),
        trialSchema,
      ),
    onSuccess: reread,
  });
};

export const useCancelTrial = () => {
  const api = useApiClient();
  const reread = useTrialsReread();
  return useMutation({
    mutationFn: async (trialId: string) =>
      readData(
        await api.POST('/trials/{trial_id}/cancel', { params: { path: { trial_id: trialId } } }),
        trialSchema,
      ),
    onSuccess: reread,
  });
};

export const useDeleteTrial = () => {
  const api = useApiClient();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (trialId: string) =>
      readDone(await api.DELETE('/trials/{trial_id}', { params: { path: { trial_id: trialId } } })),
    // The trial deleted is not reread: only the list and what else shows it.
    onSuccess: (_, trialId) => {
      queryClient.removeQueries({ queryKey: [TRIALS_QUERY_KEY, trialId] });
      return queryClient.invalidateQueries({ queryKey: [TRIALS_QUERY_KEY], exact: true });
    },
  });
};
