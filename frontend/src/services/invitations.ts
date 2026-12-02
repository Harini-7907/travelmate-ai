/**
 * TRAVELMATE AI — Pure Domain Helpers for Trip Invitations & Join-by-Code
 *
 * Keeps invitation validation, RBAC gating, expiry formatting, error mapping,
 * and clipboard helpers deterministic and 100% unit-testable without DOM coupling.
 */

import type {
  InvitationListResponse,
  InvitationResponse,
} from '../types';

export const MIN_INVITE_CODE_LENGTH = 3;
export const MAX_INVITE_CODE_LENGTH = 64;

const ALLOWED_CODE_PATTERN = /^[A-Za-z0-9_-]+$/;

export interface InviteCodeValidationResult {
  valid: boolean;
  normalized: string;
  error?: string;
}

export interface InvitationExpiryInfo {
  label: string;
  isExpired: boolean;
}

export interface JoinErrorDisplay {
  code: string;
  title: string;
  message: string;
}

/**
 * Trim whitespace and normalize invitation code casing (e.g. " ab-7q2k " -> "AB-7Q2K").
 */
export function normalizeInviteCode(raw: string): string {
  return (raw || '').trim().toUpperCase();
}

/**
 * Validate user-entered invitation code before sending POST /api/v1/invitations/join.
 * Matches backend InvitationJoinRequest constraints (3..64 non-empty characters).
 */
export function validateInviteCodeInput(raw: string): InviteCodeValidationResult {
  const normalized = normalizeInviteCode(raw);

  if (!normalized) {
    return {
      valid: false,
      normalized,
      error: 'Please enter an invitation code (for example, AB-7Q2K).',
    };
  }

  if (normalized.length < MIN_INVITE_CODE_LENGTH) {
    return {
      valid: false,
      normalized,
      error: `Invitation code must be at least ${MIN_INVITE_CODE_LENGTH} characters.`,
    };
  }

  if (normalized.length > MAX_INVITE_CODE_LENGTH) {
    return {
      valid: false,
      normalized,
      error: `Invitation code cannot exceed ${MAX_INVITE_CODE_LENGTH} characters.`,
    };
  }

  if (!ALLOWED_CODE_PATTERN.test(normalized)) {
    return {
      valid: false,
      normalized,
      error: 'Invitation codes may only contain letters, numbers, hyphens, and underscores.',
    };
  }

  return { valid: true, normalized };
}

/**
 * Check whether the current room member is authorized to view unmasked invite codes
 * and manage invitations (create, regenerate, revoke).
 * Matches backend verify_trip_room_access(..., UserRole.LEADER).
 */
export function canManageInvitations(
  role?: string | null,
  isLeader?: boolean
): boolean {
  if (isLeader) return true;
  if (!role) return false;
  const normalized = role.trim().toLowerCase();
  return normalized === 'leader' || normalized === 'admin';
}

/**
 * Resolve the primary invitation record corresponding to the active invite code
 * (or the most recent pending invitation) so the UI can display accurate status & expiry.
 */
export function getPrimaryInvitation(
  invList: InvitationListResponse | null | undefined
): InvitationResponse | null {
  if (!invList || !Array.isArray(invList.invitations) || invList.invitations.length === 0) {
    return null;
  }

  if (invList.activeInviteCode) {
    const target = invList.activeInviteCode.toUpperCase();
    const exactMatch = invList.invitations.find(
      (inv) => inv.code && inv.code.toUpperCase() === target
    );
    if (exactMatch) return exactMatch;
  }

  const pendingMatch = invList.invitations.find((inv) => inv.status === 'pending');
  if (pendingMatch) return pendingMatch;

  return invList.invitations[0] ?? null;
}

/**
 * Format an ISO-8601 expiry timestamp into a clear, human-readable countdown label.
 */
export function formatInvitationExpiry(
  expiresAt?: string | null,
  nowMs: number = Date.now()
): InvitationExpiryInfo {
  if (!expiresAt) {
    return { label: 'No expiry set', isExpired: false };
  }

  const parsedMs = Date.parse(expiresAt);
  if (!Number.isFinite(parsedMs)) {
    return { label: `Expires ${expiresAt}`, isExpired: false };
  }

  const diffMs = parsedMs - nowMs;
  if (diffMs <= 0) {
    return { label: 'Expired', isExpired: true };
  }

  const totalMinutes = Math.floor(diffMs / 60_000);
  if (totalMinutes < 60) {
    const mins = Math.max(1, totalMinutes);
    return { label: `Expires in ${mins}m`, isExpired: false };
  }

  const totalHours = Math.floor(totalMinutes / 60);
  if (totalHours < 24) {
    return { label: `Expires in ${totalHours}h`, isExpired: false };
  }

  const days = Math.floor(totalHours / 24);
  const remHours = totalHours % 24;
  return {
    label: remHours > 0 ? `Expires in ${days}d ${remHours}h` : `Expires in ${days}d`,
    isExpired: false,
  };
}

/**
 * Map backend API errors from POST /api/v1/invitations/join to clear,
 * user-friendly titles and actionable guidance.
 */
export function mapJoinErrorMessage(err: unknown): JoinErrorDisplay {
  const apiErr = err as { status?: number; code?: string; message?: string } | null;
  const code = (apiErr?.code || 'JOIN_FAILED').toUpperCase();
  const status = apiErr?.status;
  const fallbackMessage =
    apiErr?.message ||
    (err instanceof Error ? err.message : 'Unable to join trip. Please try again.');

  switch (code) {
    case 'INVALID_INVITATION_CODE':
      return {
        code,
        title: 'Invalid Invitation Code',
        message:
          'No active Trip Room matches this code. Double-check the spelling with your Trip Leader.',
      };
    case 'INVITATION_EXPIRED':
      return {
        code,
        title: 'Invitation Expired',
        message:
          'This invitation code has expired. Ask the Trip Leader to generate a fresh code.',
      };
    case 'INVITATION_REVOKED':
      return {
        code,
        title: 'Invitation Revoked',
        message:
          'This invitation code was revoked by the Trip Leader and can no longer be used.',
      };
    case 'INVITATION_INACTIVE':
      return {
        code,
        title: 'Invitation Unavailable',
        message:
          apiErr?.message ||
          'This invitation is no longer active or has already been used.',
      };
    case 'INVITATION_EMAIL_MISMATCH':
      return {
        code,
        title: 'Email Mismatch',
        message:
          'This invitation was issued for a different email address. Sign in with the invited account.',
      };
    case 'DUPLICATE_TRIP_MEMBERSHIP':
      return {
        code,
        title: 'Already a Member',
        message:
          'You are already a participant in this Trip Room. Open it directly from your Dashboard.',
      };
    case 'PARTICIPANT_LIMIT_REACHED':
      return {
        code,
        title: 'Trip Room Full',
        message:
          apiErr?.message ||
          'This Trip Room has reached its maximum participant capacity.',
      };
    case 'TRIP_CLOSED_OR_LOCKED':
      return {
        code,
        title: 'Trip Room Locked',
        message:
          'This Trip Room is locked or finalized and is no longer accepting new participants.',
      };
    case 'TRIP_NOT_FOUND':
      return {
        code,
        title: 'Trip Not Found',
        message: 'The trip associated with this invitation code no longer exists.',
      };
    case 'AUTHENTICATION_EXPIRED':
      return {
        code,
        title: 'Session Expired',
        message: 'Your session has expired. Please sign in again before joining a trip.',
      };
    default:
      if (status === 401) {
        return {
          code: 'UNAUTHORIZED',
          title: 'Sign In Required',
          message: 'Please sign in to join a Trip Room.',
        };
      }
      if (status === 404) {
        return {
          code: 'INVALID_INVITATION_CODE',
          title: 'Invalid Invitation Code',
          message:
            'No active Trip Room matches this code. Double-check the spelling with your Trip Leader.',
        };
      }
      return {
        code,
        title: 'Could Not Join Trip',
        message: fallbackMessage,
      };
  }
}

/**
 * Copy text to clipboard using the modern Clipboard API with a safe textarea fallback.
 * Returns true on success and false if clipboard access is unavailable/denied.
 */
export async function copyTextToClipboard(
  text: string,
  clipboardOverride?: { writeText: (value: string) => Promise<void> }
): Promise<boolean> {
  if (!text) return false;

  const targetClipboard =
    clipboardOverride ??
    (typeof navigator !== 'undefined' ? navigator.clipboard : undefined);

  if (targetClipboard && typeof targetClipboard.writeText === 'function') {
    try {
      await targetClipboard.writeText(text);
      return true;
    } catch {
      // Fall through to legacy execCommand fallback when available
    }
  }

  if (typeof document !== 'undefined' && typeof document.createElement === 'function') {
    try {
      const textarea = document.createElement('textarea');
      textarea.value = text;
      textarea.setAttribute('readonly', '');
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      document.body.appendChild(textarea);
      textarea.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(textarea);
      return Boolean(ok);
    } catch {
      return false;
    }
  }

  return false;
}
