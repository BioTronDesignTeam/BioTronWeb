// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AutomationsPanel } from './AutomationsPanel';
import type { Scope } from '../types';

afterEach(cleanup);

it('submits an announcement with valid API scheduling windows', async () => {
  const onCreate = vi.fn().mockResolvedValue(undefined);
  const scopes: Scope[] = [
    {
      id: '8f1a0c62-1f1e-4a1d-9c4f-5b2f0f4d1234',
      kind: 'TEAM',
      name: 'Team',
      slug: 'team',
      path: 'Team',
      slug_path: 'team',
      status: 'ACTIVE',
      child_count: 0,
      event_count: 0,
    },
  ];
  render(
    <AutomationsPanel
      automations={[]}
      scopes={scopes}
      onCreate={onCreate}
      onUpdate={vi.fn()}
      onDelete={vi.fn()}
    />,
  );
  fireEvent.click(screen.getByRole('button', { name: 'New automation' }));
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Meetings' } });
  fireEvent.change(screen.getByLabelText('Channel id'), {
    target: { value: '323456789012345678' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() =>
    expect(onCreate).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: 'ANNOUNCE',
        lookback_hours: 24,
        lead_hours: 24,
        post_hour: 9,
      }),
    ),
  );
});
