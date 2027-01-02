import { http, HttpResponse } from 'msw';

import { periodAdmits } from './flow-statistics';
import type { FakeUser } from './platform';
import { problem, withUser } from './responses';
import {
  cutoffNoticeOf,
  FAKE_CALL_USD,
  fakeTrials,
  listedTrialOf,
  trialAnswerOf,
  trialCyclesOf,
  trialDetailOf,
  type FakeTrial,
  type FakeTrialRequest,
} from './trials';

const NO_KEY = 'manca la chiave del fornitore del modello';
const DEFAULT_SLIPPAGE = '0.1';

const notFound = () => problem(404, 'Not Found', 'prova non trovata');

const withTrial = (
  request: Request,
  id: string,
  respond: (trial: FakeTrial) => Response,
): Promise<Response> =>
  withUser(request, (user) => {
    const trial = fakeTrials.find(user.account, id);
    return trial === undefined ? notFound() : respond(trial);
  });

type Asked = {
  readonly user: FakeUser;
  readonly flow: FakeUser['flows'][number];
  readonly body: FakeTrialRequest;
  /** The model that decides, null for a classic strategy. */
  readonly model: string | null;
};

// The flow a trial is asked of: one that decides with a model needs the key of its provider (R4.2.1).
const withTriableFlow = (
  request: Request,
  flowId: string,
  respond: (asked: Asked) => Response,
): Promise<Response> =>
  withUser(request, async (user) => {
    const body = (await request.json()) as FakeTrialRequest;
    const flow = user.flows.find((each) => each.id === flowId);
    if (flow === undefined) {
      return problem(404, 'Not Found', 'flusso non trovato');
    }
    const model = flow.classicStrategy === null ? (body.model ?? flow.model) : null;
    const provider = model?.split('/')[0];
    if (model !== null && !user.providerKeys.some((key) => key.provider === provider)) {
      return problem(400, 'Bad Request', NO_KEY);
    }
    return respond({ user, flow, body, model });
  });

const cyclesOf = (body: FakeTrialRequest, cycleMinutes: number): number =>
  Math.ceil((Date.parse(body.until) - Date.parse(body.since)) / (cycleMinutes * 60_000));

const estimateOf = ({ user, flow, body, model }: Asked) => {
  const cycles = cyclesOf(body, flow.cycleMinutes);
  const { cutoff, origin } =
    model === null ? { cutoff: null, origin: null } : fakeTrials.cutoffOf(user.account, model);
  return {
    cycles,
    model,
    model_calls: model === null ? 0 : cycles,
    model_cost_usd: model === null ? '0' : String(Number((cycles * FAKE_CALL_USD).toFixed(6))),
    cost_basis: model === null ? null : 'prezzi del catalogo per una richiesta tipica',
    model_cutoff: cutoff,
    cutoff_origin: origin,
    ...cutoffNoticeOf(model, cutoff, body.since),
    capital: body.capital ?? String(flow.allocatedCapital),
    slippage_percent: body.slippage_percent ?? DEFAULT_SLIPPAGE,
  };
};

export const trialHandlers = [
  http.post('*/flows/:flowId/trials/estimate', ({ request, params }) =>
    withTriableFlow(request, String(params.flowId), (asked) =>
      HttpResponse.json(estimateOf(asked)),
    ),
  ),
  http.post('*/flows/:flowId/trials', ({ request, params }) =>
    withTriableFlow(request, String(params.flowId), ({ user, flow, body, model }) => {
      const trial = fakeTrials.add(user.account, flow, {
        status: 'in coda',
        cyclesTotal: cyclesOf(body, flow.cycleMinutes),
        request: body,
        model,
        cutoff: model === null ? null : fakeTrials.cutoffOf(user.account, model).cutoff,
      });
      return HttpResponse.json(trialAnswerOf(trial), { status: 201 });
    }),
  ),
  http.put('*/model-cutoffs', ({ request }) =>
    withUser(request, async (user) => {
      const body = (await request.json()) as { model: string; cutoff: string | null };
      fakeTrials.declare(user.account, body.model, body.cutoff);
      return new HttpResponse(null, { status: 204 });
    }),
  ),
  http.get('*/trials', ({ request }) =>
    withUser(request, (user) => HttpResponse.json(fakeTrials.of(user.account).map(listedTrialOf))),
  ),
  http.get('*/trials/:trialId', ({ request, params }) =>
    withTrial(request, String(params.trialId), (trial) => {
      const admits = periodAdmits(new URL(request.url).searchParams);
      return HttpResponse.json(trialDetailOf(trial, admits));
    }),
  ),
  http.get('*/trials/:trialId/cycles', ({ request, params }) =>
    withTrial(request, String(params.trialId), (trial) => HttpResponse.json(trialCyclesOf(trial))),
  ),
  http.post('*/trials/:trialId/cancel', ({ request, params }) =>
    withTrial(request, String(params.trialId), (trial) => {
      if (trial.status !== 'in coda' && trial.status !== 'in esecuzione') {
        return problem(409, 'Conflict', `la prova è ${trial.status}`);
      }
      trial.status = 'annullata';
      return HttpResponse.json(trialAnswerOf(trial));
    }),
  ),
  http.delete('*/trials/:trialId', ({ request, params }) =>
    withTrial(request, String(params.trialId), (trial) => {
      fakeTrials.remove(trial.id);
      return new HttpResponse(null, { status: 204 });
    }),
  ),
];
