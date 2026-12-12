import { ComponentFixture, TestBed } from '@angular/core/testing';

import { Help } from './help';

describe('Help', () => {
  let fixture: ComponentFixture<Help>;
  let compiled: HTMLElement;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Help],
    }).compileComponents();

    fixture = TestBed.createComponent(Help);
    await fixture.whenStable();
    compiled = fixture.nativeElement as HTMLElement;
  });

  function topicText(heading: string): string {
    const section = Array.from(compiled.querySelectorAll('section')).find((topic) =>
      topic.querySelector('h2')?.textContent?.includes(heading),
    );
    return section?.textContent ?? '';
  }

  it('shows one page title and the three topics as headings', () => {
    expect(compiled.querySelectorAll('h1').length).toBe(1);
    const headings = Array.from(compiled.querySelectorAll('h2')).map((h2) =>
      h2.textContent?.trim(),
    );
    expect(headings).toEqual(['Save a memory', 'Find it again', 'Work with a memory']);
  });

  it('explains saving text, links and files with Remember', () => {
    const text = topicText('Save a memory');
    expect(text).toContain('Type a note');
    expect(text).toContain('paste a link');
    expect(text).toContain('images, PDFs or spreadsheets');
    expect(text).toContain('Remember');
  });

  it('explains finding memories in the sidebar and with the search bar', () => {
    const text = topicText('Find it again');
    expect(text).toContain('sidebar');
    expect(text).toContain('search bar');
    expect(text).toContain('When is the rent due?');
  });

  it('explains asking a memory and the actions on its page', () => {
    const text = topicText('Work with a memory');
    expect(text).toContain('Ask this memory');
    expect(text).toContain('Save answer');
    for (const action of ['edit the title', 'copy the text', 'download', 'delete']) {
      expect(text).toContain(action);
    }
  });
});
