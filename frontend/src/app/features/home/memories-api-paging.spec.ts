import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';

import { MemoriesApi } from './memories-api';
import { Memory } from './memory';
import { MemoryListResponse } from './memory-list-response';

const MEMORIES_URL = '/api/v1/memories';

function note(id: string, title = `Note ${id}`): Memory {
  return {
    id,
    type: 'text',
    title,
    raw_text: title,
    attachments: [],
    summary: null,
    link_preview: null,
    source_memory: null,
    created_at: '2026-11-17T10:00:00Z',
  };
}

function page(items: Memory[], total: number, offset: number): MemoryListResponse {
  return { items, total, limit: 100, offset };
}

describe('MemoriesApi paging', () => {
  let service: MemoriesApi;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(MemoriesApi);
    backend = TestBed.inject(HttpTestingController);
  });
  afterEach(() => backend.verify());

  /** Ask for a page and answer it as the backend would. */
  async function load(offset: number, response: MemoryListResponse): Promise<MemoryListResponse> {
    const result = firstValueFrom(service.listMemories(offset));
    const request = backend.expectOne((req) => req.url === MEMORIES_URL);
    expect(request.request.params.get('offset')).toBe(String(offset));
    request.flush(response);
    return result;
  }

  /** What search can see: the service's own copy of the loaded memories. */
  async function searchableTitles(word: string): Promise<string[]> {
    vi.useFakeTimers();
    try {
      const result = firstValueFrom(service.searchMemories(word));
      await vi.runAllTimersAsync();
      return (await result).memories.map((memory) => memory.title);
    } finally {
      vi.useRealTimers();
    }
  }

  it('asks for offset 0 by default', async () => {
    const result = service.listMemories();
    const first = firstValueFrom(result);
    const request = backend.expectOne((req) => req.url === MEMORIES_URL);
    expect(request.request.params.get('offset')).toBe('0');
    expect(request.request.params.get('limit')).toBe('100');
    request.flush(page([], 0, 0));
    await first;
  });

  it('asks for the given offset and returns the total', async () => {
    const result = await load(100, page([note('101')], 250, 100));

    expect(result.total).toBe(250);
    expect(result.items.map((memory) => memory.id)).toEqual(['101']);
  });

  it('adds a later page to the loaded copy without repeating a memory', async () => {
    await load(0, page([note('1', 'Alpha trip'), note('2', 'Alpha dinner')], 3, 0));
    await load(2, page([note('2', 'Alpha dinner'), note('3', 'Alpha gym')], 3, 2));

    expect(await searchableTitles('alpha')).toEqual(['Alpha trip', 'Alpha dinner', 'Alpha gym']);
  });

  it('replaces the loaded copy when the first page is loaded again', async () => {
    await load(0, page([note('1', 'Alpha trip'), note('2', 'Alpha dinner')], 2, 0));
    await load(0, page([note('3', 'Alpha gym')], 1, 0));

    expect(await searchableTitles('alpha')).toEqual(['Alpha gym']);
  });
});
