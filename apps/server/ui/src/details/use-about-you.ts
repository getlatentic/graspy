import { useRef, useState } from "react";
import type { App } from "@modelcontextprotocol/ext-apps";
import { isFormAnswer, type AboutYou, type FormAnswer } from "@/lib/content";
import { readViewState, writeViewState } from "@/shared/view-state";
import type { Words } from "@/shared/words";
import {
  ANSWER_DETAILS,
  answerArguments,
  startingLanguage,
  type Answers,
} from "./answer";
import { finalCourse, limitCourse } from "./limit-course";
import { classesOf, narrows, visibleClasses } from "./visible-classes";

interface Kept extends Answers {
  sent: boolean;
}

// A form kept before it offered a language holds none: it is read as the form's own.
const isKept = (value: unknown): value is Kept => {
  const kept = value as Partial<Kept> | null;
  return (
    typeof kept?.country === "string" &&
    (kept.language === undefined || typeof kept.language === "string") &&
    typeof kept.className === "string" &&
    typeof kept.course === "string" &&
    typeof kept.sent === "boolean"
  );
};

/** The country the form starts on; none when the form does not list it, and the select then starts
 * on its placeholder. */
const startingCountry = (form: AboutYou): string =>
  form.country && form.countries.includes(form.country) ? form.country : "";

/** The class the form starts on: the one it was given, when the starting country has it. */
const startingClass = (form: AboutYou): string => {
  const classes = classesOf(form, startingCountry(form));
  return form.className && classes.includes(form.className)
    ? form.className
    : "";
};

/** The answer the server checked and the host took, as the form shows it; null when either
 * refused it. The server's answer is checked first, then the button's words go to the chat as the
 * learner's message, which carries the answer to the turn that saves it. */
async function sendAnswer(
  app: App,
  args: Record<string, unknown>,
  label: string,
): Promise<FormAnswer | null> {
  const checked = await app.callServerTool({
    name: ANSWER_DETAILS,
    arguments: args,
  });
  if (checked.isError || !isFormAnswer(checked.structuredContent)) return null;
  const { isError } = await app.sendMessage({
    role: "user",
    content: [{ type: "text", text: label }],
  });
  return isError ? null : checked.structuredContent;
}

/** The form's answers. They are sent once, and kept as sent only once the server has checked them
 * and the host has taken the message: a form closed while it was being sent opens again for
 * another try. A form answered stays answered, showing what the server checked; one refused is
 * not. The host also says what was chosen when the conversation holds the answer, also after the
 * form opened, which wins over what this view kept: it survives a view that kept nothing. */
export function useAboutYou(
  app: App,
  viewUUID: string,
  form: AboutYou,
  words: Words["details"],
  answered?: FormAnswer | null,
) {
  const stateKey = `graspy.details.${viewUUID}`;
  const [kept, setAnswers] = useState<Kept>(() =>
    readViewState(stateKey, isKept, {
      country: startingCountry(form),
      language: startingLanguage(form),
      className: startingClass(form),
      course: "",
      sent: false,
    }),
  );
  // A form kept, or answered, before it offered a language shows the one it started on.
  const started = startingLanguage(form);
  const own: Kept = { ...kept, language: kept.language || started };
  const answers: Kept = answered
    ? { ...answered, language: answered.language || started, sent: true }
    : own;
  const [showAll, setShowAll] = useState(false);
  // Not the state: a second press in the same frame reads the state before it changes.
  const sending = useRef(false);
  const [pending, setPending] = useState(false);
  const [refused, setRefused] = useState(false);
  const [clipped, setClipped] = useState(false);

  const keep = (next: Kept) => {
    setAnswers(next);
    writeViewState(stateKey, next);
  };

  const classes = visibleClasses(
    form,
    answers.country,
    answers.className,
    showAll,
  );
  const needsCourse = form.afterSchool.includes(answers.className);
  const asksLanguage = Boolean(form.languages?.length);
  const ready =
    classesOf(form, answers.country).includes(answers.className) &&
    (!asksLanguage || answers.language !== "") &&
    (!needsCourse || finalCourse(answers.course) !== "");
  const locked = answers.sent || pending;

  const chooseCountry = (country: string) => {
    if (locked) return;
    const stays = classesOf(form, country).includes(answers.className);
    setShowAll(false);
    keep({ ...answers, country, className: stays ? answers.className : "" });
  };
  const chooseLanguage = (language: string) =>
    locked || keep({ ...answers, language });
  const chooseClass = (className: string) =>
    locked || keep({ ...answers, className });
  const writeCourse = (typed: string) => {
    if (locked) return;
    const { text, changed } = limitCourse(typed);
    setClipped(changed);
    keep({ ...answers, course: text });
  };

  const submit = async () => {
    if (sending.current || locked || !ready) return;
    sending.current = true;
    setPending(true);
    const chosen = {
      country: answers.country,
      language: answers.language,
      className: answers.className,
      course: needsCourse ? finalCourse(answers.course) : "",
    };
    try {
      const checked = await sendAnswer(
        app,
        answerArguments(form, chosen),
        words.continue,
      );
      setRefused(!checked);
      if (checked)
        keep({ ...checked, language: checked.language ?? "", sent: true });
    } catch (error) {
      console.error("Sending the details failed:", error);
      setRefused(true);
    } finally {
      sending.current = false;
      setPending(false);
    }
  };

  return {
    ...answers,
    sent: locked,
    classes,
    needsCourse,
    ready,
    answered: answers.sent,
    narrowed: narrows(form, answers.country),
    showAll,
    toggleShowAll: () => setShowAll((all) => !all),
    refused,
    clipped,
    asksLanguage,
    chooseCountry,
    chooseLanguage,
    chooseClass,
    writeCourse,
    submit,
  };
}
