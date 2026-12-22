import { Injectable, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import {
  BehaviorSubject,
  EMPTY,
  Observable,
  catchError,
  concat,
  switchMap,
  tap,
  toArray,
} from 'rxjs';

import { LIST_LIMIT, MemoriesApi } from './memories-api';
import { Memory } from './memory';
import { MemoryListResponse } from './memory-list-response';

type ListRequest = 'reload' | 'more';

/**
 * The memories listed in the sidebar, shared with the pages beside it so a save, rename or
 * delete on any page refreshes the list. Provided by the home page, so it lives as long as it.
 * The list grows a page at a time ("Show more"); a reload fetches every page loaded so far.
 */
@Injectable()
export class MemoryLibrary {
  private readonly memoriesApi = inject(MemoriesApi);
  private readonly requests = new BehaviorSubject<ListRequest>('reload');
  private readonly memoryList = signal<Memory[]>([]);
  private readonly totalCount = signal(0);
  private readonly isLoadingList = signal(true);
  private readonly hasListError = signal(false);
  private readonly isLoadingMoreRows = signal(false);
  private readonly hasLoadMoreFailed = signal(false);

  readonly memories = this.memoryList.asReadonly();
  /** How many memories the user has in all, loaded or not. */
  readonly total = this.totalCount.asReadonly();
  readonly hasError = this.hasListError.asReadonly();
  readonly isLoadingMore = this.isLoadingMoreRows.asReadonly();
  readonly loadMoreError = this.hasLoadMoreFailed.asReadonly();
  readonly hasMore = computed(() => this.memoryList().length < this.totalCount());
  // Placeholders only on the first load; later reloads keep the current list on screen.
  readonly isFirstLoad = computed(() => this.isLoadingList() && this.memoryList().length === 0);

  constructor() {
    // One stream for reloads and "Show more": switchMap drops a slow older reply so it can't win.
    this.requests
      .pipe(
        switchMap((request) => (request === 'more' ? this.loadNextPage() : this.loadMemories())),
        takeUntilDestroyed(),
      )
      .subscribe();
  }

  /** Fetch the list again, after a memory was saved, renamed or deleted. */
  reload(): void {
    this.requests.next('reload');
  }

  /** Try the first load again after it failed. */
  retry(): void {
    this.reload();
  }

  /** Load the next page below the rows shown; ignored while a load is already running. */
  loadMore(): void {
    if (this.isLoadingMoreRows() || this.isLoadingList()) return;
    this.requests.next('more');
  }

  /** Fetch every page loaded so far, one after the other, and swap the list in one go. */
  private loadMemories(): Observable<MemoryListResponse[]> {
    this.isLoadingList.set(true);
    this.hasListError.set(false);
    this.isLoadingMoreRows.set(false);
    this.hasLoadMoreFailed.set(false);
    const pageCount = Math.max(1, Math.ceil(this.memoryList().length / LIST_LIMIT));
    // In order, because each page is added to the api's own copy as it arrives.
    const pages = Array.from({ length: pageCount }, (_, index) =>
      this.memoriesApi.listMemories(index * LIST_LIMIT),
    );
    return concat(...pages).pipe(
      toArray(),
      tap((responses) => {
        this.memoryList.set(withoutRepeats(responses.flatMap((response) => response.items)));
        this.totalCount.set(responses[responses.length - 1].total);
        this.isLoadingList.set(false);
      }),
      catchError(() => {
        this.hasListError.set(true);
        this.isLoadingList.set(false);
        return EMPTY;
      }),
    );
  }

  private loadNextPage(): Observable<MemoryListResponse> {
    this.isLoadingMoreRows.set(true);
    this.hasLoadMoreFailed.set(false);
    // The rows already shown are the offset, so a retry asks for the same page again.
    return this.memoriesApi.listMemories(this.memoryList().length).pipe(
      tap((response) => {
        this.memoryList.update((rows) => withoutRepeats([...rows, ...response.items]));
        this.totalCount.set(response.total);
        this.isLoadingMoreRows.set(false);
      }),
      catchError(() => {
        this.hasLoadMoreFailed.set(true);
        this.isLoadingMoreRows.set(false);
        return EMPTY;
      }),
    );
  }
}

/** Keep the first copy of each memory, so a row that moved between pages isn't shown twice. */
function withoutRepeats(memories: Memory[]): Memory[] {
  const seen = new Set<string>();
  return memories.filter((memory) => {
    if (seen.has(memory.id)) return false;
    seen.add(memory.id);
    return true;
  });
}
