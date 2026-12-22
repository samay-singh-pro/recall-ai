import { TestBed } from '@angular/core/testing';
import { Subject, of, throwError } from 'rxjs';

import { MemoriesApi } from './memories-api';
import { Memory } from './memory';
import { MemoryLibrary } from './memory-library';
import { MemoryListResponse } from './memory-list-response';

/** Memory `n`; a bigger number is older, as in a newest-first list. */
function memory(n: number): Memory {
  const day = String(30 - n).padStart(2, '0');
  return { id: `m${n}`, title: `Memory ${n}`, created_at: `2026-11-${day}T10:00:00Z` } as Memory;
}

function memories(from: number, to: number): Memory[] {
  return Array.from({ length: to - from + 1 }, (_, index) => memory(from + index));
}

function page(items: Memory[], total: number, offset = 0): MemoryListResponse {
  return { items, total, limit: 100, offset };
}

const ids = (list: Memory[]): string[] => list.map((item) => item.id);

describe('MemoryLibrary paging', () => {
  let listMemories: ReturnType<typeof vi.fn>;

  function create(first: MemoryListResponse): MemoryLibrary {
    listMemories = vi.fn().mockReturnValue(of(first));
    TestBed.configureTestingModule({
      providers: [MemoryLibrary, { provide: MemoriesApi, useValue: { listMemories } }],
    });
    return TestBed.inject(MemoryLibrary);
  }

  it('knows the total and that more can be loaded after the first page', () => {
    const library = create(page(memories(1, 3), 8));

    expect(library.total()).toBe(8);
    expect(library.hasMore()).toBe(true);
  });

  it('appends the next page, asking from the number of memories already loaded', () => {
    const library = create(page(memories(1, 3), 5));
    listMemories.mockReturnValue(of(page(memories(4, 5), 5, 3)));

    library.loadMore();

    expect(listMemories).toHaveBeenLastCalledWith(3);
    expect(ids(library.memories())).toEqual(['m1', 'm2', 'm3', 'm4', 'm5']);
    expect(library.hasMore()).toBe(false);
    expect(library.isLoadingMore()).toBe(false);
  });

  it('shows a memory once when a page repeats one already loaded', () => {
    const library = create(page(memories(1, 3), 5));
    listMemories.mockReturnValue(of(page(memories(3, 5), 5, 3)));

    library.loadMore();

    expect(ids(library.memories())).toEqual(['m1', 'm2', 'm3', 'm4', 'm5']);
  });

  it('takes the new total from the page it loads', () => {
    const library = create(page(memories(1, 3), 5));
    listMemories.mockReturnValue(of(page(memories(4, 4), 4, 3)));

    library.loadMore();

    expect(library.total()).toBe(4);
    expect(library.hasMore()).toBe(false);
  });

  it('never reports a total smaller than the memories shown', () => {
    const library = create(page(memories(1, 3), 5));
    listMemories.mockReturnValue(of(page(memories(4, 5), 2, 3)));

    library.loadMore();

    expect(library.total()).toBe(5);
  });

  it('sends one request when load more is called twice while loading', () => {
    const library = create(page(memories(1, 3), 6));
    const reply = new Subject<MemoryListResponse>();
    listMemories.mockClear();
    listMemories.mockReturnValue(reply);

    library.loadMore();
    library.loadMore();

    expect(listMemories).toHaveBeenCalledTimes(1);
    expect(library.isLoadingMore()).toBe(true);
    reply.next(page(memories(4, 6), 6, 3));
    expect(library.isLoadingMore()).toBe(false);
  });

  it('does not ask for more when everything is loaded', () => {
    const library = create(page(memories(1, 3), 3));
    listMemories.mockClear();

    library.loadMore();

    expect(listMemories).not.toHaveBeenCalled();
  });

  it('keeps the rows and flags an error when loading more fails', () => {
    const library = create(page(memories(1, 3), 6));
    listMemories.mockReturnValue(throwError(() => new Error('offline')));

    library.loadMore();

    expect(ids(library.memories())).toEqual(['m1', 'm2', 'm3']);
    expect(library.loadMoreError()).toBe(true);
    expect(library.isLoadingMore()).toBe(false);
    expect(library.hasError()).toBe(false);
  });

  it('loads the page and clears the error when loading more is tried again', () => {
    const library = create(page(memories(1, 3), 6));
    listMemories.mockReturnValue(throwError(() => new Error('offline')));
    library.loadMore();
    listMemories.mockReturnValue(of(page(memories(4, 6), 6, 3)));

    library.loadMore();

    expect(library.loadMoreError()).toBe(false);
    expect(ids(library.memories())).toHaveLength(6);
  });

  it('can retry a failed first load', () => {
    const library = create(page([], 0));
    listMemories.mockReturnValue(throwError(() => new Error('offline')));
    library.reload();
    expect(library.hasError()).toBe(true);
    listMemories.mockReturnValue(of(page(memories(1, 2), 2)));

    library.retry();

    expect(library.hasError()).toBe(false);
    expect(ids(library.memories())).toEqual(['m1', 'm2']);
  });

  it('keeps the extra pages and adds a new memory at the top on reload', () => {
    const library = create(page(memories(2, 4), 6));
    listMemories.mockReturnValue(of(page(memories(5, 6), 6, 3)));
    library.loadMore();
    listMemories.mockReturnValue(of(page([memory(1), memory(2), memory(3)], 7)));

    library.reload();

    expect(ids(library.memories())).toEqual(['m1', 'm2', 'm3', 'm4', 'm5', 'm6']);
    expect(library.total()).toBe(7);
  });

  it('removes the deleted memory on reload without dropping the other pages', () => {
    const library = create(page(memories(1, 3), 6));
    listMemories.mockReturnValue(of(page(memories(4, 6), 6, 3)));
    library.loadMore();
    // Memory 2 is gone, so page one now reaches back to memory 4.
    listMemories.mockReturnValue(of(page([memory(1), memory(3), memory(4)], 5)));

    library.reload('m2');

    expect(ids(library.memories())).toEqual(['m1', 'm3', 'm4', 'm5', 'm6']);
    expect(library.total()).toBe(5);
  });

  it('drops a loaded row that is newer than the oldest page row but no longer on the page', () => {
    const library = create(page(memories(1, 3), 6));
    listMemories.mockReturnValue(of(page(memories(4, 6), 6, 3)));
    library.loadMore();
    // Memory 2 was deleted elsewhere; the caller doesn't name it.
    listMemories.mockReturnValue(of(page([memory(1), memory(3), memory(4)], 5)));

    library.reload();

    expect(ids(library.memories())).toEqual(['m1', 'm3', 'm4', 'm5', 'm6']);
  });

  it('forgets a slow load-more reply when a reload starts', () => {
    const library = create(page(memories(1, 3), 6));
    const slow = new Subject<MemoryListResponse>();
    listMemories.mockReturnValue(slow);
    library.loadMore();
    listMemories.mockReturnValue(of(page(memories(1, 3), 6)));

    library.reload();
    slow.next(page(memories(4, 6), 6, 3));

    expect(library.isLoadingMore()).toBe(false);
    expect(ids(library.memories())).toEqual(['m1', 'm2', 'm3']);
  });
});
