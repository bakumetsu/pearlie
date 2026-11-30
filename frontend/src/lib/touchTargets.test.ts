// frontend/src/lib/touchTargets.test.ts
import { describe, it, expect } from 'vitest';

const sources = import.meta.glob('/src/**/*.svelte', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

// ── helpers ──────────────────────────────────────────────────────────────────

function extractStyleBlock(source: string, filePath: string): string {
  const m = source.match(/<style[^>]*>([\s\S]*?)<\/style>/);
  if (!m) throw new Error(`No <style> block found in ${filePath}`);
  return m[1];
}

/**
 * Find the CSS rule whose selector line (after leading whitespace) starts with
 * the exact `selector` string, immediately followed by optional whitespace and
 * an opening `{`.  Returns the rule body (text between the outer braces).
 */
function findRuleBody(style: string, selector: string, filePath: string): string {
  const lines = style.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const trimmed = lines[i].trimStart();
    if (!trimmed.startsWith(selector)) continue;

    // Ensure the next non-space char after the selector is '{' (not '.', '-', etc.)
    const after = trimmed.slice(selector.length);
    if (!/^\s*\{/.test(after)) continue;

    const braceIdx = lines[i].indexOf('{');
    let body = lines[i].slice(braceIdx + 1);
    let depth = 1;

    // Count braces on the opening line after '{'
    for (let k = braceIdx + 1; k < lines[i].length; k++) {
      if (lines[i][k] === '{') depth++;
      if (lines[i][k] === '}') depth--;
    }

    // Continue on subsequent lines until braces balance
    let j = i + 1;
    while (depth > 0 && j < lines.length) {
      body += '\n' + lines[j];
      for (const ch of lines[j]) {
        if (ch === '{') depth++;
        if (ch === '}') depth--;
      }
      j++;
    }

    return body;
  }
  throw new Error(`No rule found for selector "${selector}" in ${filePath}`);
}

/**
 * Return the pixel value of a CSS declaration, or null.
 * The negative look-behind prevents `min-height` from matching `height`.
 */
function getPx(body: string, prop: string): number | null {
  const re = new RegExp(`(?<![\\w-])${prop}\\s*:\\s*(\\d+(?:\\.\\d+)?)px`);
  const m = body.match(re);
  return m ? parseFloat(m[1]) : null;
}

function getMinPx(body: string, prop: string): number | null {
  const re = new RegExp(`min-${prop}\\s*:\\s*(\\d+(?:\\.\\d+)?)px`);
  const m = body.match(re);
  return m ? parseFloat(m[1]) : null;
}

function assertDimension(body: string, prop: string, label: string): void {
  const minVal = getMinPx(body, prop);
  const val = getPx(body, prop);
  const effective = Math.max(minVal ?? 0, val ?? 0);
  expect(
    effective,
    `${label}: ${prop} must be >= 44px (min-${prop}:${minVal ?? '–'}, ${prop}:${val ?? '–'})`,
  ).toBeGreaterThanOrEqual(44);
}

function getBody(file: string, selector: string): string {
  const source = sources[file];
  if (!source) throw new Error(`File not captured by glob: ${file}`);
  const style = extractStyleBlock(source, file);
  return findRuleBody(style, selector, file);
}

// ── targets ──────────────────────────────────────────────────────────────────

interface Target {
  file: string;
  selector: string;
  width: boolean; // width >= 44px also required
}

// Only DebugKeyCard still styles its own button with scoped CSS. Every other control is a ui primitive
// (checked below) or a Tailwind class string (checked in "class-string targets").
const targets: Target[] = [
  { file: '/src/lib/options/DebugKeyCard.svelte', selector: '.btn',     width: true },
];

// ── tests ────────────────────────────────────────────────────────────────────

describe('touch target sizes (>= 44px)', () => {
  for (const t of targets) {
    describe(`${t.file} → ${t.selector}`, () => {
      it('height >= 44px', () => {
        const body = getBody(t.file, t.selector);
        assertDimension(body, 'height', t.selector);
      });

      if (t.width) {
        it('width >= 44px', () => {
          const body = getBody(t.file, t.selector);
          assertDimension(body, 'width', t.selector);
        });
      }
    });
  }
});

// ── page controls (class-string check) ───────────────────────────────────────

describe('class-string targets', () => {
  const src = (file: string) => sources[file] ?? '';

  it('Item bar buttons are IconButtons (44 px primitive)', () => {
    expect(src('/src/routes/Item.svelte')).toMatch(/<IconButton[^>]*label="Back"/);
    expect(src('/src/routes/Item.svelte')).toMatch(/<IconButton[^>]*label="Delete"/);
  });

  it('Toolbar Filters button is the shared pill button with an icon size', () => {
    expect(src('/src/lib/browse/Toolbar.svelte')).toMatch(/<Button variant="pill" size="icon"[^>]*aria-label="Filters"/);
    expect(src('/src/lib/browse/PanelPopover.svelte')).toMatch(/variant: "pill", size: "icon"/);
  });

  it('Options clear-search button is 44 px', () => {
    const s = src('/src/routes/Options.svelte');
    const i = s.indexOf('aria-label="Clear search"');
    expect(i).toBeGreaterThan(-1);
    expect(s.slice(s.lastIndexOf('<button', i), i)).toMatch(/size-11/);
  });

  it('Rules tag remove button has a 44 px hit area', () => {
    const s = src('/src/routes/Rules.svelte');
    const i = s.indexOf('aria-label="Remove {tag}"');
    expect(i).toBeGreaterThan(-1);
    // 28 px button plus 8 px of hit area on each side
    const cls = s.slice(i, s.indexOf('onclick', i));
    expect(cls).toMatch(/size-7/);
    expect(cls).toMatch(/after:-inset-2/);
  });

  it('SeeAll Retry buttons are the Button primitive', () => {
    expect(src('/src/routes/SeeAll.svelte')).toMatch(/<Button[^\n]*>Retry<\/Button>/);
  });

  it('DebugKeyCard lifetime buttons are 44 px and the Copy button is an icon button', () => {
    const s = src('/src/lib/options/DebugKeyCard.svelte');
    const i = s.indexOf('aria-label="Key lifetime"');
    expect(s.slice(i, i + 600)).toMatch(/h-11/);
    expect(s).toMatch(/buttonVariants\(\{ variant: "outline", size: "icon" \}\)[^>]*aria-label="Copy key"/);
  });
});

// ── ui primitives (class-string check) ───────────────────────────────────────

const uiFiles: [string, RegExp][] = [
  ['Button', /h-11/], ['IconButton', /size-11|h-11/], ['Input', /h-11/], ['Select', /h-11/],
  ['Switch', /h-11/], ['Checkbox', /min-h-11/], ['RadioGroup', /h-11/], ['Tabs', /h-11/],
  ['DropdownMenu', /h-11/], ['Popover', /h-11/], ['Toaster', /h-11/], ['ChipField', /size-11|min-h-11/],
];

describe('ui primitives touch targets', () => {
  for (const [name, re] of uiFiles) {
    it(`${name} carries a 44 px class`, () => {
      const src = sources[`/src/lib/ui/${name}.svelte`] ?? '';
      const shared = name === 'Button' || name === 'IconButton' || name === 'Input' || name === 'Select' || name === 'DropdownMenu';
      const variants = (import.meta.glob('/src/lib/ui/variants.ts', { query: '?raw', import: 'default', eager: true }) as Record<string, string>)['/src/lib/ui/variants.ts'];
      expect(re.test(src) || (shared && re.test(variants))).toBe(true);
    });
  }
});

// ── shell (class-string check) ───────────────────────────────────────────────

describe('shell touch targets', () => {
  const shellFiles: [string, RegExp][] = [
    ['TopTabBar', /min-h-11 min-w-11/], ['PhoneBottomBar', /min-h-11 min-w-11/], ['ToastRegion', /min-h-11/], ['PhoneTopBar', /IconButton/], ['SfwEye', /IconButton/],
  ];
  for (const [name, re] of shellFiles) {
    it(`${name} carries a 44 px class`, () => {
      expect(re.test(sources[`/src/lib/shell/${name}.svelte`] ?? '')).toBe(true);
    });
  }
});

// ── detail page (class-string check) ────────────────────────────────

describe('detail page touch targets', () => {
  const detailFiles: [string, RegExp][] = [
    ['RatingStars', /size-11/], ['TagChips', /(?=[\s\S]*h-9)(?=[\s\S]*after:-inset-1)/], ['ZoomControls', /min-h-11|size-11|h-11/],
  ];
  for (const [name, re] of detailFiles) {
    it(`${name} carries a 44 px class`, () => {
      expect(re.test(sources[`/src/lib/item/${name}.svelte`] ?? '')).toBe(true);
    });
  }
});
