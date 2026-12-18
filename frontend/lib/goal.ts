// The weekly goal: how many applications the student wants to send, Monday to Sunday.

const KEY = "sponsrly.weekly_goal";
export const MAX_GOAL = 50;

export function getGoal(): number {
  try {
    const n = Number(localStorage.getItem(KEY));
    return Number.isInteger(n) && n >= 1 && n <= MAX_GOAL ? n : 5;
  } catch {
    return 5;
  }
}

export function setGoal(goal: number) {
  try {
    localStorage.setItem(KEY, String(goal));
  } catch {}
}

/** How many of these moments are in the current week (it starts on Monday, in the student's own time zone). */
export function countThisWeek(dates: string[], now = new Date()): number {
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ((now.getDay() + 6) % 7));
  return dates.filter((d) => new Date(d) >= monday).length;
}
