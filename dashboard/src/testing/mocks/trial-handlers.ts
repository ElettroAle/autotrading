import { http, HttpResponse } from 'msw';

import { periodAdmits } from './flow-statistics';
import type { FakeUser } from './platform';
import { problem, withUser } from './responses';
import {
  fakeTrials,
  listedTrialOf,
  trialAnswerOf,
  trialCyclesOf,
  trialDetailOf,
  type FakeTrial,
  type FakeTrialRequest,
} from './trials';

const NOT_CLASSIC = 'la prova vale solo per le strategie classiche';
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

// The flow a trial is asked of, refused as the API does for one without a classic strategy (R4.2.1).
const withTriableFlow = (
  request: Request,
  flowId: string,
  respond: (user: FakeUser, flow: FakeUser['flows'][number], body: FakeTrialRequest) => Response,
): Promise<Response> =>
  withUser(request, async (user) => {
    const body = (await request.json()) as FakeTrialRequest;
    const flow = user.flows.find((each) => each.id === flowId);
    if (flow === undefined) {
      return problem(404, 'Not Found', 'flusso non trovato');
    }
    if (flow.classicStrategy === null && body.classic_strategy === undefined) {
      return problem(400, 'Bad Request', NOT_CLASSIC);
    }
    return respond(user, flow, body);
  });

const cyclesOf = (body: FakeTrialRequest, cycleMinutes: number): number =>
  Math.ceil((Date.parse(body.until) - Date.parse(body.since)) / (cycleMinutes * 60_000));

export const trialHandlers = [
  http.post('*/flows/:flowId/trials/estimate', ({ request, params }) =>
    withTriableFlow(request, String(params.flowId), (_, flow, body) =>
      HttpResponse.json({
        cycles: cyclesOf(body, flow.cycleMinutes),
        model_cost_usd: '0',
        capital: body.capital ?? String(flow.allocatedCapital),
        slippage_percent: body.slippage_percent ?? DEFAULT_SLIPPAGE,
      }),
    ),
  ),
  http.post('*/flows/:flowId/trials', ({ request, params }) =>
    withTriableFlow(request, String(params.flowId), (user, flow, body) => {
      const trial = fakeTrials.add(user.account, flow, {
        status: 'in coda',
        cyclesTotal: cyclesOf(body, flow.cycleMinutes),
        request: body,
      });
      return HttpResponse.json(trialAnswerOf(trial), { status: 201 });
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
