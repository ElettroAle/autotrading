import { useMutation, useQueryClient } from '@tanstack/react-query';
import { z } from 'zod';

import { readDone, useApiClient } from '@/lib/api-client';

import { ACCOUNTS_QUERY_KEY, accountSchema } from './get-accounts';

export const marginModeInputSchema = z.object({ margin_mode: accountSchema.shape.margin_mode });

export type MarginModeInput = z.infer<typeof marginModeInputSchema>;

/** Chooses how the positions of the account are guaranteed; the API refuses it with something open (R6.3.6). */
export const useSetMarginMode = (accountId: string) => {
  const api = useApiClient();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: MarginModeInput) =>
      readDone(
        await api.PUT('/accounts/{account_id}/margin-mode', {
          params: { path: { account_id: accountId } },
          body: input,
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ACCOUNTS_QUERY_KEY }),
  });
};
