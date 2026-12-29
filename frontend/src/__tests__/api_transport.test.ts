import { describe, it, expect, vi, afterEach } from 'vitest';
import {
  LaraApiError,
  isLaraApiError,
  isAuthError,
  isPolicyDenied,
  isNotFoundError,
  isConflictError,
  isValidationError,
  isSandboxUnavailable,
} from '../api/errors';
import { httpFetch } from '../api/transport'
import { get } from '../api/runtime'
import type { Task, Highway } from '../api/domain'
import { route } from '../test/runtime'

describe('LARA API Errors & Predicates', () => {
  it('constructs LaraApiError with all attributes', () => {
    const err = new LaraApiError(
      'Access Denied: Separation of Duties violation',
      403,
      'SEPARATION_OF_DUTIES_VIOLATION',
      'req_123',
      'trc_456',
      { attempted_action: 'approve_task' }
    );

    expect(err).toBeInstanceOf(Error);
    expect(err).toBeInstanceOf(LaraApiError);
    expect(isLaraApiError(err)).toBe(true);
    expect(err.statusCode).toBe(403);
    expect(err.code).toBe('SEPARATION_OF_DUTIES_VIOLATION');
    expect(err.requestId).toBe('req_123');
    expect(err.traceId).toBe('trc_456');
    expect(err.details).toEqual({ attempted_action: 'approve_task' });
  });

  it('correctly classifies error predicates', () => {
    const authErr = new LaraApiError('Unauthorized', 401, 'UNAUTHENTICATED');
    expect(isAuthError(authErr)).toBe(true);
    expect(isPolicyDenied(authErr)).toBe(false);

    const forbiddenErr = new LaraApiError('Forbidden', 403, 'POLICY_DENIED');
    expect(isPolicyDenied(forbiddenErr)).toBe(true);
    expect(isAuthError(forbiddenErr)).toBe(false);

    const notFoundErr = new LaraApiError('Task not found', 404, 'NOT_FOUND');
    expect(isNotFoundError(notFoundErr)).toBe(true);

    const conflictErr = new LaraApiError('Conflict', 409, 'CONFLICT');
    expect(isConflictError(conflictErr)).toBe(true);

    const validationErr = new LaraApiError('Validation', 422, 'VALIDATION_ERROR');
    expect(isValidationError(validationErr)).toBe(true);

    const sandboxErr = new LaraApiError('Sandbox Down', 503, 'SANDBOX_UNAVAILABLE');
    expect(isSandboxUnavailable(sandboxErr)).toBe(true);

    expect(isLaraApiError(new Error('plain error'))).toBe(false);
  });
});

describe('LARA HTTP transport', () => {
  afterEach(() => vi.restoreAllMocks())
  it('preserves authoritative route and task projections without client-side reconstruction', async ()=>{
    const resolved=route()
    const redacted={task_id:'tsk_1',redacted:true,result:null,route:null,attachments:[]}
    vi.spyOn(globalThis,'fetch').mockResolvedValueOnce(Response.json(resolved)).mockResolvedValueOnce(Response.json(redacted))
    expect(await get<Highway>('/graph/routes/resolve?task_id=tsk_1')).toEqual(resolved)
    expect(await get<Task>('/tasks/tsk_1')).toEqual(redacted)
  })
  it('reports a malformed response instead of returning a fixture',async()=>{
    vi.spyOn(globalThis,'fetch').mockResolvedValueOnce(new Response('unavailable'))
    await expect(httpFetch('/tasks')).rejects.toMatchObject({code:'RESPONSE_PARSE_ERROR'})
  })

  it('handles 204 No Content as null', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(null, { status: 204, statusText: 'No Content' })
    );

    const result = await httpFetch<void>('/auth/logout', { method: 'POST' });
    expect(result).toBeNull();
  });

  it('parses standardized backend error envelopes', async () => {
    const errorPayload = {
      error: {
        code: 'SEPARATION_OF_DUTIES_VIOLATION',
        message: 'Requester cannot approve their own action item',
        request_id: 'req_test_01',
        trace_id: 'trc_test_01',
        details: { requester_id: 'usr_operator_01' },
      },
    };

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(errorPayload), {
        status: 403,
        statusText: 'Forbidden',
        headers: { 'Content-Type': 'application/json' },
      })
    );

    try {
      await httpFetch('/approvals/appr_123/decision', { method: 'POST' });
      expect.fail('Expected httpFetch to throw LaraApiError');
    } catch (e) {
      expect(isLaraApiError(e)).toBe(true);
      const apiErr = e as LaraApiError;
      expect(apiErr.statusCode).toBe(403);
      expect(apiErr.code).toBe('SEPARATION_OF_DUTIES_VIOLATION');
      expect(apiErr.message).toBe('Requester cannot approve their own action item');
      expect(apiErr.requestId).toBe('req_test_01');
      expect(apiErr.traceId).toBe('trc_test_01');
      expect(apiErr.details).toEqual({ requester_id: 'usr_operator_01' });
    }
  });

  it('handles network failure with NETWORK_ERROR code', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('Connection refused'));

    await expect(httpFetch('/health')).rejects.toThrow(/Network error/);
  });
});
