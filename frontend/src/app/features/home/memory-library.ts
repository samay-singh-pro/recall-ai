import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { BehaviorSubject, EMPTY, Observable, Subscription, catchError, switchMap, tap } from 'rxjs';

import { MemoriesApi } from './memories-api';
import { Memory } from './memory';
import { MemoryListResponse } from './memory-list-response';

/**
 * The memories listed in the sidebar, shared with the pages beside it so a save, rename or
 * delete on any page refreshes the list. Provided by the home page, so it lives as long as it.
 * The list grows page by page (`loadMore`); a reload keeps the pages already loaded.
 */
@Injectable()
export class MemoryLibrary {
  private readonly memoriesApi = inject(MemoriesApi);
  private readonly destroyRef = inject(DestroyRef);
  // Each request may name a memory that was just deleted, so a stale page can't bring it back.
  private readonly reloadRequests = new BehaviorSubject<string | undefined>(undefined);
  private readonly memoryList = signal<Memory[]>([]);
  private readonly serverTotal = signal(0);
  private readonly isLoadingList = signal(true);
  private readonly hasListError = signal(false);
  private readonly isLoadingMoreList = signal(false);
  private readonly hasLoadMoreError = signal(false);
  private loadMoreRequest: Subscription | null = null;

  readonly memories = this.memoryList.asReadonly();
  readonly hasError = this.hasListError.asReadonly();
  readonly isLoadingMore = this.isLoadingMoreList.asReadonly();
  readonly loadMoreError = this.hasLoadMoreError.asReadonly();
  // Never smaller than what is shown, even when memories were deleted since the total was read.
  readonly total = computed(() => Math.max(this.serverTotal(), this.memoryList().length));
  readonly hasMore = computed(() => this.memoryList().length < this.total());
  // Placeholders only on the first load; later reloads keep the current list on screen.
  readonly isFirstLoad = computed(() => this.isLoadingList() && this.memoryList().length === 0);

  constructor() {
    // Load now and on every reload; switchMap drops a slow older reply so it can't win.
    this.reloadRequests
      .pipe(
        switchMap((deletedId) => this.loadMemories(deletedId)),
        takeUntilDestroyed(),
      )
      .subscribe();
  }

  /**
   * Fetch the newest page again, after a memory was saved, renamed or deleted, and fold it into
   * the pages already loaded. Pass the id of a memory that was just deleted.
   */
  reload(deletedId?: string): void {
    this.reloadRequests.next(deletedId);
  }

  /** Try the first page again after it failed. */
  retry(): void {
    this.reload();
  }

  /** Add the next page of older memories to the end of the list. */
  loadMore(): void {
    if (this.isLoadingMoreList() || this.isLoadingList() || !this.hasMore()) return;

    this.isLoadingMoreList.set(true);
    this.hasLoadMoreError.set(false);
    this.loadMoreRequest = this.memoriesApi
      .listMemories(this.memoryList().length)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (page) => {
          const known = new Set(this.memoryList().map((memory) => memory.id));
          this.memoryList.update((list) => [
            ...list,
            ...page.items.filter((memory) => !known.has(memory.id)),
          ]);
          this.serverTotal.set(page.total);
          this.isLoadingMoreList.set(false);
        },
        error: () => {
          this.hasLoadMoreError.set(true);
          this.isLoadingMoreList.set(false);
        },
      });
  }

  private loadMemories(deletedId: string | undefined): Observable<MemoryListResponse> {
    // A page that is still arriving is older than this reload and might not know the change.
    this.loadMoreRequest?.unsubscribe();
    this.isLoadingMoreList.set(false);
    this.isLoadingList.set(true);
    this.hasListError.set(false);
    return this.memoriesApi.listMemories(0).pipe(
      tap((page) => {
        this.memoryList.set(this.mergeFirstPage(page, deletedId));
        this.serverTotal.set(page.total);
        this.isLoadingList.set(false);
      }),
      catchError(() => {
        this.hasListError.set(true);
        this.isLoadingList.set(false);
        return EMPTY;
      }),
    );
  }

  /**
   * The new first page followed by the older rows already loaded. A loaded row that is newer
   * than the page's oldest row but missing from the page was deleted, so it is dropped.
   */
  private mergeFirstPage(page: MemoryListResponse, deletedId: string | undefined): Memory[] {
    const pageIds = new Set(page.items.map((memory) => memory.id));
    const oldestOnPage = page.items.at(-1);
    // The page holds every memory, so there is nothing older to keep.
    if (!oldestOnPage || page.items.length >= page.total) return page.items;

    const older = this.memoryList().filter(
      (memory) =>
        memory.id !== deletedId &&
        !pageIds.has(memory.id) &&
        memory.created_at <= oldestOnPage.created_at,
    );
    return [...page.items, ...older];
  }
}
