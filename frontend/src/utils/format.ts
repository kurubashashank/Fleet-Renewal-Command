function toTitleCase(value: string): string {
  return value
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function formatActionLabel(action: string): string {
  return action ? toTitleCase(action) : '—';
}

export function formatStateLabel(state: string): string {
  return state ? toTitleCase(state) : '—';
}

export function formatInr(amount: number | null | undefined): string {
  return typeof amount === 'number' ? `INR ${amount.toLocaleString('en-IN')}` : '—';
}

const MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function formatIst12h(value: string | null | undefined): string {
  if (!value) return '—';
  if (/(AM|PM)\s+IST$/i.test(value.trim())) return value.trim();
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  const ist = new Date(parsed.getTime() + 330 * 60 * 1000);
  const day = ist.getUTCDate();
  const month = MONTHS_SHORT[ist.getUTCMonth()];
  const year = ist.getUTCFullYear();
  const rawHour = ist.getUTCHours();
  const hour12 = rawHour % 12 || 12;
  const mins = String(ist.getUTCMinutes()).padStart(2, '0');
  const ampm = rawHour < 12 ? 'AM' : 'PM';
  return `${day} ${month} ${year}, ${hour12}:${mins} ${ampm} IST`;
}
