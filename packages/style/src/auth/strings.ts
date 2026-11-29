/**
 * Every user-facing word about signing in, roles, and permissions, in one
 * place. The glossary behind it is in AGENTS.md ("Wording"): "Sign in" and
 * "Sign out", never "log in"; the roles Superuser, Manager, Member, and Guest;
 * "permission" for the thing, "grant" and "revoke" for the actions; the
 * "Daily guest key"; and "Ask an organization owner." as the one line about who to ask.
 */
export const authStrings = {
  signIn: 'Sign in',
  signInWithGitHub: 'Sign in with GitHub',
  signOut: 'Sign out',
  signOutFailed: 'Sign out failed. Try again.',
  signOutEverywhere: 'Sign out everywhere',
  signOutEverywhereFailed: 'Sign out everywhere failed. Try again.',
  signOutMember: 'Sign out of all devices',
  signOutMemberTitle: (who: string) => `Sign ${who} out of all devices?`,
  signOutMemberDetail:
    'Every session they hold ends at their next request, on every device. They stay a member and can sign in again.',
  signOutMemberDone: (name: string) => `${name} is signed out of every device.`,
  signOutMemberFailed: 'Sign out of all devices failed. Try again.',
  lastSignIn: 'Last sign-in',
  loading: 'Loading…',
  askAManager: 'Ask an organization owner.',

  denied: 'Access denied. Your GitHub organization role does not permit this application.',
  banned: 'Your account has been banned. Ask an organization owner.',
  expired: 'Your session has expired. Sign in again.',

  accessDenied: 'Access denied',
  noPermission: (product: string) =>
    `You don't have permission to use ${product}. Ask an organization owner.`,
  signedInAs: (login: string) => `Signed in as @${login}`,

  unavailable: "Can't reach BioTron sign-in right now. Retrying…",
  unavailableShort: 'Sign-in unavailable',
  retry: 'Try again',

  forbidden: "You don't have permission to do that. Ask an organization owner.",
  serviceUnavailable: "Can't reach BioTron sign-in right now. Try again in a moment.",

  guestKeyLabel: 'Daily guest key',
  guestKeyPlaceholder: 'XXXX-XXXX-XXXX',
  guestSubmit: 'Continue as guest',
  guestSubmitting: 'Checking…',
  guestInvalid: 'Invalid or expired key.',

  fallbackName: 'BioTron member',
  fallbackDetail: 'Signed in',
  userMenu: 'User menu',
  dismiss: 'Dismiss',
} as const;

export type Role = 'Owner' | 'Member';

type RoleFlags = { is_owner?: boolean };

/** The one role a person holds, highest first. "Staff" is a code word only. */
export function roleOf(person: RoleFlags): Role {
  return person.is_owner ? 'Owner' : 'Member';
}

/** `@login · Role`, the identity line under a name. */
export function identityLine(person: RoleFlags & { login: string }): string {
  return `@${person.login} · ${roleOf(person)}`;
}

/**
 * Backends answer a refused session with a status and a terse reason, such as
 * go/authclient's {"error":"permission required"}. None of that is meant for
 * a person. This turns a failed response into a shared sentence and keeps any
 * other, specific message the server sent.
 */
export function friendlyError(status: number, message?: string): string {
  const raw = (message ?? '').trim();
  const lowered = raw.toLowerCase();
  if (status === 401) {
    return authStrings.expired;
  }
  if (
    status === 403 &&
    ['', 'http 403', 'permission required', 'x-requested-with header required'].includes(lowered)
  ) {
    return authStrings.forbidden;
  }
  if (status === 503) {
    return authStrings.serviceUnavailable;
  }
  if (raw === '' || /^http \d{3}$/i.test(raw) || /^request failed \(\d{3}\)$/i.test(raw)) {
    return `Something went wrong (${status}). Try again.`;
  }
  return raw;
}

/** Whether a failed response means the session is gone. */
export function isSessionExpired(status: number): boolean {
  return status === 401;
}

/** The sentence for a sign-in notice (`?auth=denied|banned`, or an expired session). */
export function noticeMessage(notice: 'denied' | 'banned' | 'expired'): string {
  return authStrings[notice];
}
