import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';
import { DRAFT_STATUS } from '@/types/flow-status';

const accountFlowsSchema = z.array(
  z.object({ id: z.string(), account_id: z.string().nullable(), status: z.string() }),
);

type AccountFlows = z.infer<typeof accountFlowsSchema>;

// The flows in use, which the API lists without the archived ones.
const useFlowsOfAccounts = <T>(select: (flows: AccountFlows) => T) => {
  const api = useApiClient();
  return useQuery({
    // Its own key under the flows: the list elsewhere keeps other fields of each flow, and both refresh together.
    ...pageDataQuery('flows', 'accounts'),
    queryFn: async () => readData(await api.GET('/flows'), accountFlowsSchema),
    select,
  });
};

/**
 * Whether the account has a total to show: two or more flows neither drafts nor archived (R2.2.9, ADR
 * scheda-totale-nella-pagina-del-conto). False until the flows are read.
 */
export const useHasTotal = (accountId: string): boolean =>
  useFlowsOfAccounts(
    (flows) =>
      flows.filter((flow) => flow.account_id === accountId && flow.status !== DRAFT_STATUS).length >
      1,
  ).data ?? false;

/** The account of a flow, null until read or for a flow without one. */
export const useAccountOfFlow = (flowId: string): string | null =>
  useFlowsOfAccounts((flows) => flows.find((flow) => flow.id === flowId)?.account_id ?? null)
    .data ?? null;
