import { ChangeDetectionStrategy, Component } from '@angular/core';

/** One topic on the Help page: a heading with its icon and a few short tips. */
interface HelpTopic {
  heading: string;
  icon: string;
  tips: string[];
}

// Describe only what works today, so Help never promises a missing feature.
const HELP_TOPICS: HelpTopic[] = [
  {
    heading: 'Save a memory',
    icon: 'pi pi-plus-circle',
    tips: [
      'Press "New memory" in the sidebar to get to the add box.',
      'Type a note, or paste a link to save the page it points to.',
      'Attach images, PDFs or spreadsheets with the paperclip, or drop them on the box.',
      'Press Remember (or Enter) to save it.',
    ],
  },
  {
    heading: 'Find it again',
    icon: 'pi pi-search',
    tips: [
      'The sidebar lists your memories, newest first, grouped by Today, Yesterday and Earlier.',
      'Use the search bar at the top and ask in plain words, such as "When is the rent due?".',
      'Search gives a short answer from your memories and the memories that match.',
    ],
  },
  {
    heading: 'Work with a memory',
    icon: 'pi pi-file-edit',
    tips: [
      'Open a memory from the sidebar or from search results to see it on its own page.',
      'Use "Ask this memory" to ask a question about it, then "Save answer" to keep the answer as a new memory.',
      'The "More actions" menu lets you edit the title, copy the text, download its files or delete it.',
    ],
  },
];

/** Help: how to save a memory, find it again and work with it. The text is fixed. */
@Component({
  selector: 'ra-help',
  templateUrl: './help.html',
  styleUrl: './help.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Help {
  protected readonly topics = HELP_TOPICS;
}
