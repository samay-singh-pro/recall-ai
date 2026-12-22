import { ComponentFixture, TestBed } from '@angular/core/testing';

import { Memory } from '../../memory';
import { MemoryPanel } from './memory-panel';

function memoryNumber(number: number, title = `Memory ${number}`): Memory {
  return {
    id: `m${number}`,
    type: 'text',
    title,
    raw_text: title,
    attachments: [],
    summary: null,
    link_preview: null,
    source_memory: null,
    // Older as the number grows, like the list from the backend.
    created_at: new Date(Date.UTC(2026, 0, 1) - number * 60_000).toISOString(),
  };
}

function memoriesFrom(first: number, count: number): Memory[] {
  return Array.from({ length: count }, (_, index) => memoryNumber(first + index));
}

describe('MemoryPanel paging', () => {
  let fixture: ComponentFixture<MemoryPanel>;
  let compiled: HTMLElement;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [MemoryPanel] }).compileComponents();
    fixture = TestBed.createComponent(MemoryPanel);
    compiled = fixture.nativeElement as HTMLElement;
  });

  async function render(inputs: Record<string, unknown>): Promise<void> {
    for (const [name, value] of Object.entries({ memories: [], ...inputs })) {
      fixture.componentRef.setInput(name, value);
    }
    await fixture.whenStable();
  }

  function button(label: string): HTMLButtonElement | undefined {
    return Array.from(compiled.querySelectorAll('button')).find((candidate) =>
      candidate.textContent?.includes(label),
    );
  }

  it('shows placeholders and no footer while the first page loads', async () => {
    await render({ isLoading: true });

    expect(compiled.querySelector('p-skeleton')).not.toBeNull();
    expect(compiled.textContent).not.toContain('Showing');
    expect(button('Show more')).toBeUndefined();
  });

  it('shows the empty message and no footer when there are no memories', async () => {
    await render({ memories: [], total: 0 });

    expect(compiled.textContent).toContain('Nothing remembered yet.');
    expect(compiled.textContent).not.toContain('Showing');
    expect(button('Show more')).toBeUndefined();
  });

  it('offers Try again when the first page fails, and asks the library to retry', async () => {
    let retries = 0;
    fixture.componentInstance.retry.subscribe(() => retries++);
    await render({ hasError: true });

    expect(compiled.textContent).toContain("Couldn't load your memories.");
    button('Try again')!.click();

    expect(retries).toBe(1);
  });

  it('says where the user is and offers Show more when more is available', async () => {
    await render({ memories: memoriesFrom(1, 100), total: 250, hasMore: true });

    expect(compiled.textContent).toContain('Showing 100 of 250');
    expect(button('Show more')).toBeDefined();
    expect(button('Show more')!.disabled).toBe(false);
  });

  it('asks for the next page when Show more is pressed', async () => {
    let requests = 0;
    fixture.componentInstance.loadMore.subscribe(() => requests++);
    await render({ memories: memoriesFrom(1, 100), total: 250, hasMore: true });

    button('Show more')!.click();

    expect(requests).toBe(1);
  });

  it('makes Show more busy and unpressable, and announces the loading, while more loads', async () => {
    let requests = 0;
    fixture.componentInstance.loadMore.subscribe(() => requests++);
    await render({
      memories: memoriesFrom(1, 100),
      total: 250,
      hasMore: true,
      isLoadingMore: true,
    });

    const show = button('Show more')!;
    show.click();

    expect(show.disabled).toBe(true);
    expect(compiled.querySelector('p-button[aria-busy="true"]')).not.toBeNull();
    expect(requests).toBe(0);
    const status = compiled.querySelector('[role="status"]')!;
    expect(status.getAttribute('aria-live')).toBe('polite');
    expect(status.textContent).toContain('Loading more memories…');
  });

  it('removes Show more on the last page but keeps the count', async () => {
    await render({ memories: memoriesFrom(1, 250), total: 250, hasMore: false });

    expect(compiled.textContent).toContain('Showing 250 of 250');
    expect(button('Show more')).toBeUndefined();
  });

  it('keeps the rows and shows an alert with Try again when loading more fails', async () => {
    let requests = 0;
    fixture.componentInstance.loadMore.subscribe(() => requests++);
    await render({
      memories: memoriesFrom(1, 100),
      total: 250,
      hasMore: true,
      hasLoadMoreError: true,
    });

    expect(compiled.querySelectorAll('.memory-panel__row')).toHaveLength(100);
    expect(compiled.querySelector('[role="alert"]')?.textContent).toContain(
      "Couldn't load more memories.",
    );
    button('Try again')!.click();

    expect(requests).toBe(1);
  });

  it('hides the load-more message when there is no error', async () => {
    await render({ memories: memoriesFrom(1, 100), total: 250, hasMore: true });

    expect(compiled.textContent).not.toContain("Couldn't load more memories.");
    expect(button('Try again')).toBeUndefined();
  });

  it('keeps a long title on one line with the full title as a tooltip', async () => {
    const title = 'A very long title '.repeat(20).trim();
    await render({ memories: [memoryNumber(1, title)], total: 1 });

    const row = compiled.querySelector<HTMLElement>('.memory-panel__row')!;
    expect(row.getAttribute('title')).toBe(title);
    expect(row.querySelector('.memory-panel__row-title')?.textContent?.trim()).toBe(title);
  });

  it('moves focus to the first new row after more memories arrive', async () => {
    await render({ memories: memoriesFrom(1, 100), total: 250, hasMore: true });
    button('Show more')!.click();

    await render({ memories: memoriesFrom(1, 200), total: 250, hasMore: true });
    fixture.detectChanges();
    await fixture.whenStable();

    expect(document.activeElement?.getAttribute('data-memory-id')).toBe('m101');
  });

  it('leaves focus alone when rows change without Show more being pressed', async () => {
    await render({ memories: memoriesFrom(1, 100), total: 250, hasMore: true });

    await render({ memories: memoriesFrom(1, 99), total: 249, hasMore: true });

    expect(document.activeElement?.hasAttribute('data-memory-id')).toBe(false);
  });
});
