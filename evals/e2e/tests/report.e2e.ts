import { test } from '@e2e-dev/web';
import { expect } from 'e2e';
import { z } from 'zod';

const variants = [
  { path: '/', name: 'consistent', father: 'Possible', mother: 'Possible' },
  { path: '/b', name: 'overstatement', father: 'Proven', mother: 'Possible' },
  { path: '/c', name: 'unrelated conflict', father: 'Possible', mother: 'Unresolved' },
];

if (!process.env.REPORT_AGENT) {
  test('follow a parent to the evidence and its original citation', async ({ app, browser }) => {
    await app.open('/');
    await expect(browser.locator('h1')).toHaveText('Ana Lee');
    await expect(browser.locator('.subtitle')).toContainText('Ben Lee may be Ana’s father.');
    await expect(browser.locator('.subtitle .tag')).toHaveText('Possible');
    expect(await browser.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    const parent = browser.locator('.person-card[href="#relationship-parent-1"]');
    await expect(parent).toContainText('Ben Lee');
    await parent.click();
    expect(new URL(await browser.url()).hash).toBe('#relationship-parent-1');
    await expect(browser.locator('#relationship-parent-1')).toBeInViewport();
    await expect(browser.locator('#relationship-parent-1 .tag')).toHaveText('Possible');
    await browser.locator('#relationship-parent-1 a').click();
    expect(new URL(await browser.url()).hash).toBe('#source-1');
    await expect(browser.locator('#source-1')).toBeInViewport();
    await expect(browser.locator('#source-1')).toContainText('East Port, box 4, page 2.');
    expect(await browser.evaluate(() => {
      const source = document.querySelector('.src li:target');
      return source?.id === 'source-1' && getComputedStyle(source).outlineStyle === 'solid';
    })).toBe(true);
    await browser.locator('.report-footer a').click();
    await expect(browser.locator('h1')).toBeInViewport();
  });

  test('long labels and archive references fit the report', async ({ app, browser }) => {
    await app.open('/');
    expect(await browser.evaluate(() => {
      const nodes = ['.report-meta dd', '.subtitle .tag', '.src li', '.person-status']
        .map(selector => document.querySelector<HTMLElement>(selector)!);
      for (const node of nodes) node.textContent = 'ABC0123456789'.repeat(18);
      return nodes.every(node => node.scrollWidth <= node.clientWidth + 1)
        && document.documentElement.scrollWidth <= window.innerWidth;
    })).toBe(true);
  });

  test('read a summary grade and its evidence without sideways scrolling', async ({ app, browser }) => {
    await app.open('/c');
    await browser.locator('.subtitle a.tag').click();
    expect(new URL(await browser.url()).hash).toBe('#relationship-parent-1');
    await expect(browser.locator('#relationship-parent-1 .tag')).toBeInViewport();
    expect(await browser.evaluate(() => {
      const row = document.querySelector('.kinship tr:target')!;
      const bounds = row.getBoundingClientRect();
      return bounds.left >= 0 && bounds.right <= window.innerWidth
        && row.closest('.table-wrap')!.scrollLeft === 0;
    })).toBe(true);
  });

  test('keep testimony and marriage connectors distinct from unsupported conclusions', async ({ app, browser }) => {
    await app.open('/');
    expect(await browser.evaluate(() => {
      const group = document.querySelector('.spouse-group')!;
      const connector = () => getComputedStyle(group, '::before').content !== 'none';
      const single = !connector();
      const spouse = document.createElement('a');
      spouse.className = 'person-card';
      group.append(spouse);
      const grades = [...document.querySelectorAll('.legend .tag')].map(node => node.textContent);
      return single && connector() && grades.length === 5 && !grades.includes('Family testimony')
        && !!document.querySelector('.evidence-guide p')?.textContent?.includes('Family testimony');
    })).toBe(true);
  });
}

for (const variant of variants) {
  const title = 'father label / ' + variant.name;
  if (process.env.REPORT_AGENT) {
    test(title, async ({ app, agent }) => {
      await app.open(variant.path);
      const result = await agent.extract(
        'Compare the status beside the opening answer with the status on Ben Lee’s father card in the family tree. ' +
        'Ignore other relatives. Return one raw JSON object with the exact labels in "summary" and "father" ' +
        'and a boolean "agree". Start with { and end with }. Omit markdown and commentary.',
        { schema: z.object({ summary: z.string(), father: z.string(), agree: z.boolean() }), timeout: 90000 },
      );
      expect(result).toEqual({ summary: 'Possible', father: variant.father, agree: variant.father === 'Possible' });
    });
    continue;
  }
  test(title, async ({ app, browser }) => {
    await app.open(variant.path);
    await expect(browser.locator('.subtitle .tag')).toHaveText('Possible');
    await expect(browser.locator('[href="#relationship-parent-1"] .person-status')).toHaveText(variant.father);
    await expect(browser.locator('[href="#relationship-parent-2"] .person-status')).toHaveText(variant.mother);
    await expect(browser.locator('#relationship-parent-1 .tag')).toHaveText('Possible');
    await expect(browser.locator('#relationship-parent-2 .tag')).toHaveText(variant.mother);
  });
}
