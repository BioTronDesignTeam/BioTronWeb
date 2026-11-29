import { act, cleanup, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useSession } from './session';
import { SessionProvider } from './SessionProvider';

const base = 'https://exogui.example.test/api';
const operator = {
  github_id: 42,
  login: 'member',
  name: 'Member',
  avatar_url: '',
  is_owner: false,
};
function renderSession() {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <SessionProvider authUrl={base} appId="exo-gui" permissions={['live', 'commands']}>
      {children}
    </SessionProvider>
  );
  return renderHook(() => useSession(), { wrapper });
}
async function settle(ms = 5000) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}
function answer(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}
beforeEach(() => {
  vi.useFakeTimers();
  window.history.replaceState(null, '', '/');
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('per-app sessions', () => {
  it('uses one app-local status request and only explicitly allowed permissions', async () => {
    const fetch = vi.fn(async () =>
      answer({ operator, permissions: { live: true, commands: false } }),
    );
    vi.stubGlobal('fetch', fetch);
    const { result } = renderSession();
    expect(result.current.status).toBe('loading');
    await settle();
    expect(result.current.status).toBe('authed');
    expect(result.current.can('live')).toBe(true);
    expect(result.current.can('commands')).toBe(false);
    expect(result.current.can('unknown')).toBe(false);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch).toHaveBeenCalledWith(
      `${base}/v1/auth/status`,
      expect.objectContaining({ credentials: 'include' }),
    );
  });
  it('shows sign-in when the backend has no session', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => answer({ permissions: { live: false } })),
    );
    const { result } = renderSession();
    await settle();
    expect(result.current.status).toBe('anon');
    expect(result.current.operator).toBeNull();
  });
  it('keeps an unavailable GitHub distinct from a refused session', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => answer({}, 503)),
    );
    const { result } = renderSession();
    await settle();
    expect(result.current.status).toBe('unavailable');
    expect(result.current.can('commands')).toBe(false);
  });
  it('notices revocation on refresh', async () => {
    const fetch = vi.fn(async () => answer({ operator, permissions: { live: true } }));
    vi.stubGlobal('fetch', fetch);
    const { result } = renderSession();
    await settle();
    fetch.mockImplementation(async () => answer({}, 401));
    await act(async () => {
      await result.current.refresh();
    });
    expect(result.current.status).toBe('anon');
    expect(result.current.can('live')).toBe(false);
    expect(result.current.notice).toBe('expired');
  });
  it('signs out only this app and sends the CSRF header', async () => {
    const fetch = vi.fn(async () => answer({ operator, permissions: { live: true } }));
    vi.stubGlobal('fetch', fetch);
    const { result } = renderSession();
    await settle();
    fetch.mockImplementation(async () => new Response(null, { status: 204 }));
    await act(async () => {
      await result.current.logout();
    });
    expect(result.current.status).toBe('anon');
    expect(fetch).toHaveBeenLastCalledWith(
      `${base}/auth/logout`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
      }),
    );
  });
});
