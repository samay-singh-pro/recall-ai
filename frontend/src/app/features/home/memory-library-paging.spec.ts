import { TestBed } from '@angular/core/testing';
import { Observable, Subject, of, throwError } from 'rxjs';

import { MemoriesApi } from './memories-api';
import { Memory } from './memory';
import { MemoryLibrary } from './memory-library';
import { MemoryListResponse } from './memory-list-response';

const PAGE_SIZE = 100;

/** `count` memories with ids `m<from>`, `m<from+1>`, ... */
function memories(from: number, count: number): Memory[] {
  return Array.from({ length: count }, (_, index) => {
    return { id: `m${from + index}`, title: `Memory ${from + index}` } as Memory;
  });
}

function page(items: Memory[], total: number, offset: number): MemoryListResponse {
  return { items, total, limit: PAGE_SIZE, offset };
}

function ids(list: Memory[]): string[] {
  return list.map((memory) => memory.id);
}

describe('MemoryLibrary paging', () => {
  let library: MemoryLibrary;
  let listMemories: ReturnType<typeof vi.fn>;

  /** Serve `total` memories, PAGE_SIZE per request, like the backend. */
  function serve(total: () => number, offsetsFailing: number[] = []) {
    return (offset: number): Observable<MemoryListResponse> => {
      if (offsetsFailing.includes(offset)) return throwError(() => new Error('offline'));
      const count = Math.max(0, Math.min(PAGE_SIZE, total() - offset));
      return of(page(memories(offset, count), total(), offset));
    };
  }

  function setUp(implementation: (offset: number) => Observable<MemoryListResponse>): void {
    listMemories = vi.fn(implementation);
    TestBed.configureTestingModule({
      providers: [MemoryLibrary, { provide: MemoriesApi, useValue: { listMemories } }],
    });
    library = TestBed.inject(MemoryLibrary);
  }

  it('loads the first page and says more is available', () => {
    setUp(serve(() => 250));

    expect(listMemories).toHaveBeenCalledWith(0);
    expect(library.memories()).toHaveLength(100);
    expect(library.total()).toBe(250);
    expect(library.hasMore()).toBe(true);
  });

  it('loadMore adds the next page below the rows shown', () => {
    setUp(serve(() => 250));

    library.loadMore();

    expect(listMemories).toHaveBeenLastCalledWith(100);
    expect(library.memories()).toHaveLength(200);
    expect(library.memories()[100].id).toBe('m100');
    expect(library.isLoadingMore()).toBe(false);
  });

  it('has no more once the last page is loaded', () => {
    setUp(serve(() => 250));

    library.loadMore();
    library.loadMore();

    expect(library.memories()).toHaveLength(250);
    expect(library.total()).toBe(250);
    expect(library.hasMore()).toBe(false);
  });

  it('has no more when everything fits on the first page', () => {
    setUp(serve(() => 40));

    expect(library.hasMore()).toBe(false);
  });

  it('ignores a second loadMore while one is running', () => {
    const second = new Subject<MemoryListResponse>();
    setUp((offset) => (offset === 0 ? of(page(memories(0, 100), 250, 0)) : second));

    library.loadMore();
    library.loadMore();

    expect(library.isLoadingMore()).toBe(true);
    expect(listMemories).toHaveBeenCalledTimes(2);

    second.next(page(memories(100, 100), 250, 100));
    expect(library.isLoadingMore()).toBe(false);
    expect(library.memories()).toHaveLength(200);
  });

  it('keeps the rows and asks for the same page again after a failed loadMore', () => {
    let isOffline = true;
    setUp((offset) =>
      offset === 100 && isOffline
        ? throwError(() => new Error('offline'))
        : serve(() => 250)(offset),
    );

    library.loadMore();

    expect(library.loadMoreError()).toBe(true);
    expect(library.isLoadingMore()).toBe(false);
    expect(library.hasError()).toBe(false);
    expect(library.memories()).toHaveLength(100);

    isOffline = false;
    library.loadMore();

    expect(listMemories).toHaveBeenLastCalledWith(100);
    expect(library.loadMoreError()).toBe(false);
    expect(library.memories()).toHaveLength(200);
  });

  it('retries the first page after it failed', () => {
    let isOffline = true;
    setUp((offset) =>
      isOffline ? throwError(() => new Error('offline')) : serve(() => 30)(offset),
    );
    expect(library.hasError()).toBe(true);
    expect(library.memories()).toEqual([]);

    isOffline = false;
    library.retry();

    expect(library.hasError()).toBe(false);
    expect(library.memories()).toHaveLength(30);
  });

  it('reload fetches every loaded page and keeps them, with no repeats', () => {
    setUp(serve(() => 250));
    library.loadMore();
    listMemories.mockClear();

    library.reload();

    expect(listMemories.mock.calls.map(([offset]) => offset)).toEqual([0, 100]);
    expect(library.memories()).toHaveLength(200);
    expect(new Set(ids(library.memories())).size).toBe(200);
  });

  it('after a delete, reload keeps the pages loaded and lowers the total', () => {
    let total = 250;
    setUp(serve(() => total));
    library.loadMore();

    total = 249;
    library.reload();

    expect(library.memories()).toHaveLength(200);
    expect(library.total()).toBe(249);
    expect(library.hasMore()).toBe(true);
  });

  it('after a save, reload shows the new memory once and keeps the loaded pages', () => {
    let total = 250;
    const saved = { id: 'new', title: 'Saved' } as Memory;
    let isSaved = false;
    setUp((offset) => {
      const all = isSaved ? [saved, ...memories(0, 250)] : memories(0, 250);
      return of(page(all.slice(offset, offset + PAGE_SIZE), total, offset));
    });
    library.loadMore();

    isSaved = true;
    total = 251;
    library.reload();

    expect(library.memories()).toHaveLength(200);
    expect(library.memories()[0].id).toBe('new');
    expect(new Set(ids(library.memories())).size).toBe(200);
    expect(library.total()).toBe(251);
  });

  it('drops a memory that shows up on two pages', () => {
    setUp((offset) =>
      of(
        offset === 0
          ? page(memories(0, 100), 250, 0)
          : page([...memories(99, 1), ...memories(100, 99)], 250, offset),
      ),
    );

    library.loadMore();

    expect(library.memories()).toHaveLength(199);
    expect(new Set(ids(library.memories())).size).toBe(199);
  });

  it('shows the error and keeps the rows when a reload of the loaded pages fails', () => {
    let failing: number[] = [];
    setUp((offset) => serve(() => 250, failing)(offset));
    library.loadMore();

    failing = [100];
    library.reload();

    expect(library.hasError()).toBe(true);
    expect(library.memories()).toHaveLength(200);
  });

  it('a reload during loadMore cancels it and its late reply is ignored', () => {
    const slowSecond = new Subject<MemoryListResponse>();
    let isSlow = true;
    setUp((offset) =>
      offset === 100 && isSlow ? slowSecond : of(page(memories(offset, 100), 250, offset)),
    );

    library.loadMore();
    expect(library.isLoadingMore()).toBe(true);

    isSlow = false;
    library.reload();
    slowSecond.next(page(memories(500, 100), 250, 100));

    expect(library.isLoadingMore()).toBe(false);
    expect(library.memories()).toHaveLength(100);
    expect(library.memories()[0].id).toBe('m0');
  });

  it('ignores loadMore while a reload is running', () => {
    const slowReload = new Subject<MemoryListResponse>();
    let isSlow = false;
    setUp((offset) => (isSlow ? slowReload : of(page(memories(offset, 100), 250, offset))));

    isSlow = true;
    library.reload();
    listMemories.mockClear();
    library.loadMore();

    expect(listMemories).not.toHaveBeenCalled();
  });
});
