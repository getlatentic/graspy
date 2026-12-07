// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type Created = {
  ontoolresult?: (params: unknown) => void;
  getHostContext: () => object;
  sendMessage: ReturnType<typeof vi.fn>;
  callServerTool: ReturnType<typeof vi.fn>;
};
const app: Created = {
  getHostContext: () => ({ theme: "light", locale: "en" }),
  sendMessage: vi.fn(),
  callServerTool: vi.fn(),
};
vi.mock("@modelcontextprotocol/ext-apps/react", () => ({
  useApp: ({ onAppCreated }: { onAppCreated: (created: Created) => void }) => {
    onAppCreated(app);
    return { app, error: null };
  },
}));

const { DetailsView } = await import("./details-view");

const LANGUAGES = [
  { code: "en", name: "English" },
  { code: "yo", name: "Yoruba" },
  { code: "es", name: "Spanish" },
];
const FORM = {
  country: "NG",
  className: "JSS 1",
  language: "yo",
  languages: LANGUAGES,
  countries: ["NG"],
  names: { NG: "Nigeria" },
  classLists: [["JSS 1", "JSS 2"]],
  classListOf: { NG: 0 },
  afterSchool: [],
};

const result = (form: object = FORM, meta: object = {}) => ({
  content: [{ type: "text", text: "A form asking the learner their country." }],
  structuredContent: form,
  _meta: { viewUUID: "c".repeat(32), ...meta },
});

function open(form: object = FORM, meta: object = {}) {
  render(<DetailsView />);
  act(() => app.ontoolresult?.(result(form, meta)));
}

const language = () => screen.getByLabelText("Language") as HTMLSelectElement;
const send = () =>
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
/** What the form sent the server, once it has. */
const sent = async () => {
  await vi.waitFor(() => expect(app.sendMessage).toHaveBeenCalled());
  return app.callServerTool.mock.calls[0][0].arguments;
};

beforeEach(() => {
  localStorage.clear();
  app.sendMessage = vi.fn().mockResolvedValue({});
  app.callServerTool = vi.fn().mockResolvedValue({
    content: [],
    structuredContent: { country: "NG", className: "JSS 1", course: "" },
  });
});
afterEach(cleanup);

describe("the language field of the About you form", () => {
  it("is a labelled choice of the languages the form offers, starting on the one it was given", () => {
    open();

    expect(language().value).toBe("yo");
    expect(Array.from(language().options).map((o) => o.textContent)).toEqual([
      "English",
      "Yoruba",
      "Spanish",
    ]);
  });

  it("sends the language it started on when the learner leaves it", async () => {
    open();

    send();

    expect(await sent()).toEqual({
      country: "NG",
      className: "JSS 1",
      course: "",
      language: { code: "yo", name: "Yoruba" },
      startedOn: "yo",
    });
  });

  it("sends the language the learner changed it to", async () => {
    open();

    fireEvent.change(language(), { target: { value: "en" } });
    send();

    expect(await sent()).toMatchObject({
      language: { code: "en", name: "English" },
      startedOn: "yo",
    });
  });

  it("starts on a language of the device that lessons cannot be asked in, when the form lists it", () => {
    open({ ...FORM, language: "es" });

    expect(language().value).toBe("es");
  });

  it("is not there on a form that offers none, which sends no language", async () => {
    const { language: _l, languages: _ls, ...older } = FORM;
    open(older);

    send();

    expect(screen.queryByLabelText("Language")).toBeNull();
    expect(await sent()).toEqual({
      country: "NG",
      className: "JSS 1",
      course: "",
    });
  });

  it("shows the language the conversation says was chosen, and can no longer be changed", () => {
    open(FORM, {
      answered: {
        country: "NG",
        className: "JSS 1",
        course: "",
        language: "en",
      },
    });

    expect(language().value).toBe("en");
    expect(language().disabled).toBe(true);
  });

  it("shows the language the form started on for an answer given before it offered one", () => {
    open(FORM, {
      answered: { country: "NG", className: "JSS 1", course: "" },
    });

    expect(language().disabled).toBe(true);
    expect(language().value).toBe("yo");
  });

  it("shows the language the form started on for a view kept before it offered one", () => {
    localStorage.setItem(
      `graspy.details.${"c".repeat(32)}`,
      JSON.stringify({
        country: "NG",
        className: "JSS 2",
        course: "",
        sent: false,
      }),
    );
    open();

    expect(language().value).toBe("yo");
  });

  it("names the language it started on beside the one chosen, so the server says whether it changed", async () => {
    open();
    fireEvent.change(language(), { target: { value: "es" } });
    fireEvent.change(language(), { target: { value: "yo" } });
    send();

    expect(await sent()).toMatchObject({
      language: { code: "yo", name: "Yoruba" },
      startedOn: "yo",
    });
  });
});
