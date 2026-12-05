import type { App } from "@modelcontextprotocol/ext-apps";
import type { LessonTarget } from "@/lib/lesson";

const HOST = "graspy";
const EYEBROW = "text-sm font-medium text-accent-ink";
const LINK = `${EYEBROW} rounded-control hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent`;

// The web app's `subjectPath` (apps/web/src/lib/learn-paths.ts) names the same page and its lesson
// page follows only that path; both tests pin the same paths for the same slugs.
export const subjectPathOf = (target: LessonTarget) =>
  `/app/learn/${encodeURIComponent(target.subjectSlug)}`;

/** The subject above the lesson's title. In graspy's own host it is the way to the subject's page;
 * any other host has no such page, so it is only the name. */
export function SubjectEyebrow({
  app,
  target,
}: {
  app: App;
  target: LessonTarget;
}) {
  if (app.getHostVersion()?.name !== HOST) {
    return <p className={EYEBROW}>{target.subject}</p>;
  }
  const path = subjectPathOf(target);
  return (
    <a
      href={path}
      className={`block w-fit ${LINK}`}
      onClick={(event) => {
        event.preventDefault();
        app
          .openLink({ url: path })
          .catch((error: unknown) =>
            console.error("Opening the subject failed:", error),
          );
      }}
    >
      {target.subject}
    </a>
  );
}
