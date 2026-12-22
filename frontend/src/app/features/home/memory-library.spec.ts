import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';

import { MemoriesApi } from './memories-api';
import { Memory } from './memory';
import { MemoryLibrary } from './memory-library';
import { MemoryListResponse } from './memory-list-response';

const NOTE = { id: '1', title: 'Gym at 7' } as Memory;
const PHOTO = { id: '2', title: 'Parking spot' } as Memory;

/** A page that holds every memory, as the backend returns it. */
function pageOf(items: Memory[]): MemoryListResponse {
  return { items, total: items.length, limit: 100, offset: 0 };
}

describe('MemoryLibrary', () => {
  let library: MemoryLibrary;
  let listMemories: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    listMemories = vi.fn().mockReturnValue(of(pageOf([NOTE])));
    TestBed.configureTestingModule({
      providers: [MemoryLibrary, { provide: MemoriesApi, useValue: { listMemories } }],
    });
    library = TestBed.inject(MemoryLibrary);
  });

  it('loads the memories straight away', () => {
    expect(library.memories()).toEqual([NOTE]);
    expect(library.isFirstLoad()).toBe(false);
  });

  it('fetches the list again on reload', () => {
    listMemories.mockReturnValue(of(pageOf([PHOTO, NOTE])));

    library.reload();

    expect(listMemories).toHaveBeenCalledTimes(2);
    expect(library.memories()).toEqual([PHOTO, NOTE]);
  });

  it('reports a failed load and keeps the list it had', () => {
    listMemories.mockReturnValue(throwError(() => new Error('offline')));

    library.reload();

    expect(library.hasError()).toBe(true);
    expect(library.memories()).toEqual([NOTE]);
  });
});
