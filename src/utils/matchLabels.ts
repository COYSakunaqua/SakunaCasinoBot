/**
 * Parse home and away team names from a match title like "Arsenal vs Chelsea" or "[EPL] Arsenal vs Chelsea".
 */
export function parseMatchTeams(title?: string | null): { home: string; away: string } {
  if (!title) return { home: 'HOME', away: 'AWAY' };
  const cleaned = title.replace(/^\[[^\]]+\]\s*/, '').trim();
  const parts = cleaned.split(/\s+vs\.?\s+/i);
  if (parts.length >= 2) {
    const home = parts[0].trim();
    const away = parts.slice(1).join(' vs ').trim();
    if (home && away) return { home, away };
  }
  return { home: 'HOME', away: 'AWAY' };
}

/**
 * Return the human-readable team or draw label for betting choice 'A' | 'B' | 'C'.
 */
export function getChoiceLabel(
  title: string | undefined | null,
  choice: 'A' | 'B' | 'C' | string
): string {
  if (choice === 'B') return 'DRAW';
  const { home, away } = parseMatchTeams(title);
  if (choice === 'A') return home;
  if (choice === 'C') return away;
  return String(choice);
}
