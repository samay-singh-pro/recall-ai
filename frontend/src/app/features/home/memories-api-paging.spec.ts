import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { Memory } from './memory';
import { MemoriesApi } from './memories-api';
import { MemoryListResponse } from './memory-list-response';
import { SearchResult } from './search-result';

const MEMORIES_URL = '/api/v1/memories';

function textMemory(id: string, title: string): Memory {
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

describe('MemoriesApi paging', () => {
  let service: MemoriesApi;
  let backend: HttpTestingController;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(MemoriesApi);
    backend = TestBed.inject(HttpTestingController);
  });
  afterEach(() => {
    backend.verify();
    vi.useRealTimers();
  });

  function loadPage(offset: number, items: Memory[], total: number): void {
    service.listMemories(offset).subscribe();
    backend
      .expectOne((req) => req.url === MEMORIES_URL && req.params.get('offset') === `${offset}`)
      .flush({ items, total, limit: 100, offset });
  }

  async function search(query: string): Promise<SearchResult> {
    let result: SearchResult | undefined;
    service.searchMemories(query).subscribe((found) => (result = found));
    await vi.advanceTimersByTimeAsync(2000);
    return result as SearchResult;
  }

  it('sends the offset it is given along with the page size', () => {
    service.listMemories(100).subscribe();

    const request = backend.expectOne((req) => req.url === MEMORIES_URL);
    expect(request.request.params.get('offset')).toBe('100');
    expect(request.request.params.get('limit')).toBe('100');
    request.flush({ items: [], total: 250, limit: 100, offset: 100 });
  });

  it('returns the total the backend reports', () => {
    let page: MemoryListResponse | undefined;

    service.listMemories().subscribe((loaded) => (page = loaded));
    backend
      .expectOne((req) => req.url === MEMORIES_URL)
      .flush({ items: [textMemory('1', 'Gym')], total: 250, limit: 100, offset: 0 });

    expect(page?.total).toBe(250);
    expect(page?.items.map((memory) => memory.id)).toEqual(['1']);
  });

  it('lets search find memories from every loaded page', async () => {
    loadPage(0, [textMemory('1', 'Mom phone 98765')], 2);
    loadPage(1, [textMemory('2', 'Vet appointment')], 2);

    const mom = await search('phone');
    const vet = await search('appointment');

    expect(mom.memories.map((memory) => memory.id)).toEqual(['1']);
    expect(vet.memories.map((memory) => memory.id)).toEqual(['2']);
  });

  it('keeps one copy of a memory that appears on two pages', async () => {
    loadPage(0, [textMemory('1', 'Mom phone 98765')], 2);
    loadPage(1, [textMemory('1', 'Mom phone 98765'), textMemory('2', 'Vet appointment')], 2);

    const result = await search('phone');

    expect(result.memories.map((memory) => memory.id)).toEqual(['1']);
  });

  it('passes a failed page request on', () => {
    let status = 0;

    service.listMemories(100).subscribe({ error: (error) => (status = error.status) });
    backend
      .expectOne((req) => req.url === MEMORIES_URL)
      .flush({}, { status: 500, statusText: 'Server Error' });

    expect(status).toBe(500);
  });
});
