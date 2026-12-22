import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { Tooltip } from 'primeng/tooltip';

import { Memory } from '../../memory';
import { MemoryPanel } from './memory-panel';

function memoryTitled(title: string): Memory {
  return {
    id: title,
    type: 'text',
    title,
    raw_text: title,
    attachments: [],
    summary: null,
    link_preview: null,
    source_memory: null,
    created_at: new Date().toISOString(),
  };
}

describe('MemoryPanel paging', () => {
  let fixture: ComponentFixture<MemoryPanel>;
  let compiled: HTMLElement;
  let loadMore: ReturnType<typeof vi.fn<() => void>>;
  let retry: ReturnType<typeof vi.fn<() => void>>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [MemoryPanel] }).compileComponents();
    fixture = TestBed.createComponent(MemoryPanel);
    compiled = fixture.nativeElement as HTMLElement;
    loadMore = vi.fn<() => void>();
    retry = vi.fn<() => void>();
    fixture.componentInstance.loadMore.subscribe(loadMore);
    fixture.componentInstance.retry.subscribe(retry);
  });

  async function render(inputs: Record<string, unknown>): Promise<void> {
    for (const [name, value] of Object.entries({ memories: [], ...inputs })) {
      fixture.componentRef.setInput(name, value);
    }
    await fixture.whenStable();
  }

  function buttonLabelled(text: string): HTMLButtonElement | undefined {
    return Array.from(compiled.querySelectorAll('button')).find(
      (button) => button.textContent?.trim() === text,
    );
  }

  function statusText(): string | undefined {
    return compiled.querySelector('[role="status"]')?.textContent?.trim();
  }

  const twoOfFive = { memories: [memoryTitled('Gym at 7'), memoryTitled('Vet')], total: 5 };

  it('shows placeholders and no paging controls while the first page loads', async () => {
    await render({ isLoading: true });

    expect(compiled.querySelectorAll('p-skeleton').length).toBeGreaterThan(0);
    expect(compiled.textContent).not.toContain('Showing');
    expect(buttonLabelled('Show more')).toBeUndefined();
  });

  it('shows the empty message and no count when there are no memories', async () => {
    await render({ total: 0 });

    expect(compiled.textContent).toContain('Nothing remembered yet.');
    expect(compiled.textContent).not.toContain('Showing');
    expect(buttonLabelled('Show more')).toBeUndefined();
  });

  it('offers Try again when the first page fails and asks to retry when it is pressed', async () => {
    await render({ hasError: true });

    expect(compiled.textContent).toContain("Couldn't load your memories");
    buttonLabelled('Try again')!.click();
    expect(retry).toHaveBeenCalledOnce();
  });

  it('shows the count and a Show more button when there are more memories', async () => {
    await render(twoOfFive);

    expect(statusText()).toBe('Showing 2 of 5');
    expect(buttonLabelled('Show more')).toBeDefined();
  });

  it('asks for the next page when Show more is pressed', async () => {
    await render(twoOfFive);

    buttonLabelled('Show more')!.click();

    expect(loadMore).toHaveBeenCalledOnce();
  });

  it('shows a busy Show more that ignores presses while more is loading', async () => {
    await render({ ...twoOfFive, isLoadingMore: true });

    const button = buttonLabelled('Show more')!;
    expect(button.getAttribute('aria-busy')).toBe('true');
    expect(button.getAttribute('aria-disabled')).toBe('true');
    expect(statusText()).toBe('Loading more memories…');
    button.click();
    button.click();
    expect(loadMore).not.toHaveBeenCalled();
  });

  it('keeps the rows and offers Try again when loading more fails', async () => {
    await render({ ...twoOfFive, loadMoreError: true });

    expect(compiled.querySelector('[role="alert"]')?.textContent).toContain(
      "Couldn't load more memories.",
    );
    expect(compiled.textContent).toContain('Gym at 7');
    expect(compiled.textContent).toContain('Vet');
    buttonLabelled('Try again')!.click();
    expect(loadMore).toHaveBeenCalledOnce();
  });

  it('shows no error message when loading more has not failed', async () => {
    await render(twoOfFive);

    expect(compiled.querySelector('[role="alert"]')).toBeNull();
  });

  it('removes Show more on the last page but keeps the count', async () => {
    await render({ memories: twoOfFive.memories, total: 2 });

    expect(buttonLabelled('Show more')).toBeUndefined();
    expect(statusText()).toBe('Showing 2 of 2');
  });

  it('never shows a total smaller than the rows on screen', async () => {
    await render({ memories: twoOfFive.memories, total: 1 });

    expect(statusText()).toBe('Showing 2 of 2');
  });

  it('moves focus to the list when Show more disappears after the last page loads', async () => {
    await render(twoOfFive);
    buttonLabelled('Show more')!.focus();
    buttonLabelled('Show more')!.click();
    await render({ ...twoOfFive, isLoadingMore: true });

    await render({ ...twoOfFive, isLoadingMore: false, total: 2 });

    expect(buttonLabelled('Show more')).toBeUndefined();
    expect(document.activeElement).toBe(compiled.querySelector('ul[role="menu"]'));
  });

  it('leaves focus alone when the last page arrives without Show more being pressed', async () => {
    await render(twoOfFive);

    await render({ ...twoOfFive, total: 2 });

    expect(document.activeElement).not.toBe(compiled.querySelector('ul[role="menu"]'));
  });

  it('keeps focus on Show more while loading more', async () => {
    await render(twoOfFive);
    buttonLabelled('Show more')!.focus();
    buttonLabelled('Show more')!.click();

    await render({ ...twoOfFive, isLoadingMore: true });

    expect(document.activeElement).toBe(buttonLabelled('Show more'));
  });

  it('moves focus to Show more when Try again is pressed after a failed page', async () => {
    await render({ ...twoOfFive, loadMoreError: true });

    buttonLabelled('Try again')!.focus();
    buttonLabelled('Try again')!.click();

    expect(document.activeElement).toBe(buttonLabelled('Show more'));
  });

  it('gives each row a tooltip with the full title instead of a native title', async () => {
    const title = 'A very long title that will not fit in the narrow sidebar at all';
    await render({ memories: [memoryTitled(title)], total: 1 });

    const row = fixture.debugElement.query(By.css('.memory-panel__row'));
    expect(row.injector.get(Tooltip).getOption('tooltipLabel')).toBe(title);
    expect(row.nativeElement.hasAttribute('title')).toBe(false);
  });
});
