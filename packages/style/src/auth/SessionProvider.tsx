import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  SessionContext,
  readNotice,
  signInUrl,
  stripNotice,
  type SessionNotice,
  type SessionOperator,
  type SessionStatus,
  type SessionValue,
} from './session';
import { authStrings } from './strings';

// Re-check this often while the tab is open, so a guest session that ends at
// Eastern midnight, a ban, or a revoked permission shows without a reload.
const REVALIDATE_MS = 10 * 60 * 1000;
// While Auth is unreachable, try again this often.
const UNAVAILABLE_RETRY_MS = 15 * 1000;
// Focus and visibility events come in bursts; one check covers them all.
const FOCUS_THROTTLE_MS = 30 * 1000;
const ATTEMPTS = 3;
// A hung Auth (the tunnel up, the backend stuck) must not hold "Loading…" until
// the proxy gives up, three times over. A check that takes this long failed.
const CHECK_TIMEOUT_MS = 8000;

export type SessionProviderProps = {
  /** Auth's base URL, such as `https://auth.example.org`. */
  authUrl: string;
  /**
   * The app id in Auth. A guest session only counts for its own app, so leave
   * it out only on Auth's own pages, where guests are always refused.
   */
  appId?: string;
  /** Permission keys of `appId` to check after sign-in. */
  permissions?: readonly string[];
  children: ReactNode;
};

type State = {
  status: SessionStatus;
  operator: SessionOperator | null;
  permissions: Record<string, boolean>;
  notice: SessionNotice | null;
};

type Check =
  | { kind: 'authed'; operator: SessionOperator; permissions: Record<string, boolean> }
  | { kind: 'anon' }
  | { kind: 'error' };

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function checkSession(authUrl: string, permissions: readonly string[]): Promise<Check> {
  try {
    const response = await fetch(`${authUrl}/v1/auth/status`, {
      credentials: 'include',
      signal: AbortSignal.timeout(CHECK_TIMEOUT_MS),
    });
    if (response.status === 401) return { kind: 'anon' };
    if (!response.ok) return { kind: 'error' };
    const body = (await response.json()) as {
      operator?: SessionOperator;
      permissions?: Record<string, boolean>;
    };
    if (!body.operator) return { kind: 'anon' };
    if (
      typeof body.operator.github_id !== 'number' ||
      typeof body.operator.login !== 'string' ||
      !body.permissions
    )
      return { kind: 'error' };
    const granted = Object.fromEntries(
      permissions.map((key) => [key, body.permissions?.[key] === true]),
    );
    return { kind: 'authed', operator: body.operator, permissions: granted };
  } catch {
    return { kind: 'error' };
  }
}

/**
 * One signed-in state for a BioTron tool, read from Auth directly. It retries
 * before it gives up, never drops a live session over a network blip, re-checks
 * on focus and every ten minutes, and tells an Auth outage (`unavailable`)
 * apart from being signed out.
 */
export function SessionProvider({ authUrl, permissions = [], children }: SessionProviderProps) {
  const base = authUrl.replace(/\/$/, '');
  const permissionKey = permissions.join(',');
  const [state, setState] = useState<State>(() => ({
    status: 'loading',
    operator: null,
    permissions: {},
    // Read during the first render, so the sign-in screen never paints a
    // frame without its explanation.
    notice: readNotice(),
  }));
  const generation = useRef(0);
  const lastCheck = useRef(0);

  useEffect(() => {
    stripNotice();
  }, []);

  const refresh = useCallback(async () => {
    const run = ++generation.current;
    lastCheck.current = Date.now();
    const wanted = permissionKey ? permissionKey.split(',') : [];
    for (let attempt = 0; attempt < ATTEMPTS; attempt++) {
      const result = await checkSession(base, wanted);
      // A newer check started meanwhile; it owns the state.
      if (run !== generation.current) return;
      if (result.kind === 'authed') {
        setState((prev) => ({
          status: 'authed',
          operator: result.operator,
          permissions: result.permissions,
          notice: prev.notice === 'expired' ? null : prev.notice,
        }));
        return;
      }
      if (result.kind === 'anon') {
        setState((prev) => ({
          status: 'anon',
          operator: null,
          permissions: {},
          // A session that was live a moment ago and is now refused expired.
          notice: prev.status === 'authed' ? 'expired' : prev.notice,
        }));
        return;
      }
      if (attempt < ATTEMPTS - 1) await wait(500 * (attempt + 1));
    }
    if (run !== generation.current) return;
    // Keep a live session through an outage; otherwise say Auth is down.
    setState((prev) => (prev.status === 'authed' ? prev : { ...prev, status: 'unavailable' }));
  }, [base, permissionKey]);

  useEffect(() => {
    // Checking with Auth is the external system this effect syncs with.
    // oxlint-disable-next-line react/set-state-in-effect
    void refresh();
    const revalidate = () => {
      if (document.visibilityState !== 'visible') return;
      if (Date.now() - lastCheck.current < FOCUS_THROTTLE_MS) return;
      void refresh();
    };
    document.addEventListener('visibilitychange', revalidate);
    window.addEventListener('focus', revalidate);
    const interval = window.setInterval(() => void refresh(), REVALIDATE_MS);
    return () => {
      document.removeEventListener('visibilitychange', revalidate);
      window.removeEventListener('focus', revalidate);
      window.clearInterval(interval);
    };
  }, [refresh]);

  const unavailable = state.status === 'unavailable';
  useEffect(() => {
    if (!unavailable) return;
    const retry = window.setInterval(() => void refresh(), UNAVAILABLE_RETRY_MS);
    return () => window.clearInterval(retry);
  }, [unavailable, refresh]);

  const login = useCallback(() => {
    window.location.href = signInUrl(base, window.location.origin);
  }, [base]);

  const endSession = useCallback(
    async (path: string, failed: string) => {
      let res: Response;
      try {
        res = await fetch(`${base}${path}`, {
          method: 'POST',
          credentials: 'include',
          // The custom header forces a CORS preflight that a cross-site page
          // cannot pass, and Auth requires it: together they block sign-out CSRF.
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
        });
      } catch {
        throw new Error(failed);
      }
      // 401 means the session had already ended, which is what was asked for.
      // Anything else keeps the state: the cookie may still be live.
      if (!res.ok && res.status !== 401) throw new Error(failed);
      generation.current++;
      setState({ status: 'anon', operator: null, permissions: {}, notice: null });
    },
    [base],
  );
  const logout = useCallback(
    () => endSession('/auth/logout', authStrings.signOutFailed),
    [endSession],
  );
  const dismissNotice = useCallback(() => setState((prev) => ({ ...prev, notice: null })), []);
  const expire = useCallback(() => void refresh(), [refresh]);

  const value = useMemo<SessionValue>(() => {
    const granted = state.permissions;
    return {
      status: state.status,
      operator: state.operator,
      permissions: granted,
      can: (permission) => {
        const list = typeof permission === 'string' ? [permission] : permission;
        return list.some((key) => granted[key] === true);
      },
      notice: state.notice,
      dismissNotice,
      login,
      logout,
      refresh,
      expire,
    };
  }, [state, dismissNotice, login, logout, refresh, expire]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
