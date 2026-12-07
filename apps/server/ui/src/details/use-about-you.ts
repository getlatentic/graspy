import { useRef, useState } from "react";
import type { App } from "@modelcontextprotocol/ext-apps";
import type { AboutYou, FormAnswer } from "@/lib/content";
import { readViewState, writeViewState } from "@/shared/view-state";
import { finalCourse, limitCourse } from "./limit-course";
import { classesOf, narrows, visibleClasses } from "./visible-classes";

interface Answers {
  country: string;
  /** The language's code; empty on a form that offers none. */
  language: string;
  className: string;
  course: string;
}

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

/** The language's line of the message: none from a form that offers none. A language changed from
 * the one the form started on names that one, so the reader never works out again what the learner
 * saw: it is the card's own. */
function languageLine(form: AboutYou, code: string): string {
  const option = form.languages?.find((language) => language.code === code);
  if (!option) return "";
  const started = startingLanguage(form);
  const was = started && started !== code ? `, was ${started}` : "";
  return ` Language: ${option.name} (${option.code}${was}).`;
}

/** The message the form sends, in the words the server reads back (agent/app_written.py), whatever
 * language the learner reads the form in. The server finds the country and the language by their
 * codes. */
export function answerText(form: AboutYou, answers: Answers): string {
  const where = `Country: ${form.names[answers.country]} (${answers.country}).${languageLine(form, answers.language)} Class: ${answers.className}`;
  return answers.course ? `${where}. Course: ${answers.course}.` : `${where}.`;
}

/** The country the form starts on; none when the form does not list it, and the select then starts
 * on its placeholder. */
const startingCountry = (form: AboutYou): string =>
  form.country && form.countries.includes(form.country) ? form.country : "";

/** The language the form starts on; none when the form offers none or does not list it. */
const startingLanguage = (form: AboutYou): string =>
  form.language && form.languages?.some(({ code }) => code === form.language)
    ? form.language
    : "";

/** The class the form starts on: the one it was given, when the starting country has it. */
const startingClass = (form: AboutYou): string => {
  const classes = classesOf(form, startingCountry(form));
  return form.className && classes.includes(form.className)
    ? form.className
    : "";
};

/** The form's answers. They are sent to the chat once, as the learner's next message, and kept as
 * sent only once the host has taken the message: a form closed while it was being sent opens again
 * for another try. A form answered stays answered, showing what was chosen; one the host refuses
 * is not. The host also says what was chosen when the conversation holds the answer, also after the form opened, which wins
 * over what this view kept: it survives a view that kept nothing. */
export function useAboutYou(
  app: App,
  viewUUID: string,
  form: AboutYou,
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
    const answered = {
      country: answers.country,
      language: answers.language,
      className: answers.className,
      course: needsCourse ? finalCourse(answers.course) : "",
    };
    try {
      const { isError } = await app.sendMessage({
        role: "user",
        content: [{ type: "text", text: answerText(form, answered) }],
      });
      setRefused(Boolean(isError));
      if (!isError) keep({ ...answered, sent: true });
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
