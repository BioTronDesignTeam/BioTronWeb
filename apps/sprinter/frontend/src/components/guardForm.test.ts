import { describe, expect, it } from 'vitest';
import { readGuardForm, SUBJECT_LABELS, SUBJECTS, textToIds } from './guardForm';

describe('readGuardForm', () => {
  it('refuses a guard with no role, and says how to turn the feature off', () => {
    for (const roles of ['', '  ', ', ,']) {
      expect(readGuardForm('123456789012345678', roles, '')).toEqual({
        error: 'Add at least one role id. To turn this feature off, clear its guard.',
      });
    }
  });

  it('refuses a guild id that is not digits', () => {
    expect(readGuardForm('abc', '123456789012345678', '')).toEqual({
      error: 'Guild id must be 15 to 25 digits.',
    });
  });

  it('refuses role and channel ids that are not digits', () => {
    expect(readGuardForm('123456789012345678', '223456789012345678, x', '')).toMatchObject({
      error: expect.stringContaining('Role'),
    });
    expect(
      readGuardForm('123456789012345678', '223456789012345678', '323456789012345678, y'),
    ).toMatchObject({ error: expect.stringContaining('Channel') });
  });

  it('rejects numeric IDs outside the API length range in every field', () => {
    const valid = '123456789012345678';
    for (const invalid of ['123', '1'.repeat(26)]) {
      expect(readGuardForm(invalid, valid, '')).toHaveProperty('error');
      expect(readGuardForm(valid, invalid, '')).toHaveProperty('error');
      expect(readGuardForm(valid, valid, invalid)).toHaveProperty('error');
    }
  });

  it('trims the ids and allows an empty channel list, which means any channel', () => {
    expect(
      readGuardForm(' 123456789012345678 ', ' 423456789012345678, 523456789012345678 ,', ''),
    ).toEqual({
      body: {
        guild_id: '123456789012345678',
        role_ids: ['423456789012345678', '523456789012345678'],
        channel_ids: [],
      },
    });
  });
});

describe('guard subjects', () => {
  it('include the who-has-access roster guard, with a label for every subject', () => {
    expect(SUBJECTS).toContain('who-has-access');
    for (const subject of SUBJECTS) expect(SUBJECT_LABELS[subject]).toBeTruthy();
    expect(SUBJECT_LABELS['who-has-access']).toBe('Who has access (managers only)');
  });

  it('splits a comma list and drops empty parts', () => {
    expect(textToIds('1,,2 , ')).toEqual(['1', '2']);
  });
});
