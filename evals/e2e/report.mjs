import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';

const template = readFileSync(new URL('../../assets/report.template.html', import.meta.url), 'utf8');

// Retain the real summary, parent cards, navigation, evidence rows and source links.
const report = template
  .replace(/<!--[\s\S]*?-->/g, '')
  .replace(/<a class="person-card" href="#relationship-spouse">[\s\S]*?<figcaption/, '</div><figcaption')
  .replace(/<h2>Biography[\s\S]*?<h2 id="family-connections">/, '<h2 id="family-connections">')
  .replace(/<h2>Historical Places[\s\S]*?<h2 id="sources">/, '<h2 id="sources">')
  .replace(/<tr id="relationship-(spouse|child)">.*<\/tr>/g, '')
  .replace(/<li><b><(Other conclusion|Open question).*<\/li>/g, '')
  .replace(/<a href="<URL>"><domain><\/a>/, '');

function render(father, mother) {
  const values = {
    'Full Name': 'Ana Lee', 'Short Research Summary': 'Parents',
    'YYYY-MM-DD': '2026-12-16', 'Subject Full Name': 'Ana Lee', 'Subject Name': 'Ana Lee',
    'Answer the family’s question in one plain sentence.': 'Ben Lee may be Ana’s father.',
    'Say what you could verify in the source you checked.': 'A family letter names Ben.',
    'Explain any doubts.': 'Two cousins shared the name.',
    'Name the next record to check, if needed.': 'Check the birth entry.',
    'Documented date span; leave unknown if unverified': '1890 to 1895',
    'Key archives, registers, or family records in plain language': 'Family letter',
    'Primary caveat or privacy redaction notice; remove if not needed': 'Fictional example',
    'Scope of displayed branch': 'Parents', 'Known years': 'Dates unknown',
    'Parent 1 Name': 'Ben Lee', 'Parent 2 Name': 'Rosa Dale',
    'Key caveat, e.g., unverified maternal edge or living-person redaction': 'Check each link.',
    'Main conclusion.': 'Ben Lee may be Ana’s father.',
    '1–2 sentence explanation.': 'The letter gives no address.',
    'Parent 1 → Subject': 'Ben Lee → Ana Lee', 'Parent 2 → Subject': 'Rosa Dale → Ana Lee',
    'Sources and independence groups': 'One family letter', 'Sources and caveats': 'Household list',
    'Why scattered records refer to the same individual, and which namesakes were ruled out on what discriminating evidence.': 'The two cousins remain separate.',
    'Date': '1895', 'Event, place, and source reference': 'Letter from East Port [1]',
    'Record title, date.': 'Family letter, 1895.',
    'Archive, fonds, series, unit, folio/act, access date.': 'East Port, box 4, page 2.',
    'What new findings could change these conclusions; summary of living-person data omitted for privacy.': 'Check the birth entry.',
    'Case Title': 'Ana Lee',
  };
  return report
    .replace(/<a class="person-card" href="#relationship-parent-1">[\s\S]*?<\/a>/,
      card => card.replace('<Status>', father))
    .replace(/<a class="person-card" href="#relationship-parent-2">[\s\S]*?<\/a>/,
      card => card.replace('<Status>', mother))
    .replace(/<tr id="relationship-parent-2">.*<\/tr>/, row => row.replace('<Status>', mother))
    .replace(/<([A-Z0-9][^<>]*)>/g, (_, key) => {
      if (key === 'Status') return 'Possible';
      if (!(key in values)) throw new Error('Unknown template field: ' + key);
      return values[key];
    });
}

const pages = new Map([
  ['/', render('Possible', 'Possible')],
  ['/b', render('Proven', 'Possible')],
  ['/c', render('Possible', 'Unresolved')],
]);
createServer((request, response) => {
  const page = pages.get(request.url);
  response.writeHead(page ? 200 : 404, { 'Content-Type': 'text/html; charset=utf-8' });
  response.end(page);
}).listen(Number(process.argv[2]), '127.0.0.1');
