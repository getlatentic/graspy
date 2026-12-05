import type { AboutYou } from "@/lib/content";

/** The classes of a country, and none for one the form does not know. */
export const classesOf = (form: AboutYou, country: string): string[] =>
  form.classLists[form.classListOf[country]] ?? [];

/** The positions in the country's classes that belong to the stage the learner named, or null when
 * the form names no stage, does not know it, or the country has none of it: then nothing is
 * narrowed. A list's classes run through the stages in order, so the stage is one run. */
function stageRun(form: AboutYou, country: string): [number, number] | null {
  const at = form.stage ? form.stages?.indexOf(form.stage) : undefined;
  const counts = form.classStageCounts?.[form.classListOf[country]];
  if (at === undefined || at < 0 || !counts || !counts[at]) return null;
  const start = counts.slice(0, at).reduce((sum, count) => sum + count, 0);
  return [start, start + counts[at]];
}

/** Whether the named stage leaves out some of the country's classes. */
export function narrows(form: AboutYou, country: string): boolean {
  const run = stageRun(form, country);
  return run !== null && run[1] - run[0] < classesOf(form, country).length;
}

/** The classes the form shows: the stage the learner named, or all when they asked for all. The
 * class chosen is always shown, so no choice is hidden. */
export function visibleClasses(
  form: AboutYou,
  country: string,
  chosen: string,
  showAll: boolean,
): string[] {
  const classes = classesOf(form, country);
  const run = showAll ? null : stageRun(form, country);
  if (!run) return classes;
  return classes.filter(
    (name, at) => (at >= run[0] && at < run[1]) || name === chosen,
  );
}
